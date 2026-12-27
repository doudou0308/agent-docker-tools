from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.sample_info import format_markdown, report_directory, write_report


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sample_info.py"


class SampleReportTests(unittest.TestCase):
    def test_atomic_write_accepts_long_report_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / ("r" * 247 + ".json")
            output.write_bytes(b"previous\n")
            write_report(output, ['{"status": "updated"}'])
            self.assertEqual(output.read_bytes(), b'{"status": "updated"}\n')
            self.assertEqual(list(root.iterdir()), [output])

    def test_unique_batch_reuses_only_successful_mime_probes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            for name in ("a", "b", "c"):
                (samples / name).write_bytes(b"repeated")
            output = root / "report.jsonl"
            with patch("scripts.sample_info.identify_mime",
                       side_effect=[OSError("temporary failure"), "text/plain"]) as probe:
                self.assertEqual(report_directory(samples, output, identify=True, unique=True), 1)
                self.assertEqual(probe.call_count, 2)
            failed, representative = (json.loads(line) for line in output.read_text().splitlines())
            self.assertEqual((failed["name"], failed["error"]), ("a", "temporary failure"))
            self.assertEqual(representative["name"], "b")
            self.assertEqual(representative["duplicates"], ["c"])
            self.assertEqual(representative["mime_type"], "text/plain")

    def test_default_batch_identifies_each_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            for name in ("a", "b"):
                (samples / name).write_bytes(b"repeated")
            with patch("scripts.sample_info.identify_mime", return_value="text/plain") as probe:
                self.assertEqual(report_directory(samples, root / "report.jsonl", identify=True), 0)
                self.assertEqual(probe.call_count, 2)

    def test_batch_unique_groups_by_content_and_keeps_filename_order(self):
        with tempfile.TemporaryDirectory() as directory:
            samples = Path(directory)
            for name, content in (("z-copy", b"alpha"), ("a-first", b"alpha"), ("b-other", b"bravo")):
                (samples / name).write_bytes(content)
            result = subprocess.check_output([sys.executable, SCRIPT, "--batch", "--unique", samples])
            first, second = [json.loads(line) for line in result.splitlines()]
            self.assertEqual((first["name"], first["duplicates"]), ("a-first", ["z-copy"]))
            self.assertEqual((second["name"], second["duplicates"]), ("b-other", []))

    def test_partial_write_preserves_existing_report_and_removes_temporary_file(self):
        def failing_lines():
            yield "first line"
            raise OSError("sample disappeared")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "report.jsonl"
            output.write_bytes(b"previous report\n")
            with self.assertRaisesRegex(OSError, "sample disappeared"):
                write_report(output, failing_lines())
            self.assertEqual(output.read_bytes(), b"previous report\n")
            self.assertEqual(list(root.iterdir()), [output])

    def test_batch_orders_files_and_skips_nested_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            (samples / "z.txt").write_bytes(b"z")
            (samples / "a file.txt").write_bytes(b"a")
            (samples / "nested").mkdir()
            (samples / "nested" / "ignored.txt").write_bytes(b"ignored")
            if os.name != "nt":
                (samples / "sample link").symlink_to("a file.txt")
            output = root / "report.jsonl"
            stdout = subprocess.check_output([sys.executable, SCRIPT, "--batch", samples])
            records = [json.loads(line) for line in stdout.splitlines()]
            self.assertEqual([record["name"] for record in records], ["a file.txt", "z.txt"])
            self.assertTrue(all("sha256" in record for record in records))
            subprocess.run([sys.executable, SCRIPT, "--batch", samples, "--output", output], check=True)
            self.assertEqual(output.read_bytes().splitlines(), stdout.splitlines())

    def test_recursive_batch_filters_basenames_and_groups_in_relative_path_order(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("a/子目录/copy.txt", "a.txt", "draft-folder/copy.txt", "a/draft-copy.txt",
                         "a/other.TXT", "a/other.bin", "B.txt"):
                sample = root / name
                sample.parent.mkdir(parents=True, exist_ok=True)
                sample.write_bytes(b"other" if name == "B.txt" else b"same")
            (root / "empty").mkdir()
            result = subprocess.check_output([
                sys.executable, SCRIPT, "--batch", "--recursive", "--unique",
                "--include", "*.txt", "--exclude", "draft-*", root,
            ])
            first, second = map(json.loads, result.splitlines())
            self.assertEqual((first["name"], first["duplicates"]), ("B.txt", []))
            self.assertEqual(second["name"], "a.txt")
            self.assertEqual(second["duplicates"], ["a/子目录/copy.txt", "draft-folder/copy.txt"])

    def test_recursive_batch_skips_linked_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            (root / "outside").mkdir()
            (root / "outside/file").write_bytes(b"outside")
            (samples / "inside").write_bytes(b"inside")
            if os.name == "nt":
                subprocess.run(["cmd", "/d", "/c", "mklink", "/J", r"samples\link", "outside"],
                               cwd=root, check=True, capture_output=True)
            else:
                (samples / "link").symlink_to(root / "outside", target_is_directory=True)
                (samples / "linked-file").symlink_to(root / "outside/file")
            result = subprocess.check_output([sys.executable, SCRIPT, "--batch", "--recursive", samples])
            self.assertEqual(json.loads(result)["name"], "inside")

    def test_recursive_batch_reports_unreadable_subdirectory_and_continues(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            blocked = samples / "nested/blocked"
            blocked.mkdir(parents=True)
            (samples / "nested/good.txt").write_bytes(b"good")
            output = root / "report.jsonl"
            iterdir = Path.iterdir

            def restricted(path):
                if path == blocked:
                    raise PermissionError("access denied")
                return iterdir(path)

            with patch.object(Path, "iterdir", restricted):
                status = report_directory(samples, output, identify=False, recursive=True, include=["*.txt"])
            self.assertEqual(status, 1)
            failed, good = map(json.loads, output.read_bytes().splitlines())
            self.assertEqual(failed, {"name": "nested/blocked", "error": "access denied"})
            self.assertEqual(good["name"], "nested/good.txt")

    def test_batch_rejects_output_inside_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sample = root / "sample"
            sample.write_bytes(b"abc")
            result = subprocess.run([sys.executable, SCRIPT, "--batch", root, "--output", sample],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"outside the input directory", result.stderr)
            self.assertEqual(sample.read_bytes(), b"abc")

    def test_batch_rejects_output_under_a_sample_subdirectory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "nested"
            nested.mkdir()
            output = nested / "report.jsonl"
            result = subprocess.run([sys.executable, SCRIPT, "--batch", root, "--output", output],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertFalse(output.exists())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO fixture requires POSIX")
    def test_batch_preserves_partial_report_and_returns_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            os.mkfifo(samples / "a-pipe")
            (samples / "z-file").write_bytes(b"abc")
            output = root / "report.jsonl"
            result = subprocess.run([sys.executable, SCRIPT, "--batch", samples, "--output", output],
                                    timeout=5)
            self.assertEqual(result.returncode, 1)
            first, second = [json.loads(line) for line in output.read_text().splitlines()]
            self.assertEqual(first["name"], "a-pipe")
            self.assertIn("regular file", first["error"])
            self.assertEqual(second["name"], "z-file")
            self.assertEqual(second["size_bytes"], 3)

    @unittest.skipUnless(shutil.which("file"), "file is needed for MIME identification")
    def test_cli_identifies_text_and_opaque_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "-sample with spaces"
            for contents, mime_type in ((b"plain text\n", "text/plain"),
                                        (b"\x00\x80\x00\xff", "application/octet-stream")):
                with self.subTest(mime_type=mime_type):
                    path.write_bytes(contents)
                    data = subprocess.check_output([sys.executable, SCRIPT, "--identify", path])
                    report = json.loads(data)
                    self.assertEqual(report["mime_type"], mime_type)
                    self.assertNotIn("architecture", report)
                    self.assertEqual(path.read_bytes(), contents)

    def test_markdown_does_not_interpret_markup_in_names(self):
        contents = format_markdown({
            "name": "a|<script>\n[target](https://example.com)",
            "size_bytes": 3,
            "sha256": "digest",
            "mime_type": "text/plain",
        })
        self.assertIn("a&#124;&#60;script&#62;&#92;n", contents)
        self.assertIn("| MIME type | text/plain |", contents)
        self.assertIn("| ELF architecture | Unknown |", contents)
        self.assertEqual(len(contents.splitlines()), 9)

    def test_markdown_preserves_filename_on_utf8_and_ascii_stdout(self):
        report = format_markdown({
            "name": "样.txt",
            "size_bytes": 3,
            "sha256": "digest",
            "mime_type": "text/plain",
        })
        for encoding, errors, filename in (("utf-8", "strict", "样.txt"),
                                           ("ascii", "strict", "&#26679;.txt"),
                                           ("ascii", "replace", "&#26679;.txt"),
                                           ("ascii", "ignore", "&#26679;.txt")):
            with self.subTest(encoding=encoding, errors=errors):
                result = io.BytesIO()
                with io.TextIOWrapper(result, encoding=encoding, errors=errors) as stdout, redirect_stdout(stdout):
                    write_report(None, [report])
                    stdout.flush()
                    output = result.getvalue().decode(encoding)
                self.assertIn(f"| Name | {filename} |", output)

    def test_failed_output_does_not_touch_existing_report_or_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sample = root / "sample"
            sample.write_bytes(b"abc")
            output = root / "report.json"
            subprocess.run([sys.executable, SCRIPT, "--output", output, sample], check=True)
            report = output.read_bytes()
            self.assertEqual(json.loads(report)["size_bytes"], 3)

            result = subprocess.run([sys.executable, SCRIPT, "--output", output, root / "missing"],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(output.read_bytes(), report)
            result = subprocess.run([sys.executable, SCRIPT, "--identify", "--output", sample, sample],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"refers to the sample", result.stderr)
            self.assertEqual(sample.read_bytes(), b"abc")
