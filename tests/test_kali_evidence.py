import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.analyze_offline import collect_samples, has_partial_evidence, report_markdown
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
    def test_reuses_only_matching_content_within_one_report(self, run):
        other = self.path.with_name("other.txt")
        other.write_bytes(b"other fixture\n")
        copy = self.path.with_name("副本.bin")
        copy.write_bytes(self.path.read_bytes())
        samples = [self.path, other, copy, self.path]
        local = collect_samples(samples)
        replies = [json.dumps({"sha256": local[key]["sha256"], "mime_type": "text/plain"}).encode()
                   for key in ("A1", "A2", "A1")]
        run.side_effect = [subprocess.CompletedProcess([], 0, stdout=data) for data in replies]

        records = collect_samples(samples, kali=True)
        self.assertFalse(has_partial_evidence(records))
        self.assertEqual([call.kwargs["input"] for call in run.call_args_list],
                         [self.path.read_bytes(), other.read_bytes()])
        self.assertEqual(list(records), list(local))
        for label, record in records.items():
            expected = {"mime_type": "text/plain", "sha256_match": True}
            if label in ("A3", "A4"):
                expected["reused_from"] = "A1"
            self.assertEqual(record, {**local[label], "kali": expected})
        report = report_markdown(records, {"summary": {"text": "核对", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []})
        self.assertEqual(report.count('"reused_from": "A1"'), 2)

        fresh = collect_samples([copy], kali=True)
        self.assertEqual(run.call_count, 3)
        self.assertNotIn("reused_from", fresh["A1"]["kali"])

    @patch("scripts.kali_evidence.subprocess.run")
    def test_failed_check_is_not_reused_or_retroactively_replaced(self, run):
        good = json.dumps({"sha256": self.record["sha256"], "mime_type": "text/plain"}).encode()
        run.side_effect = [
            subprocess.CompletedProcess([], 0, stdout=b'{"sha256":"wrong","mime_type":"text/plain"}'),
            subprocess.CompletedProcess([], 0, stdout=good),
        ]
        records = collect_samples([self.path] * 3, kali=True)
        self.assertEqual(run.call_count, 2)
        self.assertTrue(has_partial_evidence(records))
        self.assertIn("kali_error", records["A1"])
        self.assertNotIn("kali", records["A1"])
        self.assertNotIn("reused_from", records["A2"]["kali"])
        self.assertEqual(records["A3"]["kali"]["reused_from"], "A2")

    @patch("scripts.kali_evidence.subprocess.run")
    def test_duplicate_is_rechecked_locally_before_reuse(self, run):
        copy = self.path.with_name("copy.txt")
        copy.write_bytes(self.path.read_bytes())
        run.return_value.stdout = json.dumps({"sha256": self.record["sha256"], "mime_type": "text/plain"}).encode()

        def inspect_then_change(path, **options):
            result = inspect_sample(path, **options)
            if path == copy:
                copy.write_bytes(b"other fixture\n")
            return result

        with patch("scripts.analyze_offline.inspect_sample", side_effect=inspect_then_change):
            records = collect_samples([self.path, copy], kali=True)
        run.assert_called_once()
        self.assertIn("变化", records["A2"]["kali_error"])
        self.assertNotIn("kali", records["A2"])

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
