import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.analyze_offline import collect_samples
from scripts.kali_evidence import MAX_BYTES, cross_check
from scripts.sample_info import inspect_sample


class KaliEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "中文 文件.txt"
        self.path.write_bytes(b"local fixture\n")
        self.record = inspect_sample(self.path)

    @patch("scripts.kali_evidence.subprocess.run")
    def test_only_selected_bytes_are_transferred_after_opt_in(self, run):
        local = collect_samples([self.path])["A1"]
        run.assert_not_called()
        run.return_value.stdout = json.dumps({"mime_type": "text/plain", "sha256": local["sha256"]}).encode()
        checked = collect_samples([self.path], kali=True)["A1"]
        self.assertEqual(checked.pop("kali"), {"mime_type": "text/plain", "sha256_match": True})
        self.assertEqual(checked, local)
        command = run.call_args.args[0]
        self.assertEqual(command[-2], "kali-docker")
        self.assertIn("StrictHostKeyChecking=yes", command)
        self.assertNotIn(self.path.name, " ".join(command))
        for flag in ("--network none", "--pull=never", "--read-only", "--cap-drop ALL"):
            self.assertIn(flag, command[-1])
        self.assertEqual(run.call_args.kwargs["input"], self.path.read_bytes())

    @patch("scripts.kali_evidence.subprocess.run")
    def test_oversize_or_changed_attachment_is_not_sent(self, run):
        with self.assertRaisesRegex(ValueError, "16 MiB"):
            cross_check(self.path, dict(self.record, size_bytes=MAX_BYTES + 1))
        self.path.write_bytes(b"other fixture\n")
        with self.assertRaisesRegex(ValueError, "变化"):
            cross_check(self.path, self.record)
        run.assert_not_called()

    @patch("scripts.kali_evidence.subprocess.run")
    def test_unavailable_or_inconsistent_probe_keeps_local_evidence(self, run):
        for failure in (b"{}", b"bad", b'{"sha256":"wrong","mime_type":"text/plain"}',
                        subprocess.TimeoutExpired("ssh", 30), FileNotFoundError()):
            with self.subTest(failure=failure):
                run.side_effect = failure if isinstance(failure, Exception) else None
                run.return_value.stdout = failure
                record = collect_samples([self.path], kali=True)["A1"]
                self.assertIn("kali_error", record)
                self.assertNotIn("kali", record)
                self.assertEqual(record["sha256"], self.record["sha256"])
