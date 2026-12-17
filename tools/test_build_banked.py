"""Negative tests for the Stage 5B raw disk linker. No simulator required."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

import build_banked as build


class DriveBindings(unittest.TestCase):
    def test_installed_formats(self):
        self.assertEqual(build.media_formats('ccs'), dict.fromkeys(build.LETTERS, 'MMF017'))
        media = build.media_formats('2=MMI008,14=MMF055')
        self.assertEqual([media[c] for c in 'BCOP'], ['MMF017', 'MMI008', 'MMF055', 'MMF017'])
        for bad in ('', '0=MMI008', '1=MMF055', '15=MMI008', '16=MMF017', '2=unknown',
                    '2=MMF017,2=MMI008', '3=MMF055,', '02=MMF055'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build.media_formats(bad)

    def test_saved_record(self):
        tag = bytes(range(16))
        slots = [15, 1] + [255]*13 + [0]
        record = build.saved_record(tag, slots)
        self.assertEqual(record[:126], tag + bytes(slots) + bytes(94))
        self.assertEqual(record[126:], struct.pack('<H', build.crc(record[:126])))
        for bad in (slots[1:], [255]*16, slots[:-1]+[15], slots[:-1]+[16], slots[:-1]+[-1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build.saved_record(tag, bad)
        with self.assertRaises(ValueError):
            build.saved_record(tag[:-1], slots)

    def test_fixed_ccs_maps(self):
        self.assertEqual(build.ccs_routes('PFDB'), {'B': 1, 'D': 3, 'F': 5, 'P': 15})
        full = build.ccs_routes('ABCDEFGHIJKLMNOP')
        self.assertEqual(len(full), 16)
        self.assertEqual(full['A'], full['P'])
        self.assertEqual(set(full.values()), set(range(1, 16)))
        for letters in ('', 'AP', 'BB', 'BQQ', 'BQ', 'Bp', 'B:', 'B0', 123):
            with self.subTest(letters=letters), self.assertRaisesRegex(ValueError, 'drive map'):
                build.ccs_routes(letters)

    def test_fixed_ccs_conflicts(self):
        for opts in (dict(native='MMI008'), dict(separate_mapper=False),
                     dict(data_format='MMF055'), dict(recovery=False)):
            options = dict(recovery=True, separate_mapper=True, drive_map='ABP')
            options.update(opts)
            with self.subTest(options=options), self.assertRaises(ValueError):
                build.Builder(None, None, None, **options)

    def test_native_options(self):
        for opts in (dict(native='b-only'), dict(native='unknown', separate_mapper=True),
                     dict(native='MMI008', separate_mapper=True, data_format='MMF055')):
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, 'native trial'):
                build.Builder(None, None, None, recovery=True, **opts)

    def test_drive_source(self):
        block = '; @native@\nnew\n; @reference@\nold\n; @end-drives@\n'
        self.assertEqual(build.drive_source(block*2, True), 'new\nnew\n')
        self.assertEqual(build.drive_source(block*2, False), 'old\nold\n')
        with self.assertRaisesRegex(ValueError, 'incomplete drive'):
            build.drive_source(block.split('old')[0], True)

    def test_fdf_profile(self):
        installer = build.install_banked
        tag = bytes(16)
        self.assertEqual(installer.record(tag, 2, 1)[5], 1)
        self.assertEqual(installer.record(tag, 2, 1, installer.FDF_FORMAT)[5], 2)
        with self.assertRaisesRegex(ValueError, 'unsupported mapper'):
            installer.record(tag, 2, 1, 'unknown')
        with self.assertRaisesRegex(ValueError, 'requires a separate mapper'):
            build.Builder(None, None, None, recovery=True, data_format=installer.FDF_FORMAT)
        with self.assertRaisesRegex(ValueError, 'unsupported data format'):
            build.Builder(None, None, None, data_format='unknown')

    def test_orders_and_units(self):
        for order in (build.DRIVERS, build.DRIVERS[::-1]):
            for unit in (1, 2, 3):
                self.assertEqual(build.resolve_drives(order, [('B', 'mapper', unit)]), {'B': unit})

    def test_required_drivers(self):
        for order in (('reader',), ('mapper',), ('reader', 'foreign'),
                      ('reader', 'mapper', 'mapper')):
            with self.subTest(order=order), self.assertRaises(ValueError):
                build.resolve_drives(order, build.DEFAULT_BINDINGS)

    def test_unsupported_bindings(self):
        for bindings in ([], [('C', 'mapper', 1)], [('B', 'reader', 1)],
                         [('B', 'unknown', 2)], [('B', 'mapper', 1), ('P', 'mapper', 3)]):
            with self.subTest(bindings=bindings), self.assertRaises(ValueError):
                build.resolve_drives(build.DRIVERS, bindings)
        for unit in (0, -1, 4, 15, True, 1.0):
            with self.subTest(unit=unit), self.assertRaisesRegex(ValueError, 'physical unit'):
                build.resolve_drives(build.DRIVERS, [('B', 'mapper', unit)])

    def test_collisions(self):
        for other, reason in [(('B', 'mapper', 2), 'duplicate drive'),
                              (('C', 'mapper', 1), 'duplicate physical unit')]:
            with self.assertRaisesRegex(ValueError, reason):
                build.resolve_drives(build.DRIVERS, [*build.DEFAULT_BINDINGS, other])

    def test_decode_linked_binding(self):
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', build.FORMAT)
        parts = {'mapper': dict(offset=0, size=64, address=0x800),
                 'common': dict(offset=64, size=576)}
        disk = bytearray(640)
        struct.pack_into('<4s4BHH', disk, 0, b'BDCF', 5, 4, 4, 64, 0x810, build.COMMON)
        disk[28:34] = bytes((5, fmt.cylinders, fmt.sides, 0, 0, 0))
        dph = 64 + 80
        struct.pack_into('<H', disk, dph+10, build.COMMON + 97)
        disk[dph+16:dph+80] = fmt.binding(2)
        self.assertEqual(build.decode_data_unit(disk, parts, fmt, build.COMMON), 2)
        for offset in (0, 4, 9, 11, 29, dph+10, dph+16, dph+17, dph+68):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                broken = disk.copy()
                broken[offset] ^= 1
                build.decode_data_unit(broken, parts, fmt, build.COMMON)


class Placement(unittest.TestCase):
    def test_recovery_boundaries(self):
        dialogue = b'D' * (build.LOG_BASE - build.RECOVERY_BASE)
        log = b'L' * (build.MON_BASE - build.LOG_BASE)
        self.assertGreaterEqual(build.RECOVERY_BASE - build.RECOVERY_STACK, build.CORE_END)
        self.assertEqual(build.recovery_payload(dialogue, log), dialogue + log)
        self.assertEqual(build.recovery_payload(dialogue[:-1], log[:-1]),
                         dialogue[:-1] + b'\0' + log[:-1] + b'\0')
        self.assertEqual(build.RECOVERY_RECORD + (len(dialogue) + len(log)) // 128,
                         build.MON_RECORD)
        self.assertLessEqual(build.MON_RECORD + (build.LOG_DATA - build.MON_BASE) // 128,
                             build.install_banked.MAPPER_RECORD)
        with self.assertRaisesRegex(ValueError, 'dialogue overlaps'):
            build.recovery_payload(dialogue + b'!', log)
        with self.assertRaisesRegex(ValueError, 'log overlaps'):
            build.recovery_payload(dialogue, log + b'!')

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

    def test_invalid_recovery_selection(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'unknown recovery'):
                build.build_set(root, root / 'unused', root / 'images', recovery='unknown')
            self.assertFalse((root / 'images').exists())
            with self.assertRaisesRegex(ValueError, 'requires recovery'):
                build.Builder(root, root, root / 'unused', monitor=True)
            with self.assertRaisesRegex(ValueError, 'requires recovery'):
                build.Builder(root, root, root / 'unused', separate_mapper=True)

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
