import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.package_core import package
from scripts.sample_info import PROBE_SIZE, decode_text, fingerprint, inspect_sample, write_report

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sample_info.py"


class SampleInfoTests(unittest.TestCase):
    def test_preview_keeps_first_bytes_after_reading_larger_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.txt"
            data = b"first bytes\n" + b"x" * PROBE_SIZE
            path.write_bytes(data)
            report = inspect_sample(path, preview_bytes=12)
            self.assertEqual(report["text_preview"], "first bytes\n")
            self.assertEqual(report["header_hex"], data[:32].hex(" "))
            self.assertEqual(report["sha256"], hashlib.sha256(data).hexdigest())
            self.assertTrue(report["text_truncated"])
            for limit in (-1, PROBE_SIZE + 1):
                with self.assertRaises(ValueError):
                    inspect_sample(path, preview_bytes=limit)

    def test_preview_decodes_bom_and_clipped_utf8_but_not_binary(self):
        data = "日志".encode("utf-8-sig")
        self.assertEqual(decode_text(data[:-1], truncated=True), "日")
        with self.assertRaises(UnicodeDecodeError):
            decode_text(data[:-1], truncated=False)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample"
            path.write_bytes(data)
            self.assertEqual(inspect_sample(path, preview_bytes=8)["text_preview"], "日")
            self.assertFalse(inspect_sample(path, preview_bytes=9)["text_truncated"])
            for binary in (b"", b"a\0b", b"a\xffb"):
                path.write_bytes(binary)
                self.assertNotIn("text_preview", inspect_sample(path, preview_bytes=8))

    def test_preview_and_existing_elf_details_match(self):
        ident = b"\x7fELF" + bytes([1, 2, 1]) + bytes(9)
        header = struct.pack(">HHIIIIIHHHHHH", 2, 20, 1, 0, 0, 0, 0, 52, 0, 0, 0, 0, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample"
            path.write_bytes(ident + header)
            data = inspect_sample(path, preview_bytes=32, elf_details=True)
            self.assertEqual(data["signature"], "ELF")
            self.assertEqual(data["elf_type"], "EXEC")
            self.assertEqual(data["elf_class"], "ELF32")
            self.assertEqual(data["byte_order"], "big endian")
            self.assertEqual(data["architecture"], "powerpc")
            self.assertEqual(data["elf"], {"class_bits": 32, "byte_order": "big", "machine": 20})

    def test_zip_preview_lists_only_bounded_names_and_never_reads_members(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample"
            with ZipFile(path, "w") as archive:
                archive.writestr("目录/说明.txt", "private data")
                archive.writestr("x" * 120, "more data")
                for i in range(12):
                    archive.writestr(f"{i}.txt", "")
            with patch.object(ZipFile, "open", side_effect=AssertionError("member opened")):
                data = inspect_sample(path, preview_bytes=256)
            self.assertEqual(data["signature"], "ZIP")
            self.assertNotIn("zip_directory", fingerprint(path))
            listing = data["zip_directory"]
            self.assertEqual(listing["entry_count"], 14)
            self.assertTrue(listing["truncated"])
            self.assertEqual(len(listing["entries"]), 12)
            self.assertEqual(listing["entries"][0], "目录/说明.txt")
            self.assertEqual(listing["entries"][1], "x" * 95 + "…")
            self.assertNotIn("private data", json.dumps(data))

    def test_zip_preview_keeps_digest_if_metadata_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.zip"
            with ZipFile(path, "w"):
                pass
            listing = inspect_sample(path, preview_bytes=256)["zip_directory"]
            self.assertEqual(listing, {"entry_count": 0, "entries": [], "truncated": False})
            with patch("scripts.sample_info.ZIP_METADATA_BYTES", 10):
                data = inspect_sample(path, preview_bytes=256)
            self.assertEqual(data["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertTrue(data["zip_directory"]["truncated"])
            self.assertIn("error", data["zip_directory"])
            path.write_bytes(b"PK\x03\x04")
            data = inspect_sample(path, preview_bytes=256)
            self.assertIn("error", data["zip_directory"])
            self.assertEqual(data["size_bytes"], 4)

    def test_publish_new_report_preserves_file_created_while_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.md"

            def records():
                yield "first"
                output.write_bytes(b"concurrent report")

            with self.assertRaises(FileExistsError):
                write_report(output, records(), overwrite=False)
            self.assertEqual(output.read_bytes(), b"concurrent report")
            self.assertEqual(list(output.parent.iterdir()), [output])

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
        for flags in (["--exclude", "*"], ["--include", "*"], ["--recursive"], ["--expect-sha256", "short"],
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
