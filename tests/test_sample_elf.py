import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

from scripts.sample_info import ELF_ARCHITECTURES, elf_architecture, elf_header, format_markdown


class ElfArchitectureTests(unittest.TestCase):
    def test_markdown_renders_details_when_present(self):
        result = format_markdown({
            "name": "fixture", "size_bytes": 52, "sha256": "digest", "mime_type": "application/x-executable",
            "elf": {"class_bits": 32, "byte_order": "big", "machine": 20}, "architecture": "powerpc",
        })
        self.assertIn("| ELF class (bits) | 32 |", result)
        self.assertIn("| ELF byte order | big |", result)
        self.assertIn("| ELF machine | 20 |", result)

    def test_cli_opt_in_reports_an_unknown_machine_without_mime_detection(self):
        ident = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9)
        header = struct.pack("<HHIQQQIHHHHHH", 2, 65535, 1, 0, 0, 0, 0, 64, 0, 0, 0, 0, 0)
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / "scripts/sample_info.py")]
        with tempfile.TemporaryDirectory() as directory:
            sample = Path(directory) / "fixture.elf"
            sample.write_bytes(ident + header)
            default = json.loads(subprocess.check_output([*command, str(sample)]))
            self.assertNotIn("elf", default)
            for args in ([str(sample)], ["--batch", directory]):
                detail = json.loads(subprocess.check_output([*command, "--elf-details", *args]))
                self.assertEqual(detail["elf"], {"class_bits": 64, "byte_order": "little", "machine": 65535})
                self.assertNotIn("architecture", detail)
                self.assertNotIn("mime_type", detail)

    def test_little_endian_64_bit_and_big_endian_32_bit(self):
        fixtures = (
            (2, 1, "<HHIQQQIHHHHHH", 62, 64, "x86_64"),
            (1, 2, ">HHIIIIIHHHHHH", 20, 52, "powerpc"),
        )
        for elf_class, data, layout, machine, size, architecture in fixtures:
            ident = b"\x7fELF" + bytes([elf_class, data, 1]) + bytes(9)
            header = struct.pack(layout, 2, machine, 1, 0, 0, 0, 0, size, 0, 0, 0, 0, 0)
            with self.subTest(architecture=architecture):
                self.assertEqual(elf_architecture(ident + header), architecture)
                self.assertEqual(elf_header(ident + header), {
                    "class_bits": 64 if elf_class == 2 else 32,
                    "byte_order": "little" if data == 1 else "big",
                    "machine": machine,
                })
                self.assertIsNone(elf_architecture(ident + header[:-1]))
                self.assertIsNone(elf_architecture(ident + bytes(len(header))))

    def test_all_supported_machines(self):
        machines = {3: "x86", 8: "mips", 20: "powerpc", 21: "powerpc64",
                    22: "s390", 40: "arm", 62: "x86_64", 183: "aarch64",
                    243: "riscv", 258: "loongarch"}
        self.assertEqual(set(machines), set(ELF_ARCHITECTURES))
        for machine, architecture in [*machines.items(), (0xffff, None)]:
            with self.subTest(machine=machine):
                ident = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9)
                header = struct.pack("<HHIQQQIHHHHHH", 2, machine, 1, 0, 0, 0, 0, 64, 0, 0, 0, 0, 0)
                self.assertEqual(elf_architecture(ident + header), architecture)

    def test_invalid_identification(self):
        for data in (b"", b"plain text", b"\x7fELF", b"\x7fELF\x02\x00\x01" + bytes(57)):
            with self.subTest(data=data):
                self.assertIsNone(elf_architecture(data))
