"""Time a fixed, streamed loopback request and sample whole-machine memory use."""

import argparse
import csv
from datetime import datetime, timezone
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
    from .analyze_offline import (
        MAX_RESPONSE_BYTES, MODEL_ID, PROBE_TEXT, analysis_request, analyze, lookup_model,
        model_base_url, model_http_error, text_record,
    )
    from .sample_info import write_report
else:
    from analyze_offline import (
        MAX_RESPONSE_BYTES, MODEL_ID, PROBE_TEXT, analysis_request, analyze, lookup_model,
        model_base_url, model_http_error, text_record,
    )
    from sample_info import write_report


PROMPT = ("请用一句中文指出校验前缀不一致的记录，保留时间、文件名和两个值。"
          "12:04 intro.txt expected=5f9a observed=5f9a\n12:05 notes.txt expected=71ab observed=29ff")


REQUEST_OPTIONS = {
    "stream": True, "temperature": 0, "max_tokens": 128,
    "chat_template_kwargs": {"enable_thinking": False},
}


def process_stream(response, started):
    first = None
    visible_chunks = 0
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
                "content_chunks": visible_chunks,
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
                if content.strip():
                    visible_chunks += 1
                    if first is None:
                        first = monotonic()
                text.append(content)
    raise ValueError("响应超过上限或流式连接提前结束")


def measure(records=None):
    url = urlsplit(model_base_url())
    conn = HTTPConnection(url.hostname, url.port, timeout=120)
    if records is None:
        body = {"messages": [{"role": "user", "content": PROMPT}], **REQUEST_OPTIONS}
    else:
        body = analysis_request(records)
        del body["response_format"]
    payload = json.dumps({**body, "model": MODEL_ID, "stream": True}, ensure_ascii=False).encode("utf-8")
    try:
        started = monotonic()
        conn.request("POST", url.path + "/chat/completions", payload, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            data = response.read(MAX_RESPONSE_BYTES + 1) if response.status == 503 else b""
            raise ValueError(model_http_error(response.status, data))
        return process_stream(response, started)
    finally:
        conn.close()


SAMPLE_WAIT_SECONDS = 0.5
MIB = 1024 ** 2


class MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
        ("total_physical", ctypes.c_uint64), ("available_physical", ctypes.c_uint64),
        ("total_pagefile", ctypes.c_uint64), ("available_pagefile", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64), ("available_virtual", ctypes.c_uint64),
        ("available_extended_virtual", ctypes.c_uint64),
    ]


def ram_snapshot():
    if os.name != "nt":
        return None
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return {
        "total_mib": round(status.total_physical / MIB, 1),
        "used_mib": round((status.total_physical - status.available_physical) / MIB, 1),
    }


