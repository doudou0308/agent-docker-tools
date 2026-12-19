import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.sample_bundle import pack


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/sample_bundle.py"


class SampleBundleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.samples = self.root / "samples"
        self.samples.mkdir()
        self.bundle = self.root / "bundle.zip"
        self.restored = self.root / "restored"

    def cli(self, *args, check=True):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, check=check)

    def test_offline_round_trip(self):
        data = bytes(range(256)) * 8193
        (self.samples / "子 目录").mkdir()
        (self.samples / "子 目录" / "input.bin").write_bytes(data)
        (self.samples / "empty").mkdir()
        (self.samples / "zero").touch()
        digest = self.cli("pack", self.samples, self.bundle).stdout.decode().strip()
        self.assertEqual(digest, hashlib.sha256(self.bundle.read_bytes()).hexdigest())
        self.cli("verify", self.bundle, "--sha256", digest.upper())
        self.cli("restore", self.bundle, self.restored, "--sha256", digest)
        self.assertEqual((self.restored / "子 目录" / "input.bin").read_bytes(), data)
        self.assertEqual((self.restored / "zero").read_bytes(), b"")
        self.assertTrue((self.restored / "empty").is_dir())
        self.assertNotEqual(self.cli("restore", self.bundle, self.restored, "--sha256", digest,
                                     check=False).returncode, 0)

    def test_pack_after_editing_an_existing_file(self):
        sample = self.samples / "edited.txt"
        sample.write_bytes(b"draft")
        # Give creation and the last change distinct timestamps on Windows.
        time.sleep(0.05)
        sample.write_bytes(b"final")
        result = self.cli("pack", self.samples, self.bundle, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(self.bundle) as archive:
            self.assertEqual(archive.read("edited.txt"), b"final")

    def test_edit_during_copy_does_not_publish_bundle(self):
        sample = self.samples / "edited.txt"
        sample.write_bytes(b"draft")
        copy = shutil.copyfileobj

        def edit_during_copy(source, target, size):
            copy(source, target, size)
            sample.write_bytes(b"longer revision")

        with patch("scripts.sample_bundle.shutil.copyfileobj", side_effect=edit_during_copy):
            with self.assertRaisesRegex(ValueError, "sample changed"):
                pack(self.samples, self.bundle)
        self.assertFalse(self.bundle.exists())

    def test_digest_failure_does_not_publish_files(self):
        digest = self.cli("pack", self.samples, self.bundle).stdout.decode().strip()
        with self.bundle.open("ab") as stream:
            stream.write(b"modified")
        for command in (["verify", self.bundle], ["restore", self.bundle, self.restored]):
            result = self.cli(*command, "--sha256", digest, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"SHA-256 mismatch", result.stderr)
        self.assertFalse(self.restored.exists())

    def test_pack_preserves_existing_output_and_rejects_nested_output(self):
        self.bundle.write_bytes(b"previous")
        for path in (self.bundle, self.samples / "out.zip"):
            self.assertNotEqual(self.cli("pack", self.samples, path, check=False).returncode, 0)
        self.assertEqual(self.bundle.read_bytes(), b"previous")
        self.assertEqual(list(self.samples.iterdir()), [])

    def test_crc_failure_discards_staged_files(self):
        with ZipFile(self.bundle, "w") as archive:
            archive.writestr("first", b"good")
            archive.writestr("second", b"unique-test-payload")
        damaged = self.bundle.read_bytes().replace(b"unique-test-payload", b"broken-test-payload")
        self.bundle.write_bytes(damaged)
        digest = hashlib.sha256(damaged).hexdigest()
        result = self.cli("restore", self.bundle, self.restored, "--sha256", digest, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"CRC", result.stderr)
        self.assertFalse(self.restored.exists())

    def test_link_to_external_file_is_rejected(self):
        private = self.root / "outside"
        private.write_bytes(b"outside")
        try:
            (self.samples / "link").symlink_to(private)
        except OSError as error:
            self.skipTest(str(error))
        result = self.cli("pack", self.samples, self.bundle, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.bundle.exists())

    def test_invalid_members_leave_destination_absent(self):
        for name in ("../escaped", "/absolute", "C:drive", "dir\\bad", "NUL.txt", "first"):
            with self.subTest(name=name):
                with ZipFile(self.bundle, "w") as archive:
                    archive.writestr("FIRST", b"first")
                    archive.writestr(name, b"bad")
                digest = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
                result = self.cli("restore", self.bundle, self.restored, "--sha256", digest, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.restored.exists())
                self.assertFalse((self.root / "escaped").exists())
