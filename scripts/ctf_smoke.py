"""Verify the offline CTF image and the target-network isolation contract."""

import argparse
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
import zipfile
import zlib


SAMPLES = Path("/root/challenges")
NETWORK_MODES = ("off", "egress", "target", "both")
SYNC_CASES = {"binwalk_scan", "pngcheck", "zsteg_check", "checksec"}
WIRING_EXPECTATIONS = {
    "ropgadget_scan": (1, "[Error] Binary format not supported"),
    "ropper_search": (0, "Please report this error on https://github.com/sashs/ropper"),
    "one_gadget": (1, "[OneGadget] ArgumentError: Not an ELF file, expected glibc as input"),
}


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def command(argv, *, input_text=None, timeout=20):
    completed = subprocess.run(
        argv, input=input_text, capture_output=True, text=True, timeout=timeout
    )
    if completed.returncode:
        raise RuntimeError(
            f"{argv[0]} exited with {completed.returncode}: {completed.stderr.strip()}"
        )
    return completed.stdout


def check_network(mode, target):
    require(mode in NETWORK_MODES, f"Invalid ADT_CTF_NET={mode!r}")
    if mode not in {"target", "both"}:
        print(f"Network {mode}: target network unused", flush=True)
        return
    require(target, f"ADT_CTF_TARGET_NET is required for {mode}")
    network = json.loads(command(["docker", "network", "inspect", "--", target]))
    require(
        len(network) == 1 and network[0].get("Internal") is True,
        f"Target network {target!r} must have Internal=true",
    )
    print(f"Network {mode}: {target} has Internal=true", flush=True)


def chunk(tag, payload):
    encoded = tag + payload
    return struct.pack("!I", len(payload)) + encoded + struct.pack("!I", zlib.crc32(encoded))


def fixtures():
    SAMPLES.mkdir(parents=True, exist_ok=True)
    command(
        ["cc", "-x", "c", "-fPIE", "-pie", "-Wl,-z,relro,-z,now", "-o", str(SAMPLES / "tiny.elf"), "-"],
        input_text="int main(void) { return 0; }\n",
    )
    with zipfile.ZipFile(SAMPLES / "tiny.zip", "w") as archive:
        archive.writestr("smoke.txt", "offline profile fixture\n")

    width, height = 48, 8
    text = b"adt-ctf-smoke-text\0"
    bits = [(byte >> shift) & 1 for byte in text for shift in range(8)]
    pixels = bytearray([64, 96, 128] * width * height)
    for index, bit in enumerate(bits):
        pixels[3 * index] |= bit
    stride = 3 * width
    rows = b"".join(b"\0" + pixels[start : start + stride] for start in range(0, len(pixels), stride))
    header = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    (SAMPLES / "tiny.png").write_bytes(png)


def entry_ids(entries):
    require(all(entry["available"] for entry in entries), "An indexed tool is unavailable")
    identifiers = {entry["id"] for entry in entries}
    require(len(identifiers) == len(entries), "Duplicate tool ID")
    return identifiers


def check_registry(core, profile):
    require(len(core) == 12 and len(profile) == 7 and core.isdisjoint(profile), "Expected 12 + 7 default IDs")
    require(SYNC_CASES <= profile, "Offline fixture tools are missing")
    print("Default index: 12 core + 7 profile IDs", flush=True)


def check_step9_cli_presence(dev):
    required = ["/usr/local/bin/bulk_extractor", "/usr/local/bin/RsaCtfTool"]
    if dev:
        required.extend([
            "/usr/bin/node", "/usr/bin/npm", "/usr/bin/yarnpkg", "/usr/bin/psql",
            "/usr/lib/postgresql/17/bin/postgres", "/opt/python/3.11/bin/python3.11",
            "/usr/local/bin/uv", "/usr/bin/git",
        ])
    missing = [tool for tool in required if shutil.which(tool) is None]
    require(not missing, f"Missing CTF executables: {', '.join(missing)}")
    # Step 9c: RsaCtfTool wrapper (PYTHONPATH=/opt/tools/RsaCtfTool/src + venv python) must exit 0.
    command(["/usr/local/bin/RsaCtfTool", "--help"])
    # Step 9c: offensive images carry the offensive venv; default/r2/dev images do not.
    offensive_python = "/opt/venvs/offensive/bin/python"
    if os.path.exists(offensive_python):
        command([offensive_python, "-c", "import dsinternals"])


