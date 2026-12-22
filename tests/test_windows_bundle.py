import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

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
                            ("verify", "verify_windows_bundle"), ("benchmark", "benchmark_offline")):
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

    def test_only_named_client_files_are_shipped(self):
        source = self.root / "source"
        wanted = {
            "LICENSE", "scripts/analyze_offline.py", "scripts/kali_evidence.py",
            "scripts/offline_ui.py", "scripts/sample_info.py", "scripts/verify_windows_bundle.py",
            "scripts/benchmark_offline.py",
            "scripts/offline_ui_static/index.html", "scripts/offline_ui_static/app.js",
            "scripts/offline_ui_static/app.css",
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
            "examples/transfer.log", "examples/problem.txt",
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
