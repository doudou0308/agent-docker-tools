import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import analyze_offline as client
from scripts import package_windows_offline as package
from scripts.verify_windows_bundle import MANIFEST, MAX_MANIFEST_BYTES, PYTHON_FILES, verify


class WindowsBundleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "客户端 副本"
        self.archive = self.root / package.PYTHON_ARCHIVE
        with ZipFile(self.archive, "w") as archive:
            for name in PYTHON_FILES:
                archive.writestr(name, b"python314.zip\r\n.\r\n" if name == "python314._pth" else b"test")
        digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()
        pin = patch.object(package, "PYTHON_SHA256", digest)
        pin.start()
        self.addCleanup(pin.stop)

    def test_portable_copy_verifies_and_accepts_user_reports(self):
        count = package.build(self.root, self.output)
        copied = self.root / "另一台电脑"
        shutil.copytree(self.output, copied)
        (copied / "分析结果.md").write_text("测试", encoding="utf-8")
        self.assertEqual(verify(copied), count)
        source, = json.loads((copied / "SOURCES.json").read_text(encoding="utf-8"))
        self.assertEqual(source["sha256"], package.PYTHON_SHA256)
        self.assertEqual(source["bytes"], self.archive.stat().st_size)
        self.assertIn("..\\scripts", (copied / "python/python314._pth").read_text().splitlines())
        for cmd, target in (("analyze", "analyze_offline"), ("open-ui", "offline_ui"),
                            ("verify", "verify_windows_bundle"), ("benchmark", "benchmark_offline"),
                            ("acceptance", "offline_acceptance"),
                            ("sample-info", "sample_info"), ("compare-manifests", "compare_manifests"),
                            ("manifest-history", "manifest_history")):
            launch = (copied / (cmd + ".cmd")).read_bytes()
            self.assertIn(b'"%~dp0python\\python.exe" -B "%~dp0scripts\\' + target.encode() + b'.py"', launch)
            self.assertTrue(launch.endswith(b"exit /b %errorlevel%\r\n"))
            # The host Python substitutes for the synthetic runtime. Start outside
            # the source tree to detect any missing imports in the assembled copy.
            subprocess.run([sys.executable, "-B", "-S", copied / "scripts" / (target + ".py"), "--help"],
                           cwd=self.root, capture_output=True, check=True, timeout=15,
                           env={**os.environ, "PYTHONIOENCODING": "ascii"})
        self.assertIn("expected=71ab observed=29ff", (copied / "examples/transfer.log").read_text(encoding="utf-8"))
        validator = copied / "scripts/verify_windows_bundle.py"
        command = [sys.executable, "-B", validator, copied]
        subprocess.run(command, cwd=self.root, check=True, capture_output=True)
        (copied / "scripts/offline_ui_static/app.js").write_bytes(b"changed")
        failure = subprocess.run(command, cwd=self.root, capture_output=True)
        self.assertEqual(failure.returncode, 1)
        self.assertIn(b"SHA-256 mismatch: scripts/offline_ui_static/app.js", failure.stderr)

    def test_portable_manifest_review_runs_without_model(self):
        package.build(self.root, self.output)
        before, middle, after = [self.output / "examples" / f"review-{name}.jsonl"
                                 for name in ("before", "middle", "after")]

        def run(script, *args):
            result = subprocess.run(
                [sys.executable, "-B", "-S", self.output / "scripts" / f"{script}.py", *args],
                cwd=self.root, capture_output=True, check=True, timeout=15,
            )
            return result.stdout

        samples = self.root / "待扫描 资料"
        samples.mkdir()
        (samples / "本地.txt").write_text("sample", encoding="utf-8")
        manifest = self.root / "新清单.jsonl"
        run("sample_info", samples, "--batch", "--recursive", "--output", manifest)
        self.assertEqual(json.loads(manifest.read_text(encoding="utf-8"))["name"], "本地.txt")
        run("compare_manifests", before, after, "--check")
        history = json.loads(run("manifest_history", before, middle, after))
        self.assertEqual(history["unchanged"], 1)
        self.assertEqual({row["name"]: row["kind"] for row in history["files"]},
                         {"draft.txt": "transient", "notes.txt": "restored"})
        for script, inputs in (("compare_manifests", (before, middle)),
                               ("manifest_history", (before, middle, after))):
            report = self.root / f"{script}.html"
            run(script, *inputs, "--format", "html", "--output", report)
            html = report.read_text(encoding="utf-8")
            self.assertIn("notes.txt", html)
            self.assertIn("draft.txt", html)

        (self.output / "scripts/manifest_history.html").unlink()
        with self.assertRaisesRegex(ValueError, "scripts/manifest_history.html"):
            verify(self.output)

    def test_portable_cli_round_trips_evidence_over_loopback(self):
        package.build(self.root, self.output)
        requests = []

        class ModelHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path, body))
                analysis = {"summary": {"text": "核对题面", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}
                data = json.dumps({"choices": [{
                    "finish_reason": "stop", "message": {"content": json.dumps(analysis)},
                }]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_args):
                pass

        with HTTPServer(("127.0.0.1", 0), ModelHandler) as server:
            worker = Thread(target=server.serve_forever, args=(0.02,))
            worker.start()
            try:
                env = {**os.environ, "QWEN4_PORT": str(server.server_port)}
                script = self.output / "scripts/analyze_offline.py"
                problem = self.output / "examples/problem.txt"
                text = self.output / "examples/transfer.log"
                binary = self.root / "二进制.bin"
                binary.write_bytes(b"\x89PNG\r\n\x1a\n\0\xff")
                missing = self.root / "缺失.bin"
                for number, (sample, code) in enumerate(((None, 0), (text, 0), (binary, 0), (missing, 3))):
                    with self.subTest(sample=sample):
                        report = self.root / f"报告 {number}.md"
                        command = [sys.executable, "-B", "-S", script, "--problem", problem, "--output", report]
                        if sample is not None:
                            command += ["--sample", sample]
                        result = subprocess.run(command, cwd=self.root, env=env, capture_output=True, timeout=15)
                        self.assertEqual(result.returncode, code, result.stderr.decode("utf-8", errors="replace"))
                        saved = report.read_text(encoding="utf-8")
                        self.assertEqual(sum(line.startswith("## ") for line in saved.splitlines()), 4)
                        path, body = requests[number]
                        self.assertEqual(path, "/v1/chat/completions")
                        self.assertEqual(body["model"], client.MODEL_ID)
                        self.assertFalse(body["stream"])
                        records = json.loads(body["messages"][1]["content"])
                        snapshot = json.loads(report.with_suffix(".evidence.json").read_text(encoding="utf-8"))
                        self.assertEqual(snapshot["records"], records)
                        if sample is None:
                            self.assertEqual(list(records), ["P1"])
                        elif code == 3:
                            self.assertIn("error", records["A1"])
                            self.assertIn("缺失.bin 未能读取", saved)
                        else:
                            contents = sample.read_bytes()
                            digest = hashlib.sha256(contents).hexdigest()
                            self.assertEqual(records["A1"]["size_bytes"], len(contents))
                            self.assertEqual(records["A1"]["sha256"], digest)
                            self.assertIn(digest, saved)
                            if sample == binary:
                                self.assertEqual(records["A1"]["signature"], "PNG")
                            else:
                                self.assertIn("expected=71ab observed=29ff", saved)
                self.assertEqual(len(requests), 4)
            finally:
                server.shutdown()
                worker.join()

    def test_only_named_client_files_are_shipped(self):
        source = self.root / "source"
        wanted = {
            "LICENSE", "scripts/analyze_offline.py", "scripts/kali_evidence.py",
            "scripts/offline_ui.py", "scripts/sample_info.py", "scripts/verify_windows_bundle.py",
            "scripts/benchmark_offline.py", "scripts/offline_acceptance.py",
            "scripts/offline_ui_static/index.html", "scripts/offline_ui_static/app.js",
            "scripts/offline_ui_static/app.css",
            "scripts/compare_manifests.py", "scripts/manifest_review.html",
            "scripts/manifest_history.py", "scripts/history_report.py", "scripts/manifest_history.html",
            "examples/review-before.jsonl", "examples/review-middle.jsonl", "examples/review-after.jsonl",
        }
        for name in wanted | {"docs/windows-offline-bundle.md", "kali-docker.json", "scripts/extra.py",
                              "scripts/offline_ui_static/private.txt", "samples/personal.txt"}:
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        with patch.object(package, "ROOT", source):
            package.build(self.root, self.output)
        files = {p.relative_to(self.output).as_posix() for p in self.output.rglob("*") if p.is_file()}
        self.assertEqual(files, wanted | {"python/" + name for name in PYTHON_FILES} | {
            "analyze.cmd", "verify.cmd", "open-ui.cmd", "benchmark.cmd", "README.md", "SOURCES.json", MANIFEST,
            "sample-info.cmd", "compare-manifests.cmd", "manifest-history.cmd",
            "examples/transfer.log", "examples/problem.txt", "examples/topic.txt", "examples/binary.txt",
            "examples/header.elf", "acceptance.cmd",
        })
        extra = self.output / "scripts/extra.py"
        extra.touch()
        with self.assertRaisesRegex(ValueError, "Unexpected program file"):
            verify(self.output)

    def test_bundle_extracts_the_verified_copy(self):
        verify_digest = package.sha256_file

        def replace_download_after_hash(path):
            checksum = verify_digest(path)
            if path.name == package.PYTHON_ARCHIVE:
                self.archive.write_bytes(b"replacement")
            return checksum

        with patch.object(package, "sha256_file", side_effect=replace_download_after_hash):
            count = package.build(self.root, self.output)
        self.assertEqual(self.archive.read_bytes(), b"replacement")
        self.assertEqual(verify(self.output), count)

    def test_bad_source_and_missing_input_leave_no_partial_bundle(self):
        original = self.archive.read_bytes()
        self.archive.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Source SHA-256 mismatch"):
            package.build(self.root, self.output)
        self.archive.write_bytes(original)
        with patch.object(package, "ROOT", self.root), self.assertRaises(FileNotFoundError):
            package.build(self.root, self.output)
        self.assertEqual(list(self.root.iterdir()), [self.archive])
        self.output.mkdir()
        marker = self.output / "keep"
        marker.touch()
        with self.assertRaises(FileExistsError):
            package.build(self.root, self.output)
        self.assertTrue(marker.exists())

    def test_manifest_size_limit_accepts_crlf(self):
        package.build(self.root, self.output)
        manifest = self.output / MANIFEST
        crlf = manifest.read_bytes().replace(b"\n", b"\r\n")
        self.assertEqual(len(crlf), MAX_MANIFEST_BYTES)
        manifest.write_bytes(crlf)
        verify(self.output)
        manifest.write_bytes(crlf + b"x")
        with self.assertRaisesRegex(ValueError, "inventory size limit"):
            verify(self.output)

    def test_missing_files_and_invalid_manifest_are_rejected(self):
        package.build(self.root, self.output)
        manifest = self.output / MANIFEST
        lines = manifest.read_bytes().splitlines(keepends=True)
        for kind, content in (("empty", b""), ("partial", lines[0]), ("duplicate", lines[0] * 2),
                              ("bad digest", b"x" * 64 + b"  LICENSE\n"),
                              ("unknown", b"0" * 64 + b"  unknown.txt\n")):
            with self.subTest(kind=kind):
                manifest.write_bytes(content)
                with self.assertRaises(ValueError):
                    verify(self.output)
        manifest.write_bytes(b"".join(lines))
        (self.output / "scripts/sample_info.py").unlink()
        with self.assertRaisesRegex(ValueError, "scripts/sample_info.py"):
            verify(self.output)
