import struct
import unittest

from scripts.sample_info import elf_architecture


class ElfArchitectureTests(unittest.TestCase):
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
                self.assertIsNone(elf_architecture(ident + header[:-1]))
                self.assertIsNone(elf_architecture(ident + bytes(len(header))))

    def test_invalid_identification(self):
        for data in (b"", b"plain text", b"\x7fELF", b"\x7fELF\x02\x00\x01" + bytes(57)):
            with self.subTest(data=data):
                self.assertIsNone(elf_architecture(data))