def cli_smoke(dev=False):
    check_step9_cli_presence(dev)
    fixtures()
    check_registry(
        entry_ids(json.loads(command(["adt-tools", "list"]))),
        entry_ids(json.loads(command(["ctf-tools", "list"]))),
    )
    require("1.5.7" in command(["jadx", "--version"]), "Unexpected JADX version")
    version = command(["/opt/venvs/pwn/bin/python", "-c", "from importlib.metadata import version; print(version('pwntools'))"])
    require(version.strip() == "4.15.0", "Unexpected Pwntools package version")
    solver = "from z3 import Int, Solver; x = Int('x'); s = Solver(); s.add(x + 2 == 5); print(s.check(), s.model()[x])"
    require(command(["/opt/venvs/analysis/bin/python", "-c", solver]).strip() == "sat 3", "Z3 result mismatch")
    zip_output = command(["binwalk", "-B", str(SAMPLES / "tiny.zip")])
    require("zip archive" in zip_output.lower(), "Binwalk did not identify the ZIP fixture")
    require("No errors detected" in command(["pngcheck", "-v", str(SAMPLES / "tiny.png")]), "PNG fixture rejected")
    require("adt-ctf-smoke-text" in command(["zsteg", str(SAMPLES / "tiny.png")]), "Hidden PNG marker missing")
    elf = str(SAMPLES / "tiny.elf")
    header = command(["readelf", "-hW", elf])
    dynamic = command(["readelf", "-dW", elf])
    require("ELF64" in header and "DYN" in header and "PIE" in dynamic, "Expected an ELF64 PIE fixture")
    print("CLI: JADX, package version, Z3, ZIP, PNG, steganography and ELF passed", flush=True)


async def mcp_result(client, name, arguments):
    response = await client.call_tool(name, arguments)
    require(not response.isError, f"{name}: {response.content}")
    data = response.structuredContent
    if data is not None:
        if isinstance(data, dict) and set(data) == {"result"}:
            return data["result"]
        return data
    values = [json.loads(block.text) for block in response.content]
    return values[0] if len(values) == 1 else values


async def sync_smoke(client):
    samples = {
        "binwalk_scan": "tiny.zip",
        "pngcheck": "tiny.png",
        "zsteg_check": "tiny.png",
        "checksec": "tiny.elf",
    }
    for tool, sample in samples.items():
        result = await mcp_result(client, "ctf_run_tool", {"tool_id": tool, "args": [sample]})
        require(not result.get("error") and not result.get("timed_out"), f"{tool}: {result}")
        require(not result.get("truncated"), f"{tool}: truncated fixture output")
        output = result.get("output", result.get("stdout", ""))
        if tool == "checksec":
            value = result.get("result", output) or result
            fields = json.loads(value) if isinstance(value, str) else value
            require(fields.get("nx") and fields.get("pie") and fields.get("relro"), f"{tool}: {result}")
            require(
                fields.get("bind_now") is True and fields.get("relro_full") is True,
                f"{tool}: expected Full RELRO for the now-bound fixture: {result}",
            )
            require(fields.get("shared_object") is False, f"{tool}: PIE executable reported as a shared object")
        else:
            require(result.get("exit_code", result.get("returncode")) == 0, f"{tool}: {result}")
            if tool == "pngcheck":
                require("No errors detected" in output, f"{tool}: {result}")
            if tool == "zsteg_check":
                require("adt-ctf-smoke-text" in output, f"{tool}: {result}")
        print(f"MCP sync: {tool} passed", flush=True)


def load_ctf_tools():
    spec = importlib.util.spec_from_file_location("ctf_tools", "/usr/local/lib/adt-ctf/ctf_tools.py")
    backend = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = backend
    spec.loader.exec_module(backend)
    return backend


