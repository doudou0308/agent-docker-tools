#!/usr/bin/env python3
"""Run commands and copy files between the host and the local analysis container."""

import codecs
from contextlib import suppress
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

CONTAINER = os.environ.get("ADT_CONTAINER") or "agent-docker-tools"
WORK_DIR = os.environ.get("ADT_WORK_DIR") or "/root"
_DEFAULT_TIMEOUT = object()
OUTPUT_LIMIT = 32768  # bytes per stream

# Runs inside the Linux container. The deadline survives a disconnected CLI.
_WATCHDOG = """
import os, signal, subprocess, sys, time
deadline = time.monotonic() + float(sys.argv[1])
child = subprocess.Popen(["bash", "-c", sys.argv[3]], start_new_session=True)

def signal_group(sig):
    try:
        os.killpg(child.pid, sig)
    except ProcessLookupError:
        return False
    return True

try:
    status = child.wait(timeout=max(0, deadline - time.monotonic()))
except subprocess.TimeoutExpired:
    pass
else:
    # Background children may still hold the output pipes after bash exits.
    while signal_group(0) and time.monotonic() < deadline:
        time.sleep(0.05)
    if not signal_group(0):
        sys.exit(status if status >= 0 else 128 - status)

if signal_group(signal.SIGTERM):
    time.sleep(1)
    signal_group(signal.SIGKILL)
child.wait()
os.write(2, sys.argv[2].encode())
sys.exit(124)
"""


def _preview(stream):
    size = stream.seek(0, os.SEEK_END)
    stream.seek(0)
    if size <= OUTPUT_LIMIT:
        return stream.read().decode("utf-8", "replace"), None
    name = None
    try:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        preview = decoder.decode(stream.read(OUTPUT_LIMIT), final=False)
        stream.seek(0)
        with tempfile.NamedTemporaryFile(prefix="adt-rexec-", suffix=".log", delete=False) as log:
            name = log.name
            shutil.copyfileobj(stream, log)
    except BaseException:
        if name is not None:
            with suppress(OSError):
                Path(name).unlink(missing_ok=True)
        raise
    return preview, name


def _configured_timeout(default: float) -> float:
    try:
        timeout = float(os.environ.get("ADT_TIMEOUT") or default)
    except ValueError as exc:
        raise ValueError("ADT_TIMEOUT must be a positive finite number of seconds") from exc
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("ADT_TIMEOUT must be a positive finite number of seconds")
    return timeout


def run(cmd: str, workdir: str = WORK_DIR, timeout=_DEFAULT_TIMEOUT) -> subprocess.CompletedProcess:
    """Return bounded stdout and stderr, exit status, and paths to any full-output logs."""
    if timeout is _DEFAULT_TIMEOUT:
        timeout = _configured_timeout(300)
    args = ["docker", "exec", "-w", workdir, CONTAINER]
    marker = None
    if timeout is None:
        args.extend(["bash", "-c", cmd])
    else:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")
        marker = uuid.uuid4().hex.encode("ascii")
        args.extend(["python3", "-c", _WATCHDOG, str(timeout), marker.decode("ascii"), cmd])
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            result = subprocess.run(args, stdout=out, stderr=err,
                                    timeout=None if timeout is None else timeout + 10)
            timed_out = False
        except subprocess.TimeoutExpired:
            result = subprocess.CompletedProcess(args, 124)
            timed_out = True
        if marker and result.returncode == 124 and err.seek(0, os.SEEK_END) >= len(marker):
            err.seek(-len(marker), os.SEEK_END)
            if err.read() == marker:
                err.truncate(err.tell() - len(marker))
                timed_out = True
        result.stdout, out_log = _preview(out)
        try:
            result.stderr, err_log = _preview(err)
        except BaseException:
            if out_log is not None:
                with suppress(OSError):
                    Path(out_log).unlink(missing_ok=True)
            raise
        result.output_files = {k: v for k, v in (("stdout", out_log), ("stderr", err_log)) if v}
        result.truncated = bool(result.output_files)
        for stream, path in result.output_files.items():
            result.stderr += f"\n[rexec] {stream} truncated; full output: {path}\n"
        if timed_out:
            error = subprocess.TimeoutExpired(args, timeout, output=result.stdout, stderr=result.stderr)
            error.output_files = result.output_files
            raise error
        return result


