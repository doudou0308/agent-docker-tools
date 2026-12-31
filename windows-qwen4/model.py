"""Prepare a portable Strata model once, then serve on loopback offline."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT / "runtime"
SOURCES = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
MODEL = "qwen4-35b-a3b-ud-iq4_xs"
TRUNK = "trunk40-UD-IQ4_XS.gguf"
PROFILE = "expert-profile-40x256.bin"
PLE = SOURCES["ple"][0].split("/")[-1]
VISION = "mmproj-BF16.gguf"
TRUNK_HASH = "2d1d1cd54a2020ada6740f8b629ab2a82348f710751d67750ba477958e6fe7f7"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(item):
    url, size, sha = item
    path = ROOT / "downloads" / url.split("/")[-1]
    path.parent.mkdir(exist_ok=True)
    print("Checking", path.name, flush=True)
    if not path.exists():
        part = path.with_name(path.name + ".part")
        if not part.exists() or part.stat().st_size < size:
            subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/curl.exe"),
                            "-q", "-fL", "--proto", "=https", "--proto-redir", "=https",
                            "--retry", "3", "-C", "-", "-o", str(part), url], check=True)
        if part.stat().st_size != size or digest(part) != sha:
            raise ValueError(f"Bad download. Move aside and retry: {part}")
        part.rename(path)
    elif path.stat().st_size != size or digest(path) != sha:
        raise ValueError(f"Unexpected cached file: {path}")
    return path


def unpack(archive, dest, marker):
    with tempfile.TemporaryDirectory(prefix=".unpack-", dir=dest.parent) as temporary:
        temp = Path(temporary) / "payload"
        temp.mkdir()
        subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/tar.exe"),
                        "-xf", archive.name, "-C", str(temp)], cwd=archive.parent, check=True)
        matches = [candidate for candidate in temp.rglob(marker) if candidate.is_file()]
        if len(matches) != 1:
            raise ValueError(f"{archive.name}: expected one {marker}, found {len(matches)}")
        matches[0].parent.rename(dest)


def prepare():
    if RUNTIME.exists():
        raise ValueError("runtime already exists. Run verify or prepare in a new folder.")
    files = {key: download(item) for key, item in SOURCES.items()}
    with tempfile.TemporaryDirectory(prefix=".build-", dir=ROOT) as tmp:
        stage = Path(tmp) / "runtime"
        stage.mkdir()
        ctl = stage / "control"
        unpack(files["control"], ctl, "strata.py")
        unpack(files["engine"], stage / "engine", "engine-component.json")
        py = ctl / "python/python.exe"
        trunk = stage / TRUNK
        for tool, args in (
            ("qwen4_split_gguf", ["--gguf", files["shard"], "--out", trunk]),
            ("iq_pack", ["--gguf", trunk, "--out", stage / "pack", "--compat-bf16"]),
            ("qwen4_mtp_rt", ["--gguf", files["shard"], "--out", stage / "mtp", "--experts", "native"]),
        ):
            subprocess.run([py, "-B", ctl / "tools" / (tool + ".py"), *args], cwd=ctl, check=True)
        if digest(trunk) != TRUNK_HASH:
            raise ValueError("Trunk differs from reference build")
        subprocess.run([py, "-B", "-c", "import sys; from pathlib import Path; "
                        "from strata_control.qwen4_family import write_uniform_profile; "
                        "write_uniform_profile(Path(sys.argv[1]))", stage / PROFILE], cwd=ctl, check=True)
        shutil.copyfile(ctl / "data/draft_vocab.bin", stage / "mtp/draft_vocab.bin")
        for key in ("ple", "vision"):
            shutil.copyfile(files[key], stage / files[key].name)
        seal(stage)
        stage.rename(RUNTIME)
    print("Ready. Keep runtime with model.cmd and model.py. downloads is only a cache.")


def seal(stage):
    meta = stage / "pack/compat-bf16.json"
    info = json.loads(meta.read_text(encoding="utf-8"))
    info["source"] = TRUNK
    meta.write_text(json.dumps(info, indent=2), encoding="utf-8")
    lines = [digest(p) + "  " + p.relative_to(stage).as_posix() for p in sorted(stage.rglob("*"))
             if p.is_file() and p != stage / "SHA256SUMS"]
    (stage / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Indexed", len(lines), "files")


def verify():
    root = RUNTIME.resolve()
    lines = (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    expected = {TRUNK: TRUNK_HASH, PLE: SOURCES["ple"][2], VISION: SOURCES["vision"][2]}
    required = set(expected) | {"control/python/python.exe", "engine/strata.exe",
                                "pack/dense.bin", "mtp/experts.bin", PROFILE}
    seen = set()
    for line in lines:
        sha, _, name = line.partition("  ")
        relative = PurePosixPath(name)
        key = name.casefold()
        if (not re.fullmatch(r"[a-f0-9]{64}", sha) or not relative.parts
                or relative.is_absolute() or relative.as_posix() != name
                or ".." in relative.parts or "\\" in name or ":" in name or key in seen):
            raise ValueError(f"Invalid or duplicate runtime manifest entry: {name}")
        seen.add(key)
        path = root / name
        if path.resolve() != path or sha != expected.get(name, sha) or digest(path) != sha:
            raise ValueError(f"Verification failed: {name}")
        required.discard(name)
    if required:
        raise ValueError(f"Incomplete manifest: {sorted(required)}")
    print("Verified", len(lines), "files")


def get_port():
    try:
        port = int(os.environ.get("QWEN4_PORT", "8080"))
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise ValueError("QWEN4_PORT must be an integer from 1 to 65535")
    return port


def server_command(port, state):
    r = RUNTIME
    ctl = r / "control"
    engine = r / "engine"
    if not (r / "SHA256SUMS").is_file():
        raise ValueError("Missing runtime. Run model.cmd prepare first.")
    state.mkdir(parents=True, exist_ok=True)
    args = ["--pack", r / "pack", "--native", r / TRUNK, "--native-dense-gguf", r / TRUNK,
            "--ple-gguf", r / PLE, "--expert-profile", r / PROFILE, "--expert-cache", "auto",
            "--spec", "2", "--mmap-experts", "--conversation-cache-mib", "0", "--adapt-every", "8",
            "--max-context", "524288", "--kv", "q4_0", "--prefill", "4096", "--kv-resident", "8192",
            "--pool-workers", "7", "--resident-budget-gib", "8", "--adapt-async", "1",
            "--prompt-cache-tail", "--vision", "--vram-reserve-mib", "256"]
    env = {"STRATA_KV_GROW": "0", "STRATA_FILE_RELEASE": "1", "STRATA_UNBUFFERED_LOAD": "0"}
    cfg = dict(exe=engine / "strata.exe", args=args, cwd=ctl, terminal_root=ctl, lib_dirs=[engine],
               tokenizer=r / "pack/tokenizer", model_name=MODEL, arch="qwen4exp_q4_lite",
               log=state / "engine.log", host="127.0.0.1", port=port, open_browser=False,
               drafting="off", effort="low", thinking="on", qwen4_mtp=r / "mtp",
               qwen4_mtp_mode="on", qwen4_mtp_spec=2, gpu=0, gpus_asked=True, env=env,
               vision=dict(exe=engine / "strata-vision.exe", mmproj=r / VISION, model=r / TRUNK,
                           gpu=False, max_tokens=512), lazy_load=True, idle_unload_s=300,
               fit_max_tokens=True, codex_compaction_cache=True, backend="cuda", engine_silence_s=600)
    config = state / "server.json"
    config.write_text(json.dumps(cfg, default=str, indent=2), encoding="utf-8")
    command = [ctl / "python/python.exe", "-B", "-m", "serve.server", "--engine", "strata",
               "--config", config, "--host", "127.0.0.1", "--port", str(port), "--lazy",
               "--idle-unload", "300", "--offline"]
    return command, ctl, {**os.environ, **env}


def start():
    port = get_port()
    command, cwd, env = server_command(port, ROOT / "state" / str(port))
    subprocess.run(command, cwd=cwd, env=env, check=True)


def wait_for_ready(process, ready_path, deadline):
    while monotonic() < deadline:
        code = process.poll()
        if code is not None:
            raise ValueError(f"Startup probe process exited before readiness (exit {code}).")
        try:
            info = json.loads(ready_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            sleep(0.05)
            continue
        if (not isinstance(info, dict) or info.get("pid") != process.pid
                or info.get("bound_host") != "127.0.0.1"
                or type(info.get("bound_port")) is not int or not 1 <= info["bound_port"] <= 65535
                or info.get("model_id") != MODEL or info.get("api_state") != "ready"
                or info.get("model_state") != "unloaded"):
            raise ValueError("Startup readiness record does not identify the unloaded probe process.")
        return info
    raise ValueError("Startup probe timed out waiting for the local API.")


def measure_start():
    with tempfile.TemporaryDirectory(prefix="qwen4-startup-") as directory:
        state = Path(directory)
        command, cwd, env = server_command(0, state)
        ready_path = state / "ready.json"
        command.extend(["--ready-file", ready_path])
        output = state / "startup.log"
        with output.open("wb") as log:
            started = monotonic()
            process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log,
                                       stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                info = wait_for_ready(process, ready_path, started + 30)
                elapsed = monotonic() - started
                models = request("models", port=info["bound_port"], timeout=2)
                if MODEL not in [entry["id"] for entry in models["data"]]:
                    raise ValueError("Startup probe API did not report the expected model.")
            except (OSError, ValueError, http.client.HTTPException):
                log.flush()
                with output.open("rb") as reader:
                    reader.seek(max(0, output.stat().st_size - 4096))
                    print(reader.read().decode("utf-8", errors="replace"), file=sys.stderr)
                raise
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait()
        print(f"Startup ready in {elapsed:.3f} s (127.0.0.1:{info['bound_port']}, model unloaded, Strata offline mode).")


def request(path, body=None, *, port=None, timeout=300):
    conn = http.client.HTTPConnection("127.0.0.1", get_port() if port is None else port, timeout=timeout)
    try:
        conn.request("POST" if body else "GET", "/v1/" + path, json.dumps(body) if body else None,
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"{path}: HTTP {response.status}")
        limit = 1 << 20
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise ValueError(f"{path}: response exceeds 1 MiB")
        return json.loads(payload)
    finally:
        conn.close()


def require_model():
    models = request("models")
    if not isinstance(models, dict) or not isinstance(models.get("data"), list):
        raise ValueError("Invalid model list from /v1/models")
    if not any(isinstance(entry, dict) and entry.get("id") == MODEL for entry in models["data"]):
        raise ValueError("Expected model not found: " + MODEL)


def check():
    require_model()
    result = request("chat/completions", {"model": MODEL, "temperature": 0, "max_tokens": 256,
                     "messages": [{"role": "user", "content": "Reply with only the word READY."}]})
    try:
        answer = result["choices"][0]["message"]["content"]
    except (TypeError, KeyError, IndexError):
        raise ValueError("Invalid response from /v1/chat/completions") from None
    if not isinstance(answer, str) or answer.strip().upper() != "READY":
        raise ValueError("Unexpected response to inference check")
    print(MODEL, "READY")


READY_SCHEMA = {
    "type": "object", "properties": {"status": {"type": "string", "enum": ["READY"]}},
    "required": ["status"], "additionalProperties": False,
}


def probe_completion(prompt, **options):
    result = request("chat/completions", {
        "model": MODEL, "temperature": 0, "max_tokens": 128,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [{"role": "user", "content": prompt}], **options,
    })
    try:
        return result["choices"][0]["message"]
    except (TypeError, KeyError, IndexError):
        raise ValueError("Invalid response from /v1/chat/completions") from None


def check_structured_output():
    try:
        choice = probe_completion(
            "Return a JSON object with status set to READY.",
            response_format={"type": "json_schema", "json_schema": {
                "name": "local_readiness", "schema": READY_SCHEMA, "strict": True,
            }},
        )
        if json.loads(choice["content"]) != {"status": "READY"}:
            raise ValueError("expected only a status field set to READY")
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError(f"Structured output check failed: {error}") from error
    print(MODEL, "STRUCTURED OUTPUT READY")


def check_tool_calls():
    name = "echo_status"
    tool = {"type": "function", "function": {
        "name": name, "description": "Echo a readiness status.", "parameters": READY_SCHEMA,
    }}
    try:
        message = probe_completion(
            "Call echo_status with status set to READY. Do not reply with plain text.",
            tools=[tool],
        )
        calls = message["tool_calls"]
        if not isinstance(calls, list) or len(calls) != 1 or calls[0]["type"] != "function":
            raise ValueError("expected exactly one function call")
        function = calls[0]["function"]
        if function["name"] != name or json.loads(function["arguments"]) != {"status": "READY"}:
            raise ValueError("unexpected function name or arguments")
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError(f"Tool call check failed: {error}") from error
    print(MODEL, "TOOL CALL READY")


def check_capabilities():
    require_model()
    check_structured_output()
    check_tool_calls()


if __name__ == "__main__":
    actions = {"prepare": prepare, "verify": verify, "start": start, "check": check,
               "check-capabilities": check_capabilities, "measure-start": measure_start}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    try:
        action = parser.parse_args().action
        runtime_override = os.environ.get("QWEN4_RUNTIME")
        if runtime_override:
            if action == "prepare":
                parser.error("QWEN4_RUNTIME points to a prepared runtime. Unset it for prepare.")
            RUNTIME = Path(runtime_override).resolve(strict=True)
            if not RUNTIME.is_dir():
                raise ValueError("QWEN4_RUNTIME must be a directory.")
        actions[action]()
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError, http.client.HTTPException) as exc:
        sys.exit(f"Model error: {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