async def job_smoke(client):
    backend = load_ctf_tools()
    require(backend.JOB_DIR == Path("/tmp/adt-ctf-jobs"), "Unexpected default job directory")
    require(backend.JOB_KEEP == 5 and backend.JOB_MAX == 1, "Unexpected job governance defaults")
    payload = "".join(f"{index:08x}" for index in range(9000))
    worker = (
        "from pathlib import Path\n"
        "import sys, time\n"
        "print(''.join(f'{i:08x}' for i in range(9000)), end='', flush=True)\n"
        "release = Path(sys.argv[1])\n"
        "deadline = time.monotonic() + 15\n"
        "while not release.exists() and time.monotonic() < deadline:\n"
        "    time.sleep(0.05)\n"
    )
    with TemporaryDirectory(prefix="job-fixture-") as directory:
        release = Path(directory) / "release"
        primary = backend._tool(
            "smoke-fixture", "Inert output and completion fixture",
            (sys.executable, "-c", worker, str(release)), "job",
        )
        other = backend._tool("smoke-second", "Inert queue fixture", ("true",), "job")
        with patch.dict(backend.TOOLS, {"smoke-fixture": primary, "smoke-second": other}, clear=True):
            started = backend.submit("smoke-fixture", [])
            require(started.get("status") == "running", f"Inert job did not start: {started}")
            job_id = started["job_id"]
            try:
                deadline = time.monotonic() + 5
                while True:
                    state = await mcp_result(client, "ctf_job_status", {"job_id": job_id})
                    if state.get("tail") == payload[-8192:] or time.monotonic() >= deadline:
                        break
                    await asyncio.sleep(0.05)
                require(
                    state["status"] == "running" and "exit_code" in state and state["exit_code"] is None,
                    f"Unexpected running state: {state}",
                )
                require(state["tail"] == payload[-8192:], "Job status tail mismatch")
                require(backend.submit("smoke-second", []).get("error") == "busy", "Queue accepted a second job")
            finally:
                release.touch()

        deadline = time.monotonic() + 6
        state = await mcp_result(client, "ctf_job_status", {"job_id": job_id})
        while state["status"] == "running" and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
            state = await mcp_result(client, "ctf_job_status", {"job_id": job_id})
        require(state["status"] == "finished", f"Job did not finish: {state['status']}")
        require(type(state.get("exit_code")) is int and state["exit_code"] == 0, f"Job failed: {state}")
    offset = 0
    while offset < len(payload):
        page = await mcp_result(client, "ctf_job_result", {"job_id": job_id, "offset": offset})
        expected = payload[offset : offset + 32768]
        require(page["output"] == expected and page["offset"] == offset, "Job result page mismatch")
        offset += len(expected)
        require(page["next_offset"] == offset and page["eof"] == (offset == len(payload)), "Job pagination mismatch")
    print("MCP job fixture: running → 8 KiB tail → busy → finished exit=0 → 32 KiB pages → EOF", flush=True)


def timeout_smoke():
    backend = load_ctf_tools()
    require(backend.SYNC_TIMEOUT == 15, "Unexpected sync timeout configuration")
    fixture = backend._tool(
        "sleep-fixture", "Inert timeout fixture",
        (sys.executable, "-c", "import time; time.sleep(21)"), "sync",
    )
    started = time.monotonic()
    result = backend._run_sync(fixture, [])
    elapsed = time.monotonic() - started
    require(
        result.get("timed_out") is True and result.get("exit_code") != 0 and result.get("output") == "",
        f"Unexpected sync timeout response: {result}",
    )
    require(14.5 <= elapsed < 18, f"Unexpected sync timeout duration: {elapsed:.3f} seconds")
    print(f"SYNC_TIMEOUT {elapsed:.3f}s: timed_out=true; no success exit code", flush=True)


def require_wiring_diagnostic(tool, record):
    expected_exit, expected_line = WIRING_EXPECTATIONS[tool]
    require(
        record["first_output_line"].strip() == expected_line,
        f"{tool}: expected tool error {expected_line!r}, got {record['first_output_line']!r}",
    )
    exit_code = record["exit_code"]
    require(
        type(exit_code) is int and exit_code == expected_exit,
        f"{tool}: expected exit_code={expected_exit}, got {exit_code!r}",
    )


async def wiring_job(client, tool, sample):
    started = await mcp_result(client, "ctf_job_start", {"tool_id": tool, "args": [sample]})
    job_id = started.get("job_id")
    require(job_id, f"{tool}: no job launched on the invalid fixture: {started}")
    state = await mcp_result(client, "ctf_job_status", {"job_id": job_id})
    deadline = time.monotonic() + 6
    while state.get("status") == "running" and time.monotonic() < deadline:
        await asyncio.sleep(0.25)
        state = await mcp_result(client, "ctf_job_status", {"job_id": job_id})
    page = await mcp_result(client, "ctf_job_result", {"job_id": job_id, "offset": 0})
    output = page.get("output", "")
    lines = [line for line in output.splitlines() if line.strip()]
    status = state.get("status")
    exit_code = state.get("exit_code")
    record = {
        "tool": tool, "fixture": sample, "job_status": status, "exit_code": exit_code,
        "first_output_line": lines[0] if lines else "",
        "eof": page.get("eof"),
    }
    print("WIRING " + json.dumps(record, ensure_ascii=True), flush=True)
    require(page.get("eof") is True, f"{tool}: tool output did not complete")
    require(state.get("tail", "").endswith(output), f"{tool}: status and result disagree")
    require(status == "finished", f"{tool}: erroring process stayed {status!r}")
    require_wiring_diagnostic(tool, record)


