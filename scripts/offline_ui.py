"""Serve the sample workspace and local analysis UI on Windows loopback."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import stat
import sys
from threading import Lock
from time import monotonic
import webbrowser

if __package__:
    from . import analyze_offline as client
else:
    import analyze_offline as client


STATIC = Path(__file__).with_name("offline_ui_static")
PAGE = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def workspace_path(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请输入样本目录的完整路径。")
    path = Path(value.strip().strip('"'))
    if not path.is_absolute() or path.drive.startswith("\\\\"):
        raise ValueError("请选择本地磁盘上的完整目录路径。")
    root = path.resolve(strict=True)
    if root.drive.startswith("\\\\") or not root.is_dir():
        raise ValueError("请选择本地样本目录。")
    return root


def ordinary_file(info):
    return stat.S_ISREG(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def list_files(workspace):
    files = []
    with os.scandir(workspace) as entries:
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            if ordinary_file(info):
                files.append({"name": entry.name, "size": info.st_size})
    return sorted(files, key=lambda item: (item["name"].casefold(), item["name"]))


def selected_paths(workspace, names):
    if not isinstance(names, list) or len(names) > client.MAX_SAMPLES:
        raise ValueError(f"每次最多选择 {client.MAX_SAMPLES} 个样本。")
    paths = []
    for name in names:
        if (not isinstance(name, str) or name in ("", ".", "..")
                or any(char in name for char in ("/", "\\", ":", "\x00"))):
            raise ValueError("请选择载入工作区中的样本文件。")
        path = workspace / name
        if path in paths:
            raise ValueError(f"重复选择了附件：{name}")
        # Let collect_samples report a file removed since the workspace was loaded.
        try:
            info = path.lstat()
        except FileNotFoundError:
            paths.append(path)
            continue
        if not ordinary_file(info) or path.resolve().parent != workspace:
            raise ValueError(f"样本须为工作区中的普通文件：{name}")
        paths.append(path)
    return paths


class AppServer(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, workspace=""):
        self.model_base_url = client.model_base_url()
        super().__init__(("127.0.0.1", 0), AppHandler)
        self.workspace = workspace
        self.key = secrets.token_urlsafe(24)
        self.run_lock = Lock()


class AppHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, *_args):
        return

    def send_bytes(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def send_json(self, status, payload):
        self.send_bytes(status, "application/json; charset=utf-8", json.dumps(payload).encode("utf-8"))

    def authorized(self):
        header = self.headers.get("X-ADT-Session", "").encode("utf-8")
        if secrets.compare_digest(header, self.server.key.encode("ascii")):
            return True
        self.send_json(403, {"error": "请通过启动器打开本地界面。"})
        return False

    def do_GET(self):
        if self.path == "/api/config":
            if self.authorized():
                self.send_json(200, {
                    "model": client.MODEL_ID, "modelBaseUrl": self.server.model_base_url,
                    "workspace": str(self.server.workspace),
                    "maxSamples": client.MAX_SAMPLES, "maxPromptBytes": client.MAX_INPUT_BYTES,
                })
            return
        if self.path not in PAGE:
            self.send_json(404, {"error": "页面不存在。"})
            return
        name, kind = PAGE[self.path]
        self.send_bytes(200, kind, (STATIC / name).read_bytes())

    def do_POST(self):
        if not self.authorized():
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 128 * 1024:
                raise ValueError("请求超过界面允许的大小。")
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("请求格式有误。")
            if self.path == "/api/workspace":
                workspace = workspace_path(body.get("workspace"))
                self.send_json(200, {"workspace": str(workspace), "files": list_files(workspace)})
            elif self.path in ("/api/analyze", "/api/quit"):
                self.run_action(body)
            else:
                self.send_json(404, {"error": "操作不存在。"})
        except (OSError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
        except RuntimeError as error:
            self.send_json(502, {"error": str(error)})

    def run_action(self, body):
        if not self.server.run_lock.acquire(blocking=False):
            self.send_json(409, {"error": "本地模型正在处理请求，请等待当前分析完成。"})
            return
        try:
            if self.path == "/api/quit":
                self.send_json(200, {"closed": True})
                self.server.shutdown()
                return
            start = monotonic()
            prompt = body.get("prompt")
            evidence = body.get("evidence", "")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("请输入题面。")
            if not isinstance(evidence, str):
                raise ValueError("线索必须为文本。")
            names = body.get("samples", [])
            kali = body.get("kali", False)
            if not isinstance(kali, bool) or (kali and not names):
                raise ValueError("使用 Kali 复核时请先选择附件。")
            workspace = workspace_path(body.get("workspace")) if names else None
            paths = selected_paths(workspace, names)
            records = {"P1": client.text_record("题面", prompt.encode("utf-8"))}
            if evidence.strip():
                records["E1"] = client.text_record("补充线索", evidence.encode("utf-8"))
            records.update(client.collect_samples(paths, kali=True) if kali else client.collect_samples(paths))
            report, model_error = client.run_analysis(records)
            partial = model_error is not None or client.has_partial_evidence(records)
            self.send_json(200, {"report": report, "seconds": round(monotonic() - start, 1),
                                 "partial": partial, "modelFailed": model_error is not None,
                                 "evidence": client.evidence_manifest(records)})
        finally:
            self.server.run_lock.release()


def main():
    parser = argparse.ArgumentParser(description="打开 Windows 本地离线分析界面。")
    parser.add_argument("--workspace", type=Path, help="启动时载入的样本目录")
    parser.add_argument("--no-browser", action="store_true", help="只打印本地地址")
    args = parser.parse_args()
    workspace = ""
    if args.workspace is not None:
        try:
            workspace = str(workspace_path(str(args.workspace.absolute())))
        except (OSError, ValueError) as error:
            parser.exit(1, f"工作区不可用：{error}\n")
    try:
        server = AppServer(workspace)
    except (OSError, ValueError) as error:
        parser.exit(1, f"界面启动失败：{error}\n")
    with server:
        url = f"http://127.0.0.1:{server.server_port}/#{server.key}"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    main()
