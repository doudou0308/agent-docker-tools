from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts.package_core import ARCHIVE_ROOT, ROOT, package


class ReviewPage(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.kinds = []
        self.tags = []
        self.dependencies = []
        self.text = []
        self.feed(content)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attributes = dict(attrs)
        if tag == "script" and "src" in attributes:
            self.dependencies.append(attributes["src"])
        if tag == "link" and attributes.get("rel") == "stylesheet":
            self.dependencies.append(attributes.get("href"))
        if "data-kind" in attributes:
            self.kinds.append(attributes["data-kind"])

    def handle_data(self, data):
        if self.lasttag not in ("style", "script"):
            self.text.append(data)


class ManifestReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.before = self.root / "before & notes.jsonl"
        self.after = self.root / "after.jsonl"
        self.output = self.root / "review.html"

    def compare(self, *options, root=ROOT):
        return subprocess.run([
            sys.executable, root / "scripts/compare_manifests.py", self.before, self.after,
            "--format", "html", *options,
        ], cwd=self.root, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "ascii"})

    def test_grouped_manifests_show_only_differences_and_preserve_literal_names(self):
        special = '文稿/<file-part title="A&B">.txt'
        for path, rows in (
            (self.before, [("anchor.log", "1", ["old.txt"]), ("edit.txt", "2", []), ("gone.txt", "3", [])]),
            (self.after, [("anchor.log", "1", ["new.txt"]), ("edit.txt", "4", []), (special, "5", [])]),
        ):
            path.write_text("".join(
                json.dumps({"name": name, "sha256": digit * 64, "duplicates": copies}) + "\n"
                for name, digit, copies in rows
            ), encoding="utf-8")

        result = self.compare("--check", "--detect-renames", "--output", self.output)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, b"")
        content = self.output.read_text(encoding="utf-8")
        page = ReviewPage(content)
        self.assertCountEqual(page.kinds, ["added", "removed", "changed", "renamed"])
        self.assertEqual(page.dependencies, [])
        self.assertNotIn("file-part", page.tags)
        self.assertNotIn("anchor.log", content)
        self.assertNotIn(self.root.name, content)
        visible = "".join(page.text)
        for name in (self.before.name, self.after.name, special, "gone.txt", "edit.txt", "old.txt", "new.txt"):
            self.assertIn(name, visible)
        for digit in "12345":
            self.assertIn(digit * 64, visible)

        default = self.compare()
        self.assertEqual(default.returncode, 0, default.stderr)
        page = ReviewPage(default.stdout.decode("utf-8"))
        self.assertCountEqual(page.kinds, ["added", "added", "removed", "removed", "changed"])
        self.assertIn(special, "".join(page.text))

    def test_control_characters_in_names_stay_visible_in_redirected_html(self):
        self.before.touch()
        name = "notes\n\udc80.txt"
        self.after.write_text(json.dumps({"name": name, "sha256": "0" * 64}), encoding="utf-8")
        result = self.compare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(repr(name), "".join(ReviewPage(result.stdout.decode("utf-8")).text))

    def test_report_cannot_replace_an_input(self):
        self.before.touch()
        self.after.write_bytes(b'{"name":"notes","sha256":"' + b"a" * 64 + b'"}\n')
        original = self.after.read_bytes()
        result = self.compare("--output", self.after)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.after.read_bytes(), original)

    def test_packaged_report_for_identical_manifests(self):
        archive = self.root / "core.zip"
        package(archive)
        with ZipFile(archive) as source:
            source.extractall(self.root)
        for path in (self.before, self.after):
            path.write_text(json.dumps({"name": "unchanged.txt", "sha256": "a" * 64}), encoding="utf-8")
        result = self.compare("--check", root=self.root / ARCHIVE_ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        content = result.stdout.decode("utf-8")
        page = ReviewPage(content)
        self.assertIn("html", page.tags)
        self.assertEqual(page.kinds, [])
        self.assertNotIn("unchanged.txt", content)

    def test_incomplete_manifest_preserves_existing_report(self):
        self.before.touch()
        self.after.write_bytes(b'{"name":"missing","error":"unreadable"}\n')
        self.output.write_bytes(b"previous")
        result = self.compare("--output", self.output, "--check")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"after.jsonl:1:", result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(self.output.read_bytes(), b"previous")
