"""Compare a local attachment with a fixed, disposable file-identification job."""

import hashlib
import json
import re
import shlex
import subprocess

if __package__:
    from .sample_info import open_sample
else:
    from sample_info import open_sample


MAX_BYTES = 16 * 1024 * 1024
# Only the file contents travel on stdin. Neither paths nor model output form commands.
_PROBE = """import hashlib, json, subprocess, sys
data = sys.stdin.buffer.read(16777217)
if len(data) > 16777216:
    sys.exit(2)
mime = subprocess.run(["file", "-b", "--mime-type", "-"], input=data,
                      stdout=subprocess.PIPE, check=True, timeout=10).stdout.decode("ascii").strip()
print(json.dumps({"sha256": hashlib.sha256(data).hexdigest(), "mime_type": mime}))
"""
_COMMAND = (
    "docker run --rm -i --pull=never --network none --read-only --user 65534:65534 "
    "--cap-drop ALL --security-opt no-new-privileges --memory 192m --cpus 1 --pids-limit 32 "
    "--entrypoint python3 agent-docker-tools:local -IB -c " + shlex.quote(_PROBE)
)


def cross_check(path, record, *, label=None, cache=None):
    """Recheck the local bytes before sending them or reusing a verified result from this report."""
    if record["size_bytes"] > MAX_BYTES:
        raise ValueError("单个附件超过 Kali 复核上限 16 MiB，未发送。")
    with open_sample(path) as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) != record["size_bytes"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError("附件在复核前发生变化，未发送。")
    key = (len(data), record["sha256"])
    if cache is not None and key in cache:
        source, mime = cache[key]
        return {"sha256_match": True, "mime_type": mime, "reused_from": source}
    try:
        result = subprocess.run(
            ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
             "-o", "ConnectTimeout=6", "-o", "ClearAllForwardings=yes", "kali-docker", _COMMAND],
            input=data, capture_output=True, timeout=30, check=True,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Kali 复核超时，请检查虚拟机与 Docker 状态。") from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("Kali 复核不可用，请检查 SSH 别名、主机信任和本地核心镜像。") from exc
    try:
        if len(result.stdout) > 1024:
            raise ValueError
        reply = json.loads(result.stdout)
        mime = reply["mime_type"]
        if not isinstance(mime, str) or not re.fullmatch(r"[\w.+-]{1,64}/[\w.+-]{1,128}", mime, re.ASCII):
            raise ValueError
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("Kali 复核未返回有效的文件类型。") from exc
    if reply.get("sha256") != record["sha256"]:
        raise ValueError("Kali 返回的 SHA-256 与本机不一致，未采纳文件类型。")
    if cache is not None and label is not None:
        cache[key] = (label, mime)
    return {"sha256_match": True, "mime_type": mime}