async def wiring_smoke(params):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    # The paths under test always receive this fixed ASCII file, never an ELF or libc.
    sample = "wiring-invalid.txt"
    (SAMPLES / sample).write_bytes(b"Plain ASCII fixture. This file is not a binary.\n")
    failures = []
    for tool in WIRING_EXPECTATIONS:
        with TemporaryDirectory(prefix="wiring-jobs-") as directory:
            env = {**params.env, "ADT_CTF_JOB_DIR": directory}
            case = StdioServerParameters(command=params.command, args=params.args, env=env)
            async with stdio_client(case) as (read, write), ClientSession(read, write) as client:
                await client.initialize()
                try:
                    if tool != "one_gadget":
                        await wiring_job(client, tool, sample)
                        continue
                    reply = await mcp_result(client, "ctf_run_tool", {"tool_id": tool, "args": [sample]})
                    lines = [line for line in reply.get("output", "").splitlines() if line.strip()]
                    exit_code = reply.get("exit_code")
                    record = {
                        "tool": tool, "fixture": sample, "exit_code": exit_code,
                        "first_output_line": lines[0] if lines else "",
                    }
                    print("WIRING " + json.dumps(record, ensure_ascii=True), flush=True)
                    require(
                        not reply.get("timed_out") and not reply.get("truncated"),
                        f"{tool}: expected complete synchronous error output",
                    )
                    require_wiring_diagnostic(tool, record)
                except RuntimeError as error:
                    failures.append(str(error))
    require(not failures, "\n".join(failures))


async def mcp_smoke():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    fixtures()
    params = StdioServerParameters(
        command="adt-tools",
        args=["mcp"],
        env={"ADT_CTF_PROFILE": "1", "ADT_CTF_OFFENSIVE": "0", "ADT_CTF_R2": "0", "HOME": "/tmp", "TERM": "dumb"}
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        core = await mcp_result(client, "adt_list_tools", {})
        profile = await mcp_result(client, "ctf_list_tools", {})
        check_registry(entry_ids(core), entry_ids(profile))
        failures = []
        for verify in (sync_smoke, job_smoke):
            try:
                await verify(client)
            except RuntimeError as error:
                failures.append(str(error))
    try:
        await wiring_smoke(params)
    except RuntimeError as error:
        failures.append(str(error))
    try:
        timeout_smoke()
    except RuntimeError as error:
        failures.append(str(error))
    require(not failures, "\n".join(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", required=True, choices=("cli", "mcp"))
    parser.add_argument("--image", default="adt-ctf:local")
    parser.add_argument("--network-only", action="store_true", help="Check target network without starting a container")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    dev = os.environ.get("ADT_CTF_DEV", "0")
    require(dev in {"0", "1"}, "ADT_CTF_DEV must be 0 or 1")
    if args.inside:
        if args.level == "cli":
            cli_smoke(dev=dev == "1")
        else:
            asyncio.run(mcp_smoke())
        return
    if args.level == "cli":
        check_network(os.environ.get("ADT_CTF_NET", "off"), os.environ.get("ADT_CTF_TARGET_NET"))
    if args.network_only:
        require(args.level == "cli", "--network-only requires --level cli")
        return
    subprocess.run(
        [
            "docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--tmpfs", "/tmp", "--tmpfs", str(SAMPLES),
            "-e", "ADT_CTF_OFFENSIVE=0", "-e", "ADT_CTF_R2=0", "-e", "TERM=dumb", "-e", "HOME=/tmp",
            "-e", f"ADT_CTF_DEV={dev}",
            "--entrypoint", "/opt/tools/ghidra-mcp/venv/bin/python", args.image,
            "-", "--inside", "--level", args.level,
        ],
        input=Path(__file__).read_bytes(), check=True, timeout=120,
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
