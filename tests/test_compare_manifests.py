import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class ManifestComparisonTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.before = self.root / "before.jsonl"
        self.after = self.root / "after.jsonl"

    def compare(self, *options):
        return subprocess.run(
            [sys.executable, SCRIPTS / "compare_manifests.py", self.before, self.after, *options],
            capture_output=True,
        )

    def test_compares_real_grouped_and_ungrouped_snapshots(self):
        samples = self.root / "samples"
        samples.mkdir()
        for name in ("a", "b", "old"):
            (samples / name).write_bytes(b"one")
        batch = [sys.executable, SCRIPTS / "sample_info.py", samples, "--batch", "--output"]
        subprocess.run([*batch, self.before, "--unique"], check=True)
        subprocess.run([*batch, self.after], check=True)
        self.assertEqual(self.compare("--check").returncode, 0)

        (samples / "old").rename(samples / "new")
        (samples / "b").write_bytes(b"two")
        subprocess.run([*batch, self.after], check=True)
        result = self.compare("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "added": ["new"], "removed": ["old"],
            "changed": [{"name": "b", "before": hashlib.sha256(b"one").hexdigest(),
                         "after": hashlib.sha256(b"two").hexdigest()}],
        })
        output = self.root / "changes.json"
        self.assertEqual(self.compare("--output", output).returncode, 0)
        self.assertEqual(json.loads(output.read_bytes()), json.loads(result.stdout))

    def test_invalid_inputs_leave_previous_report_intact(self):
        self.before.write_bytes(b"")
        output = self.root / "saved"
        output.write_bytes(b"previous")
        valid = json.dumps({"name": "a", "sha256": "0" * 64}).encode()
        for invalid in (b"{", b"\xff", b'{"name":"b","error":"unreadable"}',
                        b'{"name":"b","sha256":"bad"}', valid):
            with self.subTest(invalid=invalid):
                self.after.write_bytes(valid + b"\n" + invalid)
                result = self.compare("--output", output)
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"after.jsonl:2:", result.stderr)
                self.assertEqual(output.read_bytes(), b"previous")
                self.assertEqual(result.stdout, b"")

    def test_ambiguous_fields_and_non_json_numbers_cannot_pass_check(self):
        valid = json.dumps({"name": "a", "sha256": "0" * 64})
        self.before.write_text(valid, encoding="utf-8")
        output = self.root / "saved"
        for field in ('"name":"other"', '"sha256":"' + "1" * 64 + '"',
                      '"size":NaN', '"size":Infinity', '"size":-Infinity'):
            with self.subTest(field=field):
                self.after.write_text("{" + field + "," + valid[1:], encoding="utf-8")
                output.write_bytes(b"previous")
                result = self.compare("--check", "--output", output)
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"after.jsonl:1:", result.stderr)
                self.assertEqual(output.read_bytes(), b"previous")

    def test_empty_manifests_and_output_aliases(self):
        self.before.touch()
        self.after.touch()
        result = self.compare("--check")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"added": [], "removed": [], "changed": []})
        for source in (self.before, self.after):
            self.assertEqual(self.compare("--output", source).returncode, 2)
            self.assertEqual(source.read_bytes(), b"")