def gpu_snapshot(nvidia_smi):
    if nvidia_smi is None:
        return []
    try:
        reply = subprocess.run([
            nvidia_smi, "--query-gpu=index,name,driver_version,memory.total,memory.used",
            "--format=csv,noheader,nounits",
        ], capture_output=True, text=True, errors="replace", timeout=2, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return []
    devices = []
    for row in csv.reader(reply.stdout.splitlines(), skipinitialspace=True):
        if len(row) != 5 or not all(value.strip().isdecimal() for value in (row[0], row[3], row[4])):
            continue
        index, name, driver, total, used = row
        devices.append({"index": int(index), "name": name, "driver": driver,
                        "total_mib": int(total), "used_mib": int(used)})
    return devices


def resource_snapshot(nvidia_smi):
    return {"ram": ram_snapshot(), "gpus": gpu_snapshot(nvidia_smi)}


def sample_memory(stop, samples, nvidia_smi=None):
    while not stop.wait(SAMPLE_WAIT_SECONDS):
        samples.append(resource_snapshot(nvidia_smi))


def summarize_resources(samples):
    ram = [sample["ram"] for sample in samples if sample["ram"] is not None]
    gpus = {}
    for sample in samples:
        for device in sample["gpus"]:
            index = device["index"]
            used = device["used_mib"]
            if index not in gpus:
                gpus[index] = {key: value for key, value in device.items() if key != "used_mib"}
                gpus[index].update(baseline_used_mib=used if sample is samples[0] else None,
                                   peak_used_mib=used, samples=0)
            gpus[index]["peak_used_mib"] = max(gpus[index]["peak_used_mib"], used)
            gpus[index]["samples"] += 1
    ram_baseline = samples[0]["ram"] if samples else None
    return {
        "sample_wait_seconds": SAMPLE_WAIT_SECONDS,
        "system_ram": {
            "total_mib": ram[0]["total_mib"],
            "baseline_used_mib": ram_baseline["used_mib"] if ram_baseline is not None else None,
            "peak_used_mib": max(item["used_mib"] for item in ram),
            "samples": len(ram),
        } if ram else None,
        "nvidia_gpus": list(gpus.values()),
    }


def structured_benchmark(model, records):
    status = model.get("status")
    result = {
        "started_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "model_id": MODEL_ID, "api_base_url": model_base_url(),
        "context_tokens": model.get("context_length"),
        "initial_model_state": status.get("value") if isinstance(status, dict) else status,
        "problem_text": records["P1"]["text"], "structured_runs": [], "warm_stream_probe": None,
    }
    for label in ("first", "repeat"):
        run = {"run": label}
        result["structured_runs"].append(run)
        started = monotonic()
        try:
            analyze(records, run)
        except RuntimeError as error:
            run.update(error=str(error), elapsed_seconds=round(monotonic() - started, 3))
            return result, 3
    try:
        probe = measure(records)
        probe["ttft_seconds"] = probe["first_text_s"] if probe["content_chunks"] > 1 else None
        result["warm_stream_probe"] = probe
    except (OSError, HTTPException, ValueError, TypeError, AttributeError) as error:
        result["warm_stream_probe"] = {"error": str(error)}
        return result, 3
    return result, 0 if probe["ttft_seconds"] is not None else 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, choices=range(1, 11), default=3, help="timed runs after one warmup")
    parser.add_argument("--structured", action="store_true", help="time formal analysis twice and a separate warm stream probe")
    parser.add_argument("--output", type=Path, help="write benchmark JSON to a new file")
    args = parser.parse_args(argv)
    if args.output is not None:
        if os.path.lexists(args.output):
            parser.exit(1, f"Benchmark output already exists: {args.output}\n")
        if not args.output.parent.is_dir():
            parser.exit(1, f"Benchmark output directory does not exist: {args.output.parent}\n")
    try:
        model = lookup_model() if args.structured else None
    except (RuntimeError, ValueError) as error:
        parser.exit(1, f"Benchmark failed: {error}\n")
    smi = shutil.which("nvidia-smi")
    samples = [resource_snapshot(smi)]
    stop = Event()
    monitor = Thread(target=sample_memory, args=(stop, samples, smi))
    monitor.start()
    try:
        if args.structured:
            records = {"P1": text_record("性能样例", PROBE_TEXT.encode("utf-8"))}
            result, status = structured_benchmark(model, records)
        else:
            warmup = measure()
            runs = [measure() for _ in range(args.runs)]
            status = 0
            result = {
                "model": MODEL_ID, "python": platform.python_version(), "prompt": PROMPT,
                "request": {"base_url": model_base_url(), **REQUEST_OPTIONS},
                "warmup": warmup, "runs": runs,
                "median_first_text_s": median(row["first_text_s"] for row in runs),
                "median_total_s": median(row["total_s"] for row in runs),
            }
    except (OSError, HTTPException, ValueError, TypeError, AttributeError) as error:
        parser.exit(1, f"Benchmark failed: {error}\n")
    finally:
        stop.set()
        monitor.join()
    resources = summarize_resources(samples)
    if args.structured:
        result["resources"] = resources
    else:
        peaks = {}
        if resources["system_ram"]:
            peaks["system_ram_mib"] = int(resources["system_ram"]["peak_used_mib"])
        for device in resources["nvidia_gpus"]:
            peaks[f"gpu{device['index']}_mib"] = device["peak_used_mib"]
        result["sampled_peaks"] = peaks
    result = json.dumps(result, indent=2, ensure_ascii=False)
    try:
        write_report(args.output, (result,), overwrite=False)
    except OSError as error:
        parser.exit(1, f"Benchmark output failed: {error}\n")
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
