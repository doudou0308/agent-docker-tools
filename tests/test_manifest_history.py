from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from scripts.package_core import ARCHIVE_ROOT, ROOT, package


class HistoryPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.dependencies = []
        self.tags = []
        self.cells = []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attributes = dict(attrs)
        if "src" in attributes or (tag == "link" and "href" in attributes):
            self.dependencies.append(tag)
        if tag == "td" and "colspan" not in attributes:
            self.cells.append("")
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag == "td":
            self.in_cell = False

    def handle_data(self, data):
        if self.lasttag not in ("script", "style", "title"):
            self.text.append(data)
        if self.in_cell:
            self.cells[-1] += data


class ManifestHistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def manifest(self, filename, *rows):
        path = self.root / filename
        with path.open("w", encoding="utf-8") as stream:
            for name, digit, *copies in rows:
                row = {"name": name, "sha256": digit * 64}
                if copies:
                    row["duplicates"] = copies
                stream.write(json.dumps(row) + "\n")
        return path

    def history(self, *args, root=ROOT):
        return subprocess.run([sys.executable, root / "scripts/manifest_history.py", *args],
                              cwd=self.root, capture_output=True)

    def test_tracks_paths_in_argument_order_across_grouped_and_plain_manifests(self):
        first = self.manifest("z.jsonl", ("keep", "A", "Back"), ("old", "d"), ("edit", "1"))
        middle = self.manifest("a.jsonl", ("keep", "a"), ("old", "d"), ("edit", "2"), ("临时", "e"))
        last = self.manifest("m.jsonl", ("Back", "a", "keep"), ("edit", "3"), ("new", "d"))
        result = self.history(first, middle, last)
        self.assertEqual(result.returncode, 0, result.stderr)
        a, d = "a" * 64, "d" * 64
        self.assertEqual(json.loads(result.stdout), {
            "snapshots": [{"name": "z.jsonl", "files": 4}, {"name": "a.jsonl", "files": 4},
                          {"name": "m.jsonl", "files": 4}],
            "unchanged": 1,
            "files": [
                {"name": "Back", "kind": "restored", "states": [a, None, a]},
                {"name": "edit", "kind": "changed", "states": ["1" * 64, "2" * 64, "3" * 64]},
                {"name": "new", "kind": "added", "states": [None, None, d]},
                {"name": "old", "kind": "removed", "states": [d, d, None]},
                {"name": "临时", "kind": "transient", "states": [None, "e" * 64, None]},
            ],
        })

    def test_check_finds_reverted_changes_even_with_identical_endpoints(self):
        first = self.manifest("first.jsonl", ("note", "1"))
        middle = self.manifest("middle.jsonl", ("note", "2"))
        last = self.manifest("last.jsonl", ("note", "1"))
        output = self.root / "history.json"
        result = self.history(first, middle, last, "--format", "json", "--check", "--output", output)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(json.loads(output.read_bytes())["files"], [
            {"name": "note", "kind": "restored", "states": ["1" * 64, "2" * 64, "1" * 64]},
        ])
        endpoints = self.history(first, last, "--check")
        self.assertEqual(endpoints.returncode, 0, endpoints.stderr)
        self.assertEqual(json.loads(endpoints.stdout)["files"], [])

    def test_empty_snapshots_can_enclose_a_transient_file(self):
        first, last = self.manifest("first.jsonl"), self.manifest("last.jsonl")
        middle = self.manifest("middle.jsonl", ("brief", "b"))
        result = self.history(first, middle, last, "--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["files"], [
            {"name": "brief", "kind": "transient", "states": [None, "b" * 64, None]},
        ])

    def test_invalid_middle_manifest_preserves_report_and_rejects_input_as_output(self):
        first, last = self.manifest("first.jsonl"), self.manifest("last.jsonl")
        middle = self.manifest("middle.jsonl", ("data", "a", "copy"))
        original = middle.read_bytes()
        self.assertEqual(self.history(first).returncode, 2)
        self.assertEqual(self.history(first, middle, last, "--output", middle).returncode, 2)
        self.assertEqual(middle.read_bytes(), original)
        output = self.root / "report.html"
        output.write_bytes(b"previous")
        repeated = json.dumps({"name": "copy", "sha256": "b" * 64}).encode()
        for bad in (b'{"name":"file","error":"unreadable"}', b'{"name":"x","sha256":"bad"}', repeated):
            with self.subTest(bad=bad):
                middle.write_bytes(original + bad)
                result = self.history(first, middle, last, "--format", "html", "--check", "--output", output)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(b"middle.jsonl:2:", result.stderr)
                self.assertEqual(result.stdout, b"")
                self.assertEqual(output.read_bytes(), b"previous")

    def test_html_reuses_version_letters_and_preserves_template_like_names(self):
        name = "资料/@@COUNT@@-@@ROWS@@.txt"
        paths = [self.manifest(f"{i}.jsonl", (name, digit)) for i, digit in enumerate("aba")]
        result = self.history(*paths, "--format", "html")
        self.assertEqual(result.returncode, 0, result.stderr)
        page = HistoryPage()
        page.feed(result.stdout.decode("utf-8"))
        page.close()
        self.assertEqual([cell.strip() for cell in page.cells], ["A", "B", "A"])
        text = "".join(page.text)
        self.assertIn(name, text)
        for digit in "ab":
            self.assertEqual(text.count(digit * 64), 1)

    def test_standalone_package_renders_a_self_contained_html_history(self):
        archive = self.root / "core.zip"
        package(archive)
        with ZipFile(archive) as source:
            source.extractall(self.root)
        name = '资料/<file-entry title="A&B">.txt'
        first = self.manifest("初稿.jsonl", ("constant.txt", "a"), (name, "b"))
        last = self.manifest("定稿.jsonl", ("constant.txt", "a"), (name, "c"))
        output = self.root / "history.html"
        result = self.history(first, last, "--format", "html", "--output", output, "--check",
                              root=self.root / ARCHIVE_ROOT)
        self.assertEqual(result.returncode, 1, result.stderr)
        content = output.read_text(encoding="utf-8")
        page = HistoryPage()
        page.feed(content)
        page.close()
        self.assertIn("html", page.tags)
        self.assertNotIn("file-entry", page.tags)
        self.assertEqual(page.dependencies, [])
        self.assertNotIn("constant.txt", content)
        self.assertNotIn(self.root.name, content)
        for text in (first.name, last.name, name, "b" * 64, "c" * 64):
            self.assertIn(text, "".join(page.text))
