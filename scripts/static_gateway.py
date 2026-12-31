"""Run allowlisted sample checks in an isolated container and audit them on the host."""

import csv
from datetime import datetime, timezone
import hashlib
from io import StringIO
import json
import os
from pathlib import PurePosixPath
import stat
import subprocess
from time import monotonic
from uuid import uuid4


CORE_TOOLS = frozenset({
    "file_type", "sha256", "hex_header", "strings", "elf_header", "elf_sections",
    "elf_segments", "elf_dynamic", "elf_notes", "archive_list", "json_shape",
})
CTF_TOOLS = frozenset({"binwalk_scan", "pngcheck", "zsteg_check", "checksec"})
STATIC_TOOLS = CORE_TOOLS | CTF_TOOLS
RESPONSE_LIMIT = 256 * 1024


class PolicyDenied(ValueError):
    pass


def validate_sample(root, sample):
    if not isinstance(sample, str) or any(char in sample for char in ("\\", ":", "\0")):
        raise PolicyDenied("invalid_sample")
    relative = PurePosixPath(sample)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise PolicyDenied("invalid_sample")
    path = root
    try:
        for index, part in enumerate(relative.parts):
            path = path / part
            info = path.lstat()
            expected = stat.S_ISREG if index == len(relative.parts) - 1 else stat.S_ISDIR
            if (not expected(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise PolicyDenied("invalid_sample")
    except OSError:
        raise PolicyDenied("invalid_sample") from None
    return relative.as_posix()


def docker_local():
    endpoint = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
    return ["docker", "--host", endpoint]


def container_command(root, name, tool_id, sample):
    mount = StringIO()
    csv.writer(mount, lineterminator="\n").writerow((
        "type=bind", f"source={root}", "target=/root/challenges", "readonly",
    ))
    if tool_id in CTF_TOOLS:
        entry, image, args = "ctf-tools", "adt-ctf:local", (tool_id, sample)
    else:
        entry, image, args = "adt-tools", "agent-docker-tools:local", (tool_id, "--", sample)
    scratch = []
    if tool_id == "zsteg_check":
        # zsteg uses a temporary file to classify extracted bytes.
        scratch = ["--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m,mode=0700,uid=65534,gid=65534"]
    return [
        *docker_local(), "run", "--name", name, "--rm", "--pull=never", "--network=none",
        "--read-only", "--no-healthcheck", "--user", "65534:65534", "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--pids-limit=32", "--memory=768m", "--cpus=1", "--init",
        *scratch, "--mount", mount.getvalue().rstrip("\n"), "--entrypoint", entry, image, "run", *args,
    ]


def run_container(command, name):
    env = {key: value for key, value in os.environ.items()
           if key not in {"DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH", "DOCKER_TLS"}}
    try:
        process = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=25)
    except subprocess.TimeoutExpired:
        try:
            subprocess.run([*docker_local(), "container", "rm", "-f", name], env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        return {"error": "static container timed out", "timed_out": True}
    except OSError:
        return {"error": "Docker is unavailable"}
    if len(process.stdout) > RESPONSE_LIMIT:
        return {"error": "static response exceeds its limit", "truncated": True}
    try:
        result = json.loads(process.stdout)
    except (ValueError, RecursionError):
        result = None
    if not isinstance(result, dict) or (
            process.returncode and not any(result.get(key) for key in ("error", "exit_code", "timed_out", "truncated"))
    ):
        return {"error": "static container returned no result", "exit_code": process.returncode}
    return result


def audit_event(audit, lock, entry):
    with lock:
        audit.write(json.dumps(entry, ensure_ascii=True) + "\n")
        audit.flush()


def run_static(request, root, audit, lock):
    started = monotonic()
    request_id = uuid4().hex
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), "tool": "adt_run_static", "request_id": request_id}
    try:
        if not isinstance(request, dict) or request.keys() != {"tool_id", "sample"}:
            raise PolicyDenied("invalid_arguments")
        tool_id = request["tool_id"]
        if not isinstance(tool_id, str) or tool_id not in STATIC_TOOLS:
            raise PolicyDenied("unknown_tool")
        entry["tool_id"] = tool_id
        sample = validate_sample(root, request["sample"])
    except PolicyDenied as error:
        reason = str(error)
        audit_event(audit, lock, {**entry, "decision": "denied", "reason": reason,
                                  "elapsed_ms": round(1000 * (monotonic() - started))})
        return {"error": "static tool request denied", "policy_reason": reason}
    audit_event(audit, lock, {**entry, "decision": "allowed"})
    name = "adt-static-" + request_id
    result = run_container(container_command(root, name, tool_id, sample), name)
    output = result.get("output")
    completed = {
        **entry, "decision": "completed", "elapsed_ms": round(1000 * (monotonic() - started)),
        "exit_code": result.get("exit_code"), "truncated": result.get("truncated") is True,
        "timed_out": result.get("timed_out") is True,
        "failed": any(result.get(key) for key in ("error", "exit_code", "timed_out", "truncated")),
    }
    reason = result.get("policy_reason")
    if reason in ("unknown_tool", "invalid_arguments", "invalid_sample", "invalid_format"):
        completed["reason"] = reason
    if isinstance(output, str):
        completed["captured_output_sha256"] = hashlib.sha256(output.encode("utf-8", "replace")).hexdigest()
    audit_event(audit, lock, completed)
    return result
