#!/opt/tools/ghidra-mcp/venv/bin/python
"""CTF profile tool registry: synchronous tools, background jobs, MCP entry.

Design rules:
- Synchronous entries keep the core contract: 15 s wall clock, 32 KiB preview.
- Background entries return a job id immediately; status is <= 5 s with an
  8 KiB tail, results are paged at 32 KiB.
- Jobs are capped by ADT_CTF_JOB_MAX (default 1) and refuse with a structured
  busy error instead of queueing without bound.
- hashcat and john are mutually exclusive; a second one is refused.
- Output lives in /tmp/adt-jobs (container-local, lost on restart); at most
  five recent jobs are kept.
- Offensive entries only appear when ADT_CTF_OFFENSIVE=1; radare2 has no MCP
  entry at all (CLI only) and is gated by ADT_CTF_R2.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from adt_tools import open_input, run_native

JOB_DIR = Path(os.environ.get("ADT_CTF_JOB_DIR", "/tmp/adt-ctf-jobs"))
JOB_MAX = int(os.environ.get("ADT_CTF_JOB_MAX", "1"))
JOB_TIMEOUT = int(os.environ.get("ADT_CTF_JOB_TIMEOUT", "900"))
JOB_KEEP = 5

SYNC_TIMEOUT = 15
STATUS_LIMIT = 8 * 1024
RESULT_PAGE = 32 * 1024

SAMPLES = Path("/root/challenges")
OFFENSIVE = os.environ.get("ADT_CTF_OFFENSIVE", "0") == "1"
R2 = os.environ.get("ADT_CTF_R2", "0") == "1"
PROFILE = os.environ.get("ADT_CTF_PROFILE", "0") == "1"


@dataclass(frozen=True)
class Tool:
    tool_id: str
    purpose: str
    argv: tuple[str, ...]
    kind: str  # sync | job | rexec | cli
    needs_sample: bool = False
    gate: str = "analysis"  # analysis | offensive
    entry: str | None = None  # 可执行文件名，用于 available 判定


def _tool(tool_id, purpose, argv, kind, needs_sample=False, gate="analysis", entry=None):
    return Tool(tool_id, purpose, tuple(argv), kind, needs_sample, gate, entry or argv[0])


TOOLS: dict[str, Tool] = {
    # ---- analysis: synchronous (4) ----
    "binwalk_scan": _tool("binwalk_scan", "binwalk 签名扫描（不做提取）", ("binwalk", "-B", "--quiet"), "sync", True),
    "pngcheck": _tool("pngcheck", "校验 PNG 结构", ("pngcheck", "-v"), "sync", True),
    "zsteg_check": _tool("zsteg_check", "PNG/BMP 隐写检测", ("zsteg",), "sync", True),
    "checksec": _tool("checksec", "ELF 硬化属性（PIE/NX/RELRO/Canary；DYN 无 INTERP 记为 shared object）", ("__checksec__",), "sync", True),
    # ---- offensive: background (16) ----
    "ropgadget_scan": _tool("ropgadget_scan", "ROP gadget 扫描", ("/opt/venvs/pwn/bin/ROPgadget", "--binary"), "job", True),
    "ropper_search": _tool("ropper_search", "Ropper gadget 检索", ("/opt/venvs/pwn/bin/ropper", "--file"), "job", True),
    "nxc_run": _tool("nxc_run", "NetExec 协议操作", ("nxc",), "job", False, "offensive"),
    "pypykatz_parse": _tool("pypykatz_parse", "解析本地凭据转储", ("pypykatz",), "job", True, "offensive"),
    "lsassy_dump": _tool("lsassy_dump", "LSASS 远程读取", ("lsassy",), "job", False, "offensive"),
    "masky_run": _tool("masky_run", "Masky 操作", ("masky",), "job", False, "offensive"),
    "aardwolf_run": _tool("aardwolf_run", "Aardwolf RDP 扫描（上游 console script 为 ardpscan）", ("/opt/venvs/offensive/bin/ardpscan",), "job", False, "offensive"),
    "clairvoyance_run": _tool("clairvoyance_run", "GraphQL introspection", ("clairvoyance",), "job", False, "offensive"),
    "jwt_tool_run": _tool("jwt_tool_run", "JWT 分析", ("python3", "/opt/tools/jwt_tool/jwt_tool.py"), "job", False, "offensive"),
    "hashcat_run": _tool("hashcat_run", "hashcat 离线破解", ("hashcat",), "job", False, "offensive"),
    "john_run": _tool("john_run", "john 离线破解", ("john",), "job", False, "offensive"),
    "fcrackzip_run": _tool("fcrackzip_run", "zip 口令离线破解", ("fcrackzip",), "job", True, "offensive"),
    "xsstrike_run": _tool("xsstrike_run", "XSStrike 扫描", ("python3", "/opt/tools/XSStrike/xsstrike.py"), "job", False, "offensive"),
    "tplmap_run": _tool("tplmap_run", "tplmap 检测", ("python3", "/opt/tools/tplmap/tplmap.py"), "job", False, "offensive"),
    "httpx_scan": _tool("httpx_scan", "httpx 存活探测", ("httpx",), "job", False, "offensive"),
    "katana_scan": _tool("katana_scan", "katana 爬取", ("katana",), "job", False, "offensive"),
    # ---- only rexec (2): no MCP entry, listed for completeness ----
    "pwntools": _tool("pwntools", "pwn 脚本（rexec）", ("/opt/venvs/pwn/bin/python",), "rexec"),
    "impacket": _tool("impacket", "impacket examples（rexec）", ("python3", "-m", "impacket"), "rexec"),
    # ---- only CLI (6): interactive, no MCP entry ----
    "pwndbg": _tool("pwndbg", "gdb 交互（CLI）", ("pwndbg",), "cli"),
    "chisel": _tool("chisel", "隧道（CLI，长驻）", ("chisel",), "cli"),
    "gopherus": _tool("gopherus", "Gopherus（CLI，交互）", ("python3", "/opt/tools/Gopherus/gopherus.py"), "cli"),
    "phpggc": _tool("phpggc", "phpggc（CLI）", ("/opt/tools/phpggc/phpggc",), "cli"),
    "ysoserial": _tool("ysoserial", "ysoserial（CLI）", ("java", "-jar", "/opt/tools/ysoserial-all.jar"), "cli"),
    "evil-winrm": _tool("evil-winrm", "WinRM 交互（CLI）", ("evil-winrm",), "cli"),
}

JOB_LOCK = JOB_DIR / ".lock"
PROCS: dict[str, subprocess.Popen] = {}
META_LOCK = threading.Lock()
REAPER_STARTED = False


def visible_tools() -> list[Tool]:
    out = []
    for t in TOOLS.values():
        if t.gate == "offensive" and not OFFENSIVE:
            continue
        if t.kind in ("rexec", "cli"):
            continue
        out.append(t)
    return out


STATIC_TOOLS = frozenset({"binwalk_scan", "pngcheck", "zsteg_check", "checksec"})
INPUT_FD = "/proc/self/fd/0"


def _available(t: Tool) -> bool:
    if t.kind == "sync" and shutil.which("prlimit") is None:
        return False
    if t.tool_id == "checksec":
        return shutil.which("readelf") is not None
    return shutil.which(t.entry) is not None


def list_tools() -> list[dict]:
    return [
        {
            "id": t.tool_id,
            "purpose": t.purpose,
            "kind": t.kind,
            "available": _available(t),
            "gate": t.gate,
        }
        for t in sorted(visible_tools(), key=lambda x: x.tool_id)
    ]


async def _checksec(stream) -> dict:
    if stream.read(4) != b"\x7fELF":
        return {"error": "expected an ELF sample", "policy_reason": "invalid_format"}
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SYNC_TIMEOUT
    fields = []
    for flag in ("-lW", "-hW", "-dW", "-sW"):
        remaining = deadline - loop.time()
        if remaining <= 0:
            return {"timed_out": True, "truncated": False, "output": ""}
        stream.seek(0)
        result = await run_native(("readelf", flag, INPUT_FD), stream, timeout=remaining)
        if result["exit_code"] or result["timed_out"] or result["truncated"]:
            return result
        fields.append(result["output"])
    segments, header, dynamic, symbols = fields

    # Type 行只出现在 -hW；PIE 需要同时是 DYN 且带 INTERP 段。
    type_line = next((ln for ln in header.splitlines() if ln.strip().startswith("Type:")), "")
    is_dyn = "DYN" in type_line
    has_interp = any(ln.split()[:1] == ["INTERP"] for ln in segments.splitlines())
    pie = is_dyn and has_interp

    # GNU_STACK 的 flags 是 -lW 该行倒数第二列；不含 E 才不可执行。
    nx = False
    for ln in segments.splitlines():
        toks = ln.split()
        if toks and toks[0] == "GNU_STACK" and len(toks) >= 2:
            nx = "E" not in toks[-2]
            break

    relro = "GNU_RELRO" in segments
    bind_now = "BIND_NOW" in dynamic or ("FLAGS_1" in dynamic and "NOW" in dynamic)
    canary = "__stack_chk_fail" in symbols
    return {"result": {
        "pie": pie,
        "shared_object": is_dyn and not has_interp,
        "nx": nx,
        "relro": relro,
        "bind_now": bind_now,
        "relro_full": relro and bind_now,
        "canary": canary,
    }}


async def _run_sync(tool_id: str, args: list[str]) -> dict:
    if not isinstance(tool_id, str) or tool_id not in STATIC_TOOLS:
        return {"error": "unknown or unavailable sync tool", "policy_reason": "unknown_tool"}
    if not isinstance(args, list) or len(args) != 1 or not isinstance(args[0], str):
        return {"error": "exactly one sample path is required", "policy_reason": "invalid_arguments"}
    try:
        stream = open_input(SAMPLES, args[0])
    except (OSError, ValueError):
        return {"error": "expected a readable regular file inside samples/", "policy_reason": "invalid_sample"}
    with stream:
        tool = TOOLS[tool_id]
        if not _available(tool):
            return {"error": "required inspection executable is unavailable"}
        if tool_id == "checksec":
            result = await _checksec(stream)
        else:
            result = await run_native((*tool.argv, INPUT_FD), stream, timeout=SYNC_TIMEOUT)
    return {"tool_id": tool_id, **result}


# ---- job management -------------------------------------------------------

def _job_paths(job_id: str) -> tuple[Path, Path, Path]:
    d = JOB_DIR / job_id
    return d, d / "meta.json", d / "out.log"


def _running(job_id: str) -> bool:
    """A job is running only while its process is alive and not a zombie."""
    proc = PROCS.get(job_id)
    if proc is not None:
        return proc.poll() is None
    _, meta_path, _ = _job_paths(job_id)
    if not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text())
    except Exception:
        return False
    if meta.get("status") == "finished":
        return False
    pid = meta.get("pid")
    if pid is None:
        # runner 尚未写入任务 pid，视为仍在启动
        return True
    if not pid:
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    try:
        state = stat.rsplit(")", 1)[1].split()[0]
    except IndexError:
        return False
    return state != "Z"


def _finalize(job_id: str, rc: int) -> None:
    """Record the exit status once; idempotent and safe to call from any thread."""
    _, meta_path, _ = _job_paths(job_id)
    with META_LOCK:
        try:
            meta = json.loads(meta_path.read_text())
        except Exception:
            meta = {}
        if meta.get("status") != "finished":
            meta.update({
                "status": "finished",
                "exit_code": rc,
                "finished_at": time.time(),
                "timed_out": rc in (124, 137),
            })
            meta_path.write_text(json.dumps(meta))
    PROCS.pop(job_id, None)


def _start_reaper() -> None:
    global REAPER_STARTED
    if REAPER_STARTED:
        return
    REAPER_STARTED = True

    def loop() -> None:
        while True:
            for job_id, proc in list(PROCS.items()):
                rc = proc.poll()
                if rc is not None:
                    _finalize(job_id, rc)
            time.sleep(0.2)

    threading.Thread(target=loop, daemon=True, name="ctf-job-reaper").start()


def _cleanup_jobs() -> None:
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    jobs = sorted((p for p in JOB_DIR.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in jobs[JOB_KEEP:]:
        shutil.rmtree(old, ignore_errors=True)


def submit(tool_id: str, args: list[str]) -> dict:
    t = TOOLS.get(tool_id)
    if t is None or t.kind != "job" or (t.gate == "offensive" and not OFFENSIVE):
        return {"error": "unknown or unavailable background tool", "tool_id": tool_id}
    _cleanup_jobs()
    active = [p.name for p in JOB_DIR.iterdir() if p.is_dir() and _running(p.name)]
    if len(active) >= JOB_MAX:
        return {"error": "busy", "running": active, "job_max": JOB_MAX}
    if tool_id in ("hashcat_run", "john_run"):
        other = "john_run" if tool_id == "hashcat_run" else "hashcat_run"
        for j in active:
            try:
                meta = json.loads((JOB_DIR / j / "meta.json").read_text())
            except Exception:
                continue
            if meta.get("tool_id") == other:
                return {"error": "busy", "reason": f"{tool_id} and {other} are mutually exclusive", "running": active}
    if t.needs_sample and not args:
        return {"error": "sample required"}
    sample = None
    if t.needs_sample:
        sample = SAMPLES / args[0]
        if not sample.is_file():
            return {"error": f"sample not found: {args[0]}"}
        args = args[1:]
    argv = ["timeout", "--kill-after=10", str(JOB_TIMEOUT)] + list(t.argv) + ([str(sample)] if sample else []) + args
    job_id = f"job-{int(time.time())}-{os.getpid()}"
    d, meta_path, out_path = _job_paths(job_id)
    d.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps({
        "tool_id": tool_id,
        "argv": argv,
        "pid": None,
        "started": time.time(),
        "timeout": JOB_TIMEOUT,
        "sample": str(sample) if sample else None,
    }))
    # 独立 runner 负责 wait 收尸，使提交进程退出后仍能落盘退出码。
    runner = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "_job-run", job_id],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    PROCS[job_id] = runner
    _start_reaper()
    _cleanup_jobs()
    return {"job_id": job_id, "tool_id": tool_id, "status": "running"}


def status(job_id: str) -> dict:
    d, meta_path, out_path = _job_paths(job_id)
    if not meta_path.exists():
        return {"error": "unknown job", "job_id": job_id}
    proc = PROCS.get(job_id)
    if proc is not None:
        rc = proc.poll()
        if rc is not None:
            _finalize(job_id, rc)
    meta = json.loads(meta_path.read_text())
    running = _running(job_id)
    exit_code = meta.get("exit_code")
    legacy = (not running) and exit_code is None
    tail = ""
    if out_path.exists():
        with open(out_path, "rb") as fh:
            fh.seek(max(0, out_path.stat().st_size - STATUS_LIMIT))
            tail = fh.read().decode("utf-8", "replace")
    return {
        "job_id": job_id,
        "tool_id": meta.get("tool_id"),
        "status": "running" if running else "finished",
        "exit_code": exit_code,
        "finished_at": meta.get("finished_at"),
        "timed_out": bool(meta.get("timed_out", False)),
        "legacy": legacy,
        "age_s": round(time.time() - meta.get("started", 0), 1),
        "timeout": meta.get("timeout"),
        "tail": tail,
    }


def result(job_id: str, offset: int = 0, length: int = RESULT_PAGE) -> dict:
    _, meta_path, out_path = _job_paths(job_id)
    if not meta_path.exists():
        return {"error": "unknown job", "job_id": job_id}
    if not out_path.exists():
        return {"job_id": job_id, "offset": 0, "next_offset": 0, "eof": True, "output": ""}
    size = out_path.stat().st_size
    offset = max(0, min(offset, size))
    length = max(1, min(length, RESULT_PAGE))
    with open(out_path, "rb") as fh:
        fh.seek(offset)
        chunk = fh.read(length)
    return {
        "job_id": job_id,
        "offset": offset,
        "next_offset": offset + len(chunk),
        "eof": offset + len(chunk) >= size,
        "output": chunk.decode("utf-8", "replace"),
    }


def _job_run(job_id: str) -> int:
    """Detached runner: spawn the task, wait for it, persist the exit status."""
    _, meta_path, out_path = _job_paths(job_id)
    meta = json.loads(meta_path.read_text())
    log = open(out_path, "wb")
    proc = subprocess.Popen(meta["argv"], stdout=log, stderr=subprocess.STDOUT)
    log.close()
    meta["pid"] = proc.pid
    meta_path.write_text(json.dumps(meta))
    rc = proc.wait()
    meta = json.loads(meta_path.read_text())
    meta.update({
        "status": "finished",
        "exit_code": rc,
        "finished_at": time.time(),
        "timed_out": rc in (124, 137),
    })
    meta_path.write_text(json.dumps(meta))
    return 0


def _job_arg(args: list[str]) -> list[str]:
    return list(args)


def cli(argv: list[str]) -> int:
    if not argv:
        print(json.dumps({"error": "usage: ctf-tools list|run|job-start|job-status|job-result"}, indent=2))
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "_job-run":
        return _job_run(rest[0])
    if cmd == "list":
        print(json.dumps(list_tools(), indent=2))
        return 0
    if cmd == "run":
        if not rest:
            print(json.dumps({"error": "usage: ctf-tools run <id> [args...]"}))
            return 2
        result = asyncio.run(_run_sync(rest[0], rest[1:]))
        print(json.dumps(result))
        return 2 if "policy_reason" in result else 0
    if cmd == "job-start":
        if not rest:
            print(json.dumps({"error": "usage: ctf-tools job-start <id> [args...]"}))
            return 2
        print(json.dumps(submit(rest[0], rest[1:])))
        return 0
    if cmd == "job-status":
        print(json.dumps(status(rest[0])) if rest else json.dumps({"error": "job id required"}))
        return 0
    if cmd == "job-result":
        if not rest:
            print(json.dumps({"error": "job id required"}))
            return 2
        offset = int(rest[1]) if len(rest) > 1 else 0
        print(json.dumps(result(rest[0], offset)))
        return 0
    print(json.dumps({"error": f"unknown command: {cmd}"}))
    return 2


def register(server) -> None:
    """Register the CTF MCP entry points on an existing FastMCP server."""
    from mcp.types import ToolAnnotations

    annotations = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    @server.tool(annotations=annotations)
    def ctf_list_tools() -> list:
        """列出 CTF profile 的同步与后台入口（按 ADT_CTF_OFFENSIVE 门控）。"""
        return list_tools()

    @server.tool(annotations=annotations)
    async def ctf_run_tool(tool_id: str, args: list[str] | None = None) -> dict:
        """运行只读检查。args 必须仅含一条相对于 samples 的路径。"""
        return await _run_sync(tool_id, args if args is not None else [])

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, openWorldHint=True))
    def ctf_job_start(tool_id: str, args: list[str] | None = None) -> dict:
        """提交后台任务，立即返回 job_id；ADT_CTF_JOB_MAX 限制并发，超限返回 busy。"""
        return submit(tool_id, list(args or []))

    @server.tool(annotations=annotations)
    def ctf_job_status(job_id: str) -> dict:
        """查询任务状态，5 秒内返回并附尾部 8 KiB 输出。"""
        return status(job_id)

    @server.tool(annotations=annotations)
    def ctf_job_result(job_id: str, offset: int = 0) -> dict:
        """分页读取任务输出，单页 32 KiB。"""
        return result(job_id, offset)


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
