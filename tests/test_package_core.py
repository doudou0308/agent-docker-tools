import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.package_core import ROOT, package


class CorePackageTests(unittest.TestCase):
    def test_cli_preserves_unicode_archive_names_in_redirected_output(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "核心.zip"
            command = [sys.executable, ROOT / "scripts/package_core.py", archive]
            env = {**os.environ, "PYTHONIOENCODING": "ascii"}
            built = subprocess.run(command, env=env, capture_output=True, check=True)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(built.stdout, f"{digest}  {archive.name}\n".encode("utf-8"))
            verified = subprocess.run([*command, "--verify", digest], env=env,
                                      capture_output=True, check=True)
            self.assertEqual(verified.stdout, f"{archive.name}: OK\n".encode("utf-8"))

    def test_verify_cli_accepts_exact_bytes_and_rejects_alterations(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "core.zip"
            digest = package(archive)
            command = [sys.executable, str(ROOT / "scripts/package_core.py"), str(archive), "--verify"]
            good = subprocess.run([*command, digest.upper()], capture_output=True, check=True)
            self.assertIn(b"core.zip: OK", good.stdout)
            with archive.open("ab") as stream:
                stream.write(b"changed")
            bad = subprocess.run([*command, digest], capture_output=True)
            self.assertEqual(bad.returncode, 1)
            self.assertIn(b"SHA-256 mismatch", bad.stderr)
            invalid = subprocess.run([*command, "not-a-digest"], capture_output=True)
            self.assertEqual(invalid.returncode, 2)

    def test_export_scope_and_dependency_notices(self):
        expected = {
            ".dockerignore",
            "Dockerfile",
            "docker/Dockerfile.offline",
            "LICENSE",
            "SHA256SUMS",
            "docs/operations.md",
            "agent-work/README.md",
            "agent-work/adt-toolbox-kali.mcp.json",
            "agent-work/dsh-registration.yml",
            "docker/compose/hardened.yml",
            "docker-compose.yml",
            "scripts/compare_manifests.py",
            "scripts/manifest_review.html",
            "scripts/analysis_smoke.py",
            "README.md",
            "agent-work/.mcp.json",
            "docker/compose/offline.yml",
            "compose.yml",
            "ctf-solutions/.gitkeep",
            "docker/compose/debug.yml",
            "docker/adt_tools.py",
            "docker/entrypoint.sh",
            "docker/healthcheck.py",
            "docker/mcp_relay.py",
            "docker/licenses/ghidra-mcp.LICENSE",
            "docker/licenses/ghidra-mcp.NOTICE",
            "docker/stop-children.sh",
            "samples/.gitkeep",
            "scripts/rexec.py",
            "scripts/history_report.py",
            "scripts/manifest_history.py",
            "scripts/manifest_history.html",
            "scripts/report_mcp.py",
            "scripts/static_gateway.py",
            "scripts/sample_bundle.py",
            "scripts/sample_info.py",
        }
        known_notice_hashes = {
            "docker/licenses/ghidra-mcp.LICENSE": "dc7fb54997c081b5bc3a9de54d90fe7290b8db7a0bb0df3c18c75832aed5a3f1",
            "docker/licenses/ghidra-mcp.NOTICE": "17c5d159536b0ec6aeb9764237b5f6bec10c2eef5150edc53c537f8c027fe014",
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "core.zip"
            package(output)
            with ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                self.assertCountEqual(archive.namelist(), [f"agent-docker-tools-core/{path}" for path in expected])
                for entry in archive.infolist():
                    expected_mode = 0o755 if archive.read(entry).startswith(b"#!") else 0o644
                    self.assertEqual(entry.external_attr >> 16, 0o100000 | expected_mode, entry.filename)
                root = "agent-docker-tools-core/"
                manifest = archive.read(root + "SHA256SUMS").decode("ascii").splitlines()
                self.assertEqual(manifest, [
                    f"{hashlib.sha256(archive.read(root + path)).hexdigest()}  {path}"
                    for path in sorted(expected - {"SHA256SUMS"})
                ])
                self.assertEqual(archive.read(root + "compose.yml"), archive.read(root + "docker-compose.yml"))
                for path, digest in known_notice_hashes.items():
                    with self.subTest(path=path):
                        data = archive.read(f"agent-docker-tools-core/{path}")
                        self.assertEqual(hashlib.sha256(data).hexdigest(), digest)

    def test_repeated_builds_have_identical_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.zip"
            second = Path(directory) / "second.zip"
            self.assertEqual(package(first), package(second))
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_archive_can_replace_an_output_with_a_long_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / ("z" * 248 + ".zip")
            output.write_bytes(b"previous archive")
            checksum = package(output)
            self.assertEqual(checksum, hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertEqual(list(root.iterdir()), [output])
