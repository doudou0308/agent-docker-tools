#!/usr/bin/env python3
"""Run a Ghidra analysis smoke test inside a disposable core container."""

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener


def check_analysis(workspace, client):
    source = workspace / "smoke.s"
    obj = workspace / "smoke.o"
    sample = workspace / "smoke.elf"
    source.write_text(
        ".text\n.globl main\n.type main, @function\n"
        "main:\n    mov $42, %eax\n    ret\n.size main, .-main\n",
        encoding="ascii",
    )
    subprocess.run(["as", "--64", "-o", obj, source], check=True, timeout=10)
    subprocess.run(
        ["ld", "-m", "elf_x86_64", "-e", "main", "-o", sample, obj],
        check=True, timeout=10,
    )

    def api(path, body=None):
        request = Request(
            "http://127.0.0.1:8089" + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with client.open(request, timeout=60) as response:
            result = json.load(response)
        if not isinstance(result, dict) or result.get("error") or result.get("success") is False:
            raise RuntimeError(f"{path}: {result}")
        return result

    api("/create_project", {"parentDir": str(workspace), "name": "smoke"})
    imported = api("/import_file", {"file_path": str(sample), "auto_analyze": False})
    opened = api("/open_program", {"path": imported["path"], "auto_analyze": True})
    if not opened.get("auto_analyzed") or opened.get("function_count", 0) < 1:
        raise RuntimeError(f"Ghidra did not analyze the smoke ELF: {opened}")

    query = urlencode({
        "program": opened["path"], "function": "main", "fields": "decompiled_code",
    })
    result = api("/get_functions?" + query)
    if not re.search(r"\breturn\s+(?:0x2a|42)\s*;", result.get("decompiled_code") or "", re.I):
        raise RuntimeError(f"Unexpected decompiled output: {result}")


def wait_for_rest(server, client, startup_seconds):
    deadline = time.monotonic() + startup_seconds
    last_error = None
    while (status := server.poll()) is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            with client.open("http://127.0.0.1:8089/check_connection", timeout=min(2, remaining)):
                return
        except (URLError, TimeoutError) as error:
            last_error = error
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(1, remaining))
    if status is not None:
        raise RuntimeError(f"Ghidra entrypoint exited before readiness with status {status}.")
    detail = f" Last probe error: {last_error}" if last_error is not None else ""
    raise RuntimeError(f"Ghidra REST did not start within {startup_seconds:g}s.{detail}")


def main():
    if os.environ.get("ADT_IN_CONTAINER") != "1":
        raise RuntimeError("Run this script in a disposable core container.")
    # Refuse to import a fixture into an already-running analysis session.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8089))
    client = build_opener(ProxyHandler({}))
    startup_seconds = int(os.environ.get("ADT_READY_TIMEOUT") or 180)
    with TemporaryDirectory(prefix="adt-smoke-", dir="/tmp") as directory:
        env = dict(os.environ, GHIDRA_MCP_FILE_ROOT=directory)
        server = subprocess.Popen(["/opt/entrypoint.sh"], env=env)
        try:
            wait_for_rest(server, client, startup_seconds)
            check_analysis(Path(directory), client)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
    print("Ghidra analysis smoke test passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Ghidra analysis smoke test failed: {exc}")
