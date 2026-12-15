"""Check the copy-only ED recovery tool against synthetic CCS directory entries."""
from pathlib import Path
import tempfile
import unittest

import recover_banked_ed as rescue


class WorkFile(unittest.TestCase):
    name = '31:CASE.$$$'

    def setUp(self):
        self.fmt = rescue.fdf_format.select_fdf(rescue.CATALOG, rescue.CCS)
        self.image = bytearray(b'\xe5'*self.fmt.image_bytes)
        self.entry = self.offset(3)+64
        self.image[self.entry:self.entry+32] = b'\x1fCASE    $$$'+bytes(4)+bytes([9, 4])+bytes(14)
        for n in range(16):
            self.put(9, n, b'A'*128)
        self.put(4, 0, b'B'*128)
        self.put(4, 1, b'Last line\r\n'.ljust(128, b'\x1a'))

    def offset(self, record):
        track, within = divmod(self.fmt.reserved_records+record, self.fmt.spt)
        return track*self.fmt.raw_track_bytes+self.fmt.raw_record_map()[within]*128

    def put(self, block, record, data):
        pos = self.offset(block*16+record)
        self.image[pos:pos+128] = data

    def test_fragmented_copy(self):
        original = bytes(self.image)
        output, count = rescue.candidate(original, self.name)
        self.assertEqual(count, 18)
        self.image[self.entry+15] = 18
        self.assertEqual(output, bytes(self.image))
        with self.assertRaises(ValueError):
            rescue.candidate(output, self.name)

    def test_exclusive_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp)/'source', Path(tmp)/'other'
            source.write_bytes(self.image)
            dest.write_bytes(b'keep')
            for path in (source, dest):
                with self.assertRaises(FileExistsError):
                    rescue.recover(source, self.name, path)
            self.assertEqual(source.read_bytes(), self.image)
            self.assertEqual(dest.read_bytes(), b'keep')

    def test_directory_refusals(self):
        for start, data in [(12, b'\x01'), (15, b'\x01'), (16, b'\x00'), (16, b'\x04'),
                            (17, b'\xff'), (16, bytes(range(1, 10))), (9, b'\xa4'),
                            (32, self.image[self.entry:self.entry+32]),
                            (32, b'\x00OTHER   DAT'+bytes(4)+b'\x09'+bytes(15))]:
            with self.subTest(start=start, data=data):
                image = self.image.copy()
                image[self.entry+start:self.entry+start+len(data)] = data
                with self.assertRaises(ValueError):
                    rescue.candidate(image, self.name)
        with self.assertRaises(ValueError):
            rescue.candidate(self.image[:-1], self.name)

    def test_ambiguous_text(self):
        for block, record, data in [(9, 2, b'\x00'*128), (9, 3, b'X'+b'\x1a'*127),
                                    (4, 1, b'A'*128), (4, 1, b'\x1a'*128),
                                    (4, 1, b'A\x1aB'+b'\x1a'*125), (4, 2, b'X'*128)]:
            with self.subTest(block=block, record=record, data=data[:3]):
                old = self.image.copy()
                self.put(block, record, data)
                with self.assertRaises(ValueError):
                    rescue.candidate(self.image, self.name)
                self.image = old

    def test_invalid_or_absent_target(self):
        for name in ('0:CASE.$$$', '32:CASE.$$$', '31:CASE.TXT', '31:*.$$$', 'CASE.$$$'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                rescue.candidate(self.image, name)


if __name__ == '__main__':
    unittest.main()
