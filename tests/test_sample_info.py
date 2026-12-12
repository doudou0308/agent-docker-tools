import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.package_core import package
from scripts.sample_info import fingerprint, inspect_sample

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sample_info.py"


class SampleInfoTests(unittest.TestCase):
    def test_rejects_sample_changed_between_digest_and_identification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample"
            path.write_bytes(b"before")

            def identify(_stream):
                path.write_bytes(b"after")
                return "text/plain"

            with patch("scripts.sample_info.identify_mime", side_effect=identify):
                with self.assertRaisesRegex(OSError, "sample changed"):
                    inspect_sample(path, identify=True)

    def test_refuses_non_regular_files(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(OSError, "regular file"):
                fingerprint(Path(directory))
            if hasattr(os, "mkfifo"):
                pipe = Path(directory) / "pipe"
                os.mkfifo(pipe)
                result = subprocess.run([sys.executable, SCRIPT, pipe],
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 1)
                self.assertIn(b"regular file", result.stderr)

    def test_hash_and_byte_count(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "my sample"
            for data in (b"", b"abc", bytes(range(256)) * 4097):
                with self.subTest(size=len(data)):
                    path.write_bytes(data)
                    self.assertEqual(fingerprint(path), {
                        "name": path.name, "size_bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    })

    def test_batch_patterns_filter_before_grouping(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("0.tmp", "upper.TXT", "a.txt", "b.csv", "draft.txt", "x.csv"):
                (root / name).write_bytes(b"abc")
            command = [sys.executable, SCRIPT, "--batch", "--unique", root]
            output = subprocess.check_output(command + [
                "--include", "*.txt", "--include", "*.csv",
                "--exclude", "draft*", "--exclude", "x*",
            ])
            row = json.loads(output)
            self.assertEqual((row["name"], row["duplicates"]), ("a.txt", ["b.csv"]))
            self.assertEqual(subprocess.check_output(command + ["--exclude", "*"]), b"")

    def test_expected_sha256_reports_observed_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / "sample"
            sample.write_bytes(b"abc")
            digest = hashlib.sha256(b"abc").hexdigest()
            command = [sys.executable, SCRIPT, sample, "--expect-sha256"]
            report = subprocess.check_output(command + [digest.upper()])
            self.assertEqual(json.loads(report)["sha256"], digest)
            mismatch = subprocess.run(command + ["0" * 64], capture_output=True)
            self.assertEqual(mismatch.returncode, 1)
            self.assertEqual(mismatch.stdout, report)
            self.assertIn(digest.encode(), mismatch.stderr)

    def test_rejects_invalid_filter_and_digest_arguments(self):
        for flags in (["--exclude", "*"], ["--include", "*"], ["--expect-sha256", "short"],
                      ["--batch", "--expect-sha256", "f" * 64]):
            with self.subTest(flags=flags):
                result = subprocess.run([sys.executable, SCRIPT, "missing", *flags], capture_output=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, SCRIPT, Path(directory) / "missing"],
                                    capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"missing", result.stderr)
            self.assertEqual(result.stdout, b"")

    def test_packaged_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "core.zip"
            package(archive)
            with ZipFile(archive) as source:
                source.extractall(root)
            path = root / "sample with spaces.txt"
            path.write_bytes(b"abc")
            packaged = root / "agent-docker-tools-core/scripts/sample_info.py"
            for script in (SCRIPT, packaged):
                with self.subTest(script=script):
                    output = subprocess.check_output([sys.executable, script, path])
                    self.assertEqual(json.loads(output), {
                        "name": path.name, "size_bytes": 3,
                        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                    })
