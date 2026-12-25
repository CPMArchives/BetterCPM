import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import decisions as d


class Rules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.path = self.dir / 'example-change.md'
        self.text = (d.BASE/'CANDIDATE.md').read_text().replace('TODO','Example')

    def candidate(self, text):
        self.path.write_text(text)
        return d.parse(self.path,True)

    def test_template(self):
        self.assertEqual(self.candidate(self.text)['meta']['Assessment'],'Unassessed')
        for bad in ['TODO','', 'Example', '#']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.candidate(self.text.replace('## Evidence',bad))

    def test_bad_status(self):
        with self.assertRaises(ValueError):
            self.candidate(self.text.replace('Unassessed','Passed'))

    def test_broken_links(self):
        for ref in ['EDR-9999','EDR-27']:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                d.validate([], [self.candidate(self.text+ref)], {'EDR-0001'})

    def test_duplicate_and_gap(self):
        r = dict(id='EDR-0001',refs=[])
        d.validate([r],[])
        for records in [[r,r],[dict(r,id='EDR-0002')]]:
            with self.assertRaises(ValueError):
                d.validate(records,[])

    def test_candidate_id(self):
        self.path = self.dir / 'edr-0862.md'
        with self.assertRaises(ValueError):
            self.candidate(self.text)

    def test_declarations(self):
        for body in ['EDR review: EDR-0001', 'EDR review: none - spelling only']:
            d.declaration(body,[],{'EDR-0001'})
        d.declaration('',[d.PENDING+'new-choice.md'],set())
        for body in ['', 'EDR review: EDR-9999','EDR review: none']:
            with self.assertRaises(ValueError):
                d.declaration(body,[],set())

    def test_release(self):
        with patch.object(d,'CENTRAL',False), patch.object(d,'BASE',self.dir), patch.object(d,'INDEX',self.dir/'index.json'), \
             patch.object(d.urllib.request,'urlopen') as remote, patch('sys.argv',['decisions','release']):
            remote.return_value.__enter__.return_value.read.return_value = '[{"id":"EDR-0001"}]'
            (self.dir/'pending').mkdir()
            self.path = self.dir/'pending'/'example.md'
            self.candidate(self.text)
            with self.assertRaisesRegex(ValueError,'Outstanding'):
                d.main()

    @unittest.skipUnless(d.CENTRAL,'Generated in BetterCPM only')
    def test_register(self):
        records = d.read_all(d.BASE/'accepted')
        d.validate(records,[])
        html = d.render(records)
        self.assertEqual(html.count('<article id='),len(records))
        self.assertNotIn('@@',html)
        self.assertIn('id="EDR-0861"',html)
        self.assertNotIn('<script>',d.inline('<script>'))
        self.assertIn('href="#EDR-0001"',d.inline('EDR-0001'))


if __name__=='__main__':
    unittest.main()
