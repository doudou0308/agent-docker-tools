#!/opt/tools/ghidra-mcp/venv/bin/python
"""Index and invoke native Linux inspection tools via CLI or MCP stdio."""

import argparse
import asyncio
import codecs
from contextlib import ExitStack
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import sys
from typing import List, Literal, Optional, Tuple

try:
    from typing_extensions import TypedDict
except ImportError:
    from typing import TypedDict


SAMPLES = Path("/root/challenges")
OUTPUT_LIMIT = 32 * 1024
TIMEOUT = 15
JSON_SHAPE = (
    'input as $value | if isempty(inputs) then '
    '$value | (if type == "object" then keys_unsorted '
    'elif type == "array" then {length:length} else type end) '
    'else error("expected exactly one JSON value") end'
)


@dataclass(frozen=True)
class Tool:
    purpose: str
    argv: Tuple[str, ...]
    needs_sample: bool = True


class CommandResult(TypedDict):
    exit_code: int
    output: str
    truncated: bool
    timed_out: bool


class ToolResult(CommandResult):
    tool_id: str
    sample: Optional[str]


class ToolEntry(TypedDict):
    id: str
    purpose: str
    binary: str
    input: Literal["sample", "none"]
    available: bool


# Sample tools inherit an already opened regular file as stdin. readelf needs
# a seekable filename, which Linux exposes as /proc/self/fd/0.
TOOLS = {
    "file_type": Tool("识别文件格式和编码", ("file", "-E", "-b", "-")),
    "sha256": Tool("计算 SHA-256 指纹", ("sha256sum",)),
    "hex_header": Tool("查看前 256 字节的十六进制和 ASCII", ("xxd", "-l", "256")),
    "strings": Tool("查看至少 8 字节的可打印字符串及十六进制偏移", ("strings", "-a", "-t", "x", "-n", "8")),
    "elf_header": Tool("查看 ELF 架构、入口和字节序", ("readelf", "-hW", "/proc/self/fd/0")),
    "elf_sections": Tool("列出 ELF 节、大小和文件偏移", ("readelf", "-SW", "/proc/self/fd/0")),
    "elf_segments": Tool("查看 ELF 程序头和装载段", ("readelf", "-lW", "/proc/self/fd/0")),
    "elf_dynamic": Tool("查看 ELF 动态链接信息和声明的共享库", ("readelf", "-dW", "/proc/self/fd/0")),
    "elf_notes": Tool("查看 ELF notes 和可用的 build ID", ("readelf", "-nW", "/proc/self/fd/0")),
    "archive_list": Tool("列出 ZIP 或 tar 等归档的成员", ("bsdtar", "-tf", "-")),
    "json_shape": Tool("列出 JSON 对象的顶层键、数组长度或标量类型", (
        "jq", "-nce", JSON_SHAPE,
    )),
    "ghidra_port": Tool("检查本容器 127.0.0.1:8766 的 TCP 监听状态", (
        "nmap", "--unprivileged", "-n", "-Pn", "-sT", "-p", "8766", "127.0.0.1",
    ), needs_sample=False),
}


def adt_list_tools() -> List[ToolEntry]:
    """List native tool IDs, purposes, required inputs and availability in this container."""
    return [
        {"id": name, "purpose": tool.purpose, "binary": tool.argv[0],
         "input": "sample" if tool.needs_sample else "none",
         "available": shutil.which("prlimit") is not None and shutil.which(tool.argv[0]) is not None}
        for name, tool in TOOLS.items()
    ]


def sample_parts(sample):
    if not isinstance(sample, str) or any(char in sample for char in ("\\", ":", "\0")):
        raise ValueError("expected a relative path inside samples/")
    path = Path(sample)
    if not path.parts or path.is_absolute() or ".." in path.parts:
        raise ValueError("expected a relative path inside samples/")
    return path.parts


def open_input(root, sample):
    parts = sample_parts(sample)
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        parent = os.open(root, directory_flags)
        stack.callback(os.close, parent)
        for part in parts[:-1]:
            parent = os.open(part, directory_flags, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("expected a regular sample file")
    return os.fdopen(fd, "rb", buffering=0)


async def run_native(argv, stdin, *, timeout=None) -> CommandResult:
    # Bound parser memory independently of the JVM in the same container.
    proc = await asyncio.create_subprocess_exec(
        "prlimit", "--as=536870912", "--", *argv, stdin=stdin,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        env={**os.environ, "LC_ALL": "C"}, start_new_session=True,
    )
    output = bytearray()

    async def collect():
        while len(output) <= OUTPUT_LIMIT:
            chunk = await proc.stdout.read(min(8192, OUTPUT_LIMIT + 1 - len(output)))
            if not chunk:
                await proc.wait()
                return
            output.extend(chunk)

    timed_out = False
    try:
        await asyncio.wait_for(collect(), TIMEOUT if timeout is None else timeout)
    except asyncio.TimeoutError:
        timed_out = True
    finally:
        if timed_out or len(output) > OUTPUT_LIMIT or proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await proc.communicate()
    truncated = len(output) > OUTPUT_LIMIT
    preview = codecs.getincrementaldecoder("utf-8")("replace").decode(output[:OUTPUT_LIMIT], final=not truncated)
    return {"exit_code": proc.returncode, "output": preview,
            "truncated": truncated, "timed_out": timed_out}


async def adt_run_tool(tool_id: str, sample: Optional[str] = None) -> ToolResult:
    """Run one indexed tool and return its combined stdout/stderr and completion status.

    Use a sample path relative to samples/. For ghidra_port omit sample.
    """
    tool = TOOLS.get(tool_id)
    if tool is None:
        raise ValueError("unknown tool_id; call adt_list_tools")
    if tool.needs_sample != (sample is not None):
        raise ValueError("this tool requires a sample" if tool.needs_sample else "omit sample for this tool")
    for executable in ("prlimit", tool.argv[0]):
        if shutil.which(executable) is None:
            raise ValueError(f"required command is unavailable: {executable}")
    with ExitStack() as stack:
        stdin = asyncio.subprocess.DEVNULL
        if tool.needs_sample:
            stdin = stack.enter_context(open_input(SAMPLES, sample))
            # readelf can follow references to other files in a thin archive.
            # These actions inspect a single standalone ELF.
            if tool.argv[0] == "readelf":
                if stdin.read(4) != b"\x7fELF":
                    raise ValueError("expected an ELF sample")
                stdin.seek(0)
        result = await run_native(tool.argv, stdin)
    return {"tool_id": tool_id, "sample": sample, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("mcp")
    run = actions.add_parser("run")
    run.add_argument("tool_id", choices=TOOLS)
    run.add_argument("sample", nargs="?")
    args = parser.parse_args()
    if args.action == "mcp":
        from mcp.server.fastmcp import FastMCP
        from mcp.types import ToolAnnotations

        server = FastMCP("adt-toolbox")
        annotations = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
        server.tool(annotations=annotations)(adt_list_tools)
        server.tool(annotations=annotations)(adt_run_tool)
        if os.environ.get("ADT_CTF_PROFILE") == "1":
            sys.path.insert(0, "/usr/local/lib/adt-ctf")
            import ctf_tools
            ctf_tools.register(server)
        server.run(transport="stdio")
        return 0
    if args.action == "list":
        print(json.dumps(adt_list_tools(), indent=2))
        return 0
    try:
        result = asyncio.run(adt_run_tool(args.tool_id, args.sample))
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result))
    return 1 if result["exit_code"] or result["timed_out"] or result["truncated"] else 0


if __name__ == "__main__":
    sys.exit(main())
