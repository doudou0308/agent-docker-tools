import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.sample_info import format_markdown


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sample_info.py"


class SampleReportTests(unittest.TestCase):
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
        self.assertIn("| ELF architecture | Unknown |", contents)
        self.assertEqual(len(contents.splitlines()), 9)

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
            result = subprocess.run([sys.executable, SCRIPT, "--output", sample, sample],
                                    capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"refers to the sample", result.stderr)
            self.assertEqual(sample.read_bytes(), b"abc")
