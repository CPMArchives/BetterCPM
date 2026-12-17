"""Verify the actual Standard documentation archive and its embedded checksums."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import build_standard14_documentation as docs
from release_documentation import check_links


class Candidate(unittest.TestCase):
    def test_rebuild_and_readback(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            result = docs.build(base/'first')
            again = docs.build(base/'second', result['source_commit'])
            self.assertEqual(result, again)
            archive = base/'first'/result['filename']
            self.assertEqual(archive.read_bytes(), (base/'second'/archive.name).read_bytes())
            with self.assertRaisesRegex(ValueError, 'already exists'):
                docs.build(base/'first')
            with ZipFile(archive) as z:
                files = {n.removeprefix(docs.NAME+'/'): z.read(n) for n in z.namelist()}
                self.assertEqual(len(files), len(z.namelist()))
            sums = files.pop('SHA256SUMS.txt').decode().splitlines()
            self.assertEqual(sums, [docs.sha(b)+'  '+n for n,b in sorted(files.items())])
            record = json.loads(files.pop('RELEASE.json'))
            self.assertEqual(record['status'], 'CANDIDATE; NOT ACCEPTED')
            self.assertIsNone(record['accepted_commit'])
            self.assertIsNone(record['tag'])
            self.assertEqual(record['files'], {n:docs.sha(b) for n,b in files.items()})
            self.assertEqual(record['source_commit'], result['source_commit'])
            self.assertEqual(check_links(files), result['local_links_checked'])
            self.assertEqual(len(result['manuals']), 4)
            self.assertEqual(set(files).intersection(docs.MANUALS), set(docs.MANUALS))
            selection = json.loads(files['Provenance/selection.json'])
            prefix = b'https://github.com/CPMArchives/BetterCPM/blob/'
            self.assertIn(prefix+selection['reference_commit'].encode(), files[docs.NOTES.replace(
                'RELEASE-NOTES-1.4.md', '1.4-PLATFORM-QUALIFICATION.md')])
            self.assertIn(docs.NOTES, files)
            self.assertIn(docs.PLATFORMS, files)
            platforms = json.loads(files[docs.PLATFORMS])
            self.assertEqual(platforms['pending'], [])
            self.assertEqual(result['desktop_pending_at_recording'], platforms['pending'])
            folder = docs.PLATFORMS.rsplit('/', 1)[0]
            for target in ('trs80gp', 'trs80m2'):
                row = platforms['platforms'][target]
                for job in ('smoke', 'install'):
                    receipt = files[f'{folder}/{target}/desktop-{job}/result.json']
                    self.assertEqual(docs.sha(receipt), row['desktop_receipts'][job])
                    self.assertEqual(json.loads(receipt)['system_sha256'], row['system_sha256'])
            self.assertFalse(any(n.lower().endswith(('.com','.dmk','.imd','.dsk','.img')) for n in files))

    def test_reject_earlier_edition(self):
        with TemporaryDirectory() as folder, patch.object(docs, 'documentation_sources') as source:
            source.return_value = {'metadata/release-package.json': b'{"version":"1.3"}'}
            with self.assertRaisesRegex(ValueError, 'candidate metadata'):
                docs.build(Path(folder))
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