def sh(cmd: str, workdir: str = WORK_DIR) -> str:
    """返回合并后的文本输出，兼容旧调用方。"""
    try:
        result = run(cmd, workdir)
        return (result.stdout + result.stderr).strip()
    except subprocess.TimeoutExpired as exc:
        files = getattr(exc, "output_files", {})
        logs = "".join(f"\n[rexec] {stream} truncated; full output: {path}" for stream, path in files.items())
        return f"[rexec] TIMEOUT: command exceeded {exc.timeout:g}s{logs}"
    except (OSError, ValueError) as exc:
        return f"[rexec] ERROR: {exc}"


def _exit_status(returncode: int) -> int:
    return returncode if returncode >= 0 else 128 - returncode


def _copy(source: str, destination: str, success_message: str):
    try:
        result = subprocess.run(
            ["docker", "cp", "--", source, destination],
            capture_output=True, encoding="utf-8", errors="replace", timeout=_configured_timeout(30),
        )
    except subprocess.TimeoutExpired as exc:
        return 124, f"[rexec] CP ERROR: {exc}"
    except (OSError, ValueError) as exc:
        return 1, f"[rexec] CP ERROR: {exc}"

    if result.returncode == 0:
        return 0, success_message
    return _exit_status(result.returncode), f"[rexec] CP ERROR: {result.stderr}"


def _copy_to(local_path: str, container_path: str):
    target = f"{container_path.rstrip('/')}/{os.path.basename(local_path)}"
    return _copy(_local_cp_path(local_path), f"{CONTAINER}:{target}",
                 f"[rexec] Copied {local_path} -> {target}")


def _copy_from(container_path: str, local_dir: str):
    return _copy(f"{CONTAINER}:{container_path}", _local_cp_path(local_dir),
                 f"[rexec] Copied {container_path} -> {local_dir}")


def _local_cp_path(path: str) -> str:
    if path == "-":
        return "./-"  # Docker otherwise treats this as an archive stream.
    # Docker treats relative paths with a colon as container:path.
    if ":" in path and not os.path.isabs(path) and not os.path.splitdrive(path)[0]:
        return f"./{path}"
    return path


def cp_to(local_path: str, container_path: str = WORK_DIR) -> str:
    """将本地文件复制到容器内。"""
    return _copy_to(local_path, container_path)[1]


def cp_from(container_path: str, local_dir: str = ".") -> str:
    """从容器内复制文件到本地。"""
    return _copy_from(container_path, local_dir)[1]


def run_script(script_path: str) -> str:
    """在容器内执行 /root/scripts/ 下的 Python 脚本"""
    script = shlex.quote(os.path.basename(script_path))
    return sh(f"python3 /root/scripts/{script}")


def _write_cli(stream, message):
    try:
        stream.write(message)
    except UnicodeEncodeError:
        encoding = stream.encoding
        stream.write(message.encode(encoding, "backslashreplace").decode(encoding))


# CLI 入口
if __name__ == "__main__":
    usage = (
        "Usage: python3 rexec.py sh <cmd>\n"
        "       python3 rexec.py cp_to <local_path> [container_path]\n"
        "       python3 rexec.py cp_from <container_path> [local_dir]"
    )
    if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
        print(usage)
        sys.exit(0)
    if len(sys.argv) < 3 or sys.argv[1] not in ("sh", "cp_to", "cp_from"):
        print(usage, file=sys.stderr)
        sys.exit(2)

    mode = sys.argv[1]
    if mode == "sh":
        try:
            result = run(" ".join(sys.argv[2:]))
        except subprocess.TimeoutExpired as exc:
            _write_cli(sys.stdout, exc.stdout or "")
            _write_cli(sys.stderr, exc.stderr or "")
            print(f"[rexec] TIMEOUT: command exceeded {exc.timeout:g}s", file=sys.stderr)
            sys.exit(124)
        except (OSError, ValueError) as exc:
            _write_cli(sys.stderr, f"[rexec] ERROR: {exc}\n")
            sys.exit(1)
        _write_cli(sys.stdout, result.stdout)
        _write_cli(sys.stderr, result.stderr)
        sys.exit(_exit_status(result.returncode))
    if mode in ("cp_to", "cp_from"):
        if len(sys.argv) > 4:
            print(usage, file=sys.stderr)
            sys.exit(2)
        copy, default_dest = (_copy_to, WORK_DIR) if mode == "cp_to" else (_copy_from, ".")
        dest = sys.argv[3] if len(sys.argv) > 3 else default_dest
        status, message = copy(sys.argv[2], dest)
        _write_cli(sys.stderr if status else sys.stdout, message + "\n")
        sys.exit(status)
