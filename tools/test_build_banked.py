"""Negative tests for the Stage 5B raw disk linker. No simulator required."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import build_banked as build


class Placement(unittest.TestCase):
    def setUp(self):
        # Test the placement rules without requiring the checked carrier workspace.
        self.builder = build.Builder.__new__(build.Builder)
        self.builder.disk = bytearray(77 * 26 * 128)
        self.builder.map = {}

    def test_zero_data_still_owns_space(self):
        self.builder.place('first', 0x100, 0x120, bytes(32))
        with self.assertRaisesRegex(ValueError, 'overlaps first'):
            self.builder.place('overlap', 0x11f, 0x130, b'x')
        self.builder.place('next', 0x120, 0x130, b'y')
        self.assertEqual(self.builder.disk[0x120-128], ord('y'))

    def test_adapter_limit(self):
        with self.assertRaisesRegex(ValueError, 'exceeds slot'):
            self.builder.place('files', 0x4600, 0x4900, bytes(769))
        self.builder.place('files', 0x4600, 0x4900, bytes(759))
        self.assertEqual(self.builder.map['files']['capacity'], 768)

    def test_disk_boundaries(self):
        with self.assertRaisesRegex(ValueError, 'outside core'):
            self.builder.place('boot', 0xff, 0x110, b'x')
        with self.assertRaisesRegex(ValueError, 'outside core'):
            self.builder.place('end', build.CORE_END, build.CORE_END+1, b'x')
        with self.assertRaisesRegex(ValueError, 'exceeds slot'):
            self.builder.store('bcst', build.STARTUP * 128, bytes(257), 257)

    def test_unresolved_symbol(self):
        with self.assertRaises(KeyError):
            build.select({'GATE': 0xf900}, 'GATE WINDOW')

    def test_unknown_profile(self):
        for abi, split in ((3, 0x8000), (1, 0x4000)):
            with self.assertRaisesRegex(ValueError, 'unsupported'):
                self.builder.build(abi, split, '')

    def test_no_partial_publication_or_overwrite(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            dest = root / 'images'
            with self.assertRaises(FileNotFoundError):
                build.build_set(root, root / 'unused', dest)
            self.assertFalse(dest.exists())
            dest.mkdir()
            (dest / 'driveb.dsk').write_bytes(b'user')
            with self.assertRaises(FileExistsError):
                build.build_set(root, root / 'unused', dest)
            self.assertEqual((dest / 'driveb.dsk').read_bytes(), b'user')


if __name__ == '__main__':
    unittest.main()
