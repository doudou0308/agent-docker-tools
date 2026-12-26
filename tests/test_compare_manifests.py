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

    def test_renaming_a_group_representative_keeps_the_other_copy_unchanged(self):
        samples = self.root / "samples"
        samples.mkdir()
        for name in ("a.txt", "b.txt"):
            (samples / name).write_bytes(b"same")
        batch = [sys.executable, SCRIPTS / "sample_info.py", samples, "--batch", "--unique", "--output"]
        subprocess.run([*batch, self.before], check=True)
        (samples / "a.txt").rename(samples / "z.txt")
        subprocess.run([*batch, self.after], check=True)

        default = self.compare("--check")
        self.assertEqual(default.returncode, 1, default.stderr)
        self.assertEqual(json.loads(default.stdout), {
            "added": ["z.txt"], "removed": ["a.txt"], "changed": [],
        })
        result = self.compare("--detect-renames", "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "added": [], "removed": [], "changed": [],
            "renamed": [{"from": "a.txt", "to": "z.txt", "sha256": hashlib.sha256(b"same").hexdigest()}],
        })

    def test_recursive_manifests_distinguish_same_names_and_detect_moves(self):
        samples = self.root / "samples"
        for folder in ("left", "right"):
            (samples / folder).mkdir(parents=True)
            (samples / folder / "item.txt").write_bytes(b"same")
        batch = [sys.executable, SCRIPTS / "sample_info.py", samples, "--batch", "--recursive", "--output"]
        subprocess.run([*batch, self.before, "--unique"], check=True)
        (samples / "left/item.txt").rename(samples / "moved.txt")
        (samples / "right/item.txt").write_bytes(b"changed")
        subprocess.run([*batch, self.after], check=True)

        result = self.compare("--detect-renames", "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        original = hashlib.sha256(b"same").hexdigest()
        self.assertEqual(json.loads(result.stdout), {
            "added": [], "removed": [],
            "changed": [{
                "name": "right/item.txt", "before": original, "after": hashlib.sha256(b"changed").hexdigest(),
            }],
            "renamed": [{"from": "left/item.txt", "to": "moved.txt", "sha256": original}],
        })

    def test_rename_candidates_must_be_unique_among_added_and_removed_names(self):
        # Cover one-to-many, many-to-one and many-to-many alongside valid pairs.
        before = [
            ("old", "1", []), ("left", "2", ["right"]), ("x", "3", ["y"]),
            ("same-name", "4", []), ("旧名", "A", []), ("first", "b", []),
        ]
        after = [
            ("new-2", "1", []), ("new-1", "1", []), ("single", "2", []),
            ("p", "3", []), ("q", "3", []), ("same-name", "5", []),
            ("copy", "4", []), ("aaa", "a", []), ("新名", "B", []),
        ]
        for path, rows in ((self.before, before), (self.after, after)):
            path.write_text("".join(
                json.dumps({"name": name, "sha256": digit * 64, "duplicates": copies}) + "\n"
                for name, digit, copies in rows
            ), encoding="utf-8")

        output = self.root / "changes.json"
        result = self.compare("--detect-renames", "--output", output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(output.read_bytes()), {
            "added": ["copy", "new-1", "new-2", "p", "q", "single"],
            "removed": ["left", "old", "right", "x", "y"],
            "changed": [{"name": "same-name", "before": "4" * 64, "after": "5" * 64}],
            "renamed": [
                {"from": "first", "to": "新名", "sha256": "b" * 64},
                {"from": "旧名", "to": "aaa", "sha256": "a" * 64},
            ],
        })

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
        detected = self.compare("--check", "--detect-renames")
        self.assertEqual(detected.returncode, 0, detected.stderr)
        self.assertEqual(json.loads(detected.stdout), {"added": [], "removed": [], "changed": [], "renamed": []})
        for source in (self.before, self.after):
            self.assertEqual(self.compare("--output", source).returncode, 2)
            self.assertEqual(source.read_bytes(), b"")
