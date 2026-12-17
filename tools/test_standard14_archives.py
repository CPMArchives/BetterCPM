"""Guard against accepting the wrong archive set, altered members or system tracks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from build_z80pack_image import DEFAULT_FORMAT
from build_source_disk import archive_text
from fdf_format import select_fdf
from package_release_candidates import encoded, sha, write_package
from test_release_13_install import check_cpmsim_binding
from verify_standard14_archives import ROOT, EXPECTED, INDEX, STATUS, members, validate_index


class CandidateChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_document_punctuation_survives_but_assembly_stays_ascii(self):
        for suffix in ('.md', '.txt', '.mac'):
            file = self.folder/('README'+suffix)
            file.write_bytes('80 × 2 — Model 4\n0–9\r\n'.encode())
            if suffix == '.mac':
                with self.assertRaises(UnicodeDecodeError):
                    archive_text(file)
            else:
                self.assertEqual(archive_text(file), '80 × 2 — Model 4\r\n0–9\r\n\x1a'.encode())

    def make_index(self):
        assets = []
        for stem in EXPECTED:
            name = stem+'.zip'
            (self.folder/name).write_bytes(b'fixture')
            assets.append(dict(filename=name, size_bytes=7, sha256=sha(b'fixture')))
        index = encoded(dict(version='1.4', status=STATUS, accepted_commit=None, tag=None, assets=assets))
        (self.folder/INDEX).write_bytes(index)
        sums = ''.join(a['sha256']+'  '+a['filename']+'\n' for a in assets)
        (self.folder/'SHA256SUMS.txt').write_text(sums+sha(index)+'  '+INDEX+'\n')
        return assets

    def test_exact_set_and_outer_checksums(self):
        assets = self.make_index()
        self.assertEqual(validate_index(self.folder)['assets'], assets)
        stray = self.folder/'old.zip'
        stray.touch()
        with self.assertRaisesRegex(ValueError, 'directory'):
            validate_index(self.folder)
        stray.unlink()
        (self.folder/assets[0]['filename']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            validate_index(self.folder)

    def test_wrong_root_or_changed_members(self):
        path = self.folder/'fixture.zip'
        write_package(path, 'fixture', {'a':b'1'}, {'files':{'a':sha(b'1')}})
        self.assertEqual(members(path)[1], {'a':b'1'})
        with ZipFile(path, 'a') as z:
            z.writestr('fixture/b', b'2')
        with self.assertRaisesRegex(ValueError, 'inner checksums'):
            members(path)
        with ZipFile(path, 'a') as z:
            z.writestr('wrong-root/a', b'3')
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            members(path)

    def test_inner_manifest_is_checked_independently(self):
        path = self.folder/'fixture.zip'
        write_package(path, 'fixture', {'a':b'1'}, {'files':{'a':sha(b'2')}})
        with self.assertRaisesRegex(ValueError, 'member manifest'):
            members(path)


class Installation(unittest.TestCase):
    def test_geometry_moves_with_dph_but_other_changes_fail(self):
        fmt = select_fdf(ROOT/'metadata/DISK.FDF', DEFAULT_FORMAT)
        for start in (4946,4951):
            original = bytes(start)+fmt.binding(0)+bytes(256)
            installed = bytearray(original)
            for at, value in ((1,72), (14,3), (19,0xa0)):
                installed[start+at] = value
            changes = check_cpmsim_binding(original, installed, fmt)
            self.assertEqual([r[0] for r in changes], [start+1,start+14,start+19])
            for at in (0, start+1, start+14, start+19, len(original)-1):
                damaged = installed.copy()
                damaged[at] ^= 1
                with self.assertRaises(ValueError):
                    check_cpmsim_binding(original, damaged, fmt)
            for bad in (bytes(len(original)), original+fmt.binding(0)):
                with self.assertRaises(ValueError):
                    check_cpmsim_binding(bad, bad, fmt)


if __name__ == '__main__':
    unittest.main()
