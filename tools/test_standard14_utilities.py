"""Regression tests for the Standard Utilities media checks."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import qualify_standard14_utilities as utilities


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.payload = b'disk bytes'
        self.digest = sha256(self.payload).hexdigest()
        self.ledger = f'{self.digest}  disk.dsk\n'.encode()
        (self.folder/'disk.dsk').write_bytes(self.payload)

    def pack(self, *, data=None, ledger=None, extra=False):
        name = 'Utilities-SHA256SUMS.txt'
        body = ledger if ledger is not None else self.ledger
        (self.folder/name).write_bytes(body)
        with ZipFile(self.folder/'BetterCPM-Utilities-package.zip', 'w') as archive:
            archive.writestr(name, body)
            archive.writestr('disk.dsk', data if data is not None else self.payload)
            if extra:
                archive.writestr('other.dsk', self.payload)

    def test_exact_archive_and_loose_copy(self):
        self.pack()
        digest, members = utilities.archive_check(self.folder)
        self.assertEqual(members, {'disk.dsk': self.digest})
        self.assertEqual(digest, utilities.sha(self.folder/'BetterCPM-Utilities-package.zip'))

    def test_corrupt_archive_with_valid_loose_disk(self):
        self.pack(data=b'changed')
        with self.assertRaisesRegex(ValueError, 'disk.dsk ZIP'):
            utilities.archive_check(self.folder)

    def test_corrupt_loose_disk_with_valid_archive(self):
        self.pack()
        (self.folder/'disk.dsk').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'disk.dsk loose'):
            utilities.archive_check(self.folder)

    def test_reject_unlisted_payload(self):
        self.pack(extra=True)
        with self.assertRaisesRegex(ValueError, 'archive members'):
            utilities.archive_check(self.folder)

    def test_duplicate_or_nonlocal_member(self):
        for body in (self.ledger*2, self.ledger.replace(b'disk.dsk', b'../disk.dsk')):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, 'invalid or duplicate'):
                self.pack(ledger=body)
                utilities.archive_check(self.folder)

    def test_mismatched_checksum_list(self):
        self.pack()
        (self.folder/'Utilities-SHA256SUMS.txt').write_bytes(b'')
        with self.assertRaisesRegex(ValueError, 'external checksum'):
            utilities.archive_check(self.folder)

    def test_same_archive_cannot_be_both_builds(self):
        self.pack()
        for label in ('one', 'two'):
            (self.folder/label).mkdir()
            (self.folder/label/'common').symlink_to(self.folder, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'independent builds'):
            utilities.verify_set(self.folder, None, None, None, None)


class InputTests(unittest.TestCase):
    def test_require_one_success_and_no_guest_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            for i, log in enumerate((b'', b'INPUT OK INPUT OK', b'INPUT OK INPUT FAILED',
                                     b'Xsub Load Error INPUT OK')):
                with self.subTest(log=log), patch.object(utilities, 'cpmsim', return_value=log):
                    with self.assertRaises(ValueError):
                        utilities.run_guest(Path(temp)/str(i), 'cpmsim', [], None, None, None)


if __name__ == '__main__':
    unittest.main()
