"""Time a fixed, streamed loopback request and sample whole-machine memory use."""

import argparse
import ctypes
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlsplit

if __package__:
    from .analyze_offline import MODEL_ID, MAX_RESPONSE_BYTES, model_base_url, model_http_error
    from .sample_info import write_report
else:
    from analyze_offline import MODEL_ID, MAX_RESPONSE_BYTES, model_base_url, model_http_error
    from sample_info import write_report


PROMPT = ("请用一句中文指出校验前缀不一致的记录，保留时间、文件名和两个值。"
          "12:04 intro.txt expected=5f9a observed=5f9a\n12:05 notes.txt expected=71ab observed=29ff")


REQUEST_OPTIONS = {
    "stream": True, "temperature": 0, "max_tokens": 128,
    "chat_template_kwargs": {"enable_thinking": False},
}


def process_stream(response, started):
    first = None
    text = []
    timing = {}
    finish = None
    remaining = MAX_RESPONSE_BYTES
    while remaining > 0:
        line = response.readline(remaining + 1)
        remaining -= len(line)
        if not line or remaining < 0:
            break
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            if first is None or finish != "stop":
                raise ValueError("模型没有返回完整的可见文本")
            return {
                "first_text_s": round(first - started, 3),
                "total_s": round(monotonic() - started, 3),
                "server_tokens_s": timing.get("predicted_per_second"),
                "cached_tokens": timing.get("cache_n"),
                "text": "".join(text),
            }
        packet = json.loads(data)
        if not isinstance(packet, dict):
            raise ValueError("流式响应数据格式有误")
        if "error" in packet:
            error = packet["error"]
            message = error.get("message") if isinstance(error, dict) else error
            detail = " ".join(message.split())[:240] if isinstance(message, str) else ""
            raise ValueError(f"本地模型流式请求失败：{detail}" if detail else "本地模型流式请求失败")
        timing.update(packet.get("timings") or {})
        for choice in packet.get("choices", []):
            finish = choice.get("finish_reason") or finish
            content = (choice.get("delta") or {}).get("content")
            if content:
                if first is None and content.strip():
                    first = monotonic()
                text.append(content)
    raise ValueError("响应超过上限或流式连接提前结束")


def measure():
    url = urlsplit(model_base_url())
    conn = HTTPConnection(url.hostname, url.port, timeout=120)
    body = json.dumps({
        "model": MODEL_ID, "messages": [{"role": "user", "content": PROMPT}],
        **REQUEST_OPTIONS,
    }).encode()
    try:
        started = monotonic()
        conn.request("POST", url.path + "/chat/completions", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            data = response.read(MAX_RESPONSE_BYTES + 1) if response.status == 503 else b""
            raise ValueError(model_http_error(response.status, data))
        return process_stream(response, started)
    finally:
        conn.close()


class MemoryStatus(ctypes.Structure):
    """Windows MEMORYSTATUSEX, with unused trailing counters grouped together."""

    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64), ("free", ctypes.c_uint64),
                ("other", ctypes.c_uint64 * 5)]


def sample_memory(stop, peaks):
    smi = shutil.which("nvidia-smi")
    while not stop.is_set():
        if os.name == "nt":
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                used = (status.total - status.free) // (1024 * 1024)
                peaks["system_ram_mib"] = max(peaks.get("system_ram_mib", 0), used)
        if smi:
            try:
                value = subprocess.check_output(
                    [smi, "-i", "0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    timeout=3, stderr=subprocess.DEVNULL,
                )
                peaks["gpu0_mib"] = max(peaks.get("gpu0_mib", 0), int(value))
            except (OSError, subprocess.SubprocessError, ValueError):
                smi = None
        stop.wait(0.5)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, choices=range(1, 11), default=3, help="timed runs after one warmup")
    parser.add_argument("--output", type=Path, help="write benchmark JSON to a new file")
    args = parser.parse_args(argv)
    if args.output is not None:
        if os.path.lexists(args.output):
            parser.exit(1, f"Benchmark output already exists: {args.output}\n")
        if not args.output.parent.is_dir():
            parser.exit(1, f"Benchmark output directory does not exist: {args.output.parent}\n")
    peaks = {}
    stop = Event()
    monitor = Thread(target=sample_memory, args=(stop, peaks))
    monitor.start()
    try:
        warmup = measure()
        runs = [measure() for _ in range(args.runs)]
    except (OSError, HTTPException, ValueError, TypeError, AttributeError) as error:
        parser.exit(1, f"Benchmark failed: {error}\n")
    finally:
        stop.set()
        monitor.join()
    result = json.dumps({
        "model": MODEL_ID, "python": platform.python_version(), "prompt": PROMPT,
        "request": {"base_url": model_base_url(), **REQUEST_OPTIONS},
        "warmup": warmup, "runs": runs, "sampled_peaks": peaks,
        "median_first_text_s": median(row["first_text_s"] for row in runs),
        "median_total_s": median(row["total_s"] for row in runs),
    }, indent=2, ensure_ascii=False)
    try:
        write_report(args.output, (result,), overwrite=False)
    except OSError as error:
        parser.exit(1, f"Benchmark output failed: {error}\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
