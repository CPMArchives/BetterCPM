"""Published 1.3 provenance, selection and strict candidate-policy regression."""
import json
from pathlib import Path
import tempfile
import unittest
from package_release_candidates import ROOT,documentation_sources,documentation_members,read_report,sha


class Release13(unittest.TestCase):
    def test_published_identity_and_eight_unchanged_assets(self):
        layout=json.loads((ROOT/'metadata/release-assets-1.3.json').read_text())
        published=json.loads((ROOT/'docs/releases/evidence/1.3-publication/release.json').read_text())
        self.assertEqual(layout['accepted_commit'],published['accepted_commit'])
        publication=json.loads((ROOT/layout['publication_record']).read_text())
        self.assertEqual(layout['version'], '1.3')
        self.assertEqual(publication['status'], 'PUBLISHED AND VERIFIED')
        self.assertEqual(publication['tag'], 'v1.3')
        self.assertEqual(publication['source_commit'],published['accepted_commit'])
        self.assertEqual(published['status'], 'MAINTAINER ACCEPTED RELEASE ARTIFACTS')
        self.assertEqual(published['accepted_commit'],'51e1092d01b2a23e6244faaa877a8c5c8d6eb388')
        approved=json.loads((ROOT/'docs/releases/evidence/1.3-frozen-51e/freeze.json').read_text())
        reviewed={a['filename']:a for a in approved['assets']}
        released={a['filename']:a for a in published['assets']}
        self.assertEqual(len(layout['assets']),8)
        self.assertEqual(approved['source_freeze_commit'], published['accepted_commit'])
        self.assertEqual(set(released), {a['filename'] for a in layout['assets']})
        for asset in layout['assets']:
            self.assertIn('1.3',asset['filename'])
            self.assertTrue((ROOT/asset['readme_template']).is_file())
            record=publication['published_assets'][asset['filename']]
            self.assertEqual((record['sha256'],record['bytes'],record['url']),
                             (asset['published_sha256'],asset['published_size_bytes'],asset['published_url']))
            self.assertEqual(asset['published_sha256'],released[asset['filename']]['sha256'])
            self.assertEqual(asset['published_sha256'],reviewed[asset['reviewed_filename']]['sha256'])
            self.assertEqual(asset['published_archive_root'],asset['archive_root']+'-candidate')
        revision = published['accepted_commit']
        tracked = documentation_sources(revision, '1.3')
        self.assertEqual(json.loads(tracked['metadata/release-package.json'])['version'], '1.3')
        files,evidence=documentation_members(tracked,revision,'1.3')
        self.assertEqual(len(evidence['manuals']),4)
        self.assertGreater(evidence['local_links_checked'],0)
        self.assertTrue(any('RELEASE-NOTES-1.3' in n for n in files))

    def test_model4_install_package_keeps_distribution_startup(self):
        from prepare_release_13 import align_model4_install_startup
        from startup_record import build, parse
        from system_layout import LAYOUT
        package=bytearray(20608);package[:6]=b'BCSY\x01\x01'
        package[256:512]=build(system_base=LAYOUT['SYSTEM'])
        # Non-BCST package content must remain byte-identical.
        package[512:]=bytes((i*7&255 for i in range(len(package)-512)))
        component={'name':'SYSTEM.SYS','user':0,'artifact':'native-reference'}
        files=[(component,bytes(package)),({'name':'OTHER.COM','user':0},b'unchanged')]
        changed=align_model4_install_startup(files,'SUBMIT STARTUP')
        actual=changed[0][1]
        self.assertEqual(parse(actual[256:512],system_base=LAYOUT['SYSTEM']),'SUBMIT STARTUP')
        self.assertEqual(actual[:256],package[:256]);self.assertEqual(actual[512:],package[512:])
        self.assertEqual(changed[1],files[1])
        self.assertEqual(package[256:512],build(system_base=LAYOUT['SYSTEM']))
        self.assertEqual(changed[0][0]['source_artifact_sha256'],sha(bytes(package)))
        self.assertEqual(parse(align_model4_install_startup(files,'')[0][1][256:512],
                               system_base=LAYOUT['SYSTEM']),'')
        with self.assertRaises(ValueError):align_model4_install_startup([],'')
        with self.assertRaises(ValueError):align_model4_install_startup([(component,b'bad')],'')

    def test_smoke_policy_cannot_reuse_12(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);(folder/'system.imd').write_bytes(b'image')
            row={'source':{'revision':'a'*40},'target':'trs80m2','image':'system.imd',
                 'sha256':sha(b'image'),'release_policy':'1.3-focused',
                 'validation':{'boot':{'status':'PENDING_SMOKE'},'inventory':dict.fromkeys(
                    ('exact_membership','independent_record_readback','allocation'),'PASS')}}
            def save():(folder/'report.json').write_text(json.dumps(row))
            save()
            with self.assertRaises(ValueError):read_report(folder,'a'*40)
            with self.assertRaises(ValueError):read_report(folder,'a'*40,allow_pending_smoke=True)
            read_report(folder,'a'*40,allow_pending_smoke=True,pending_policy='1.3-focused')
            row['release_policy']='1.2-focused';save()
            with self.assertRaises(ValueError):read_report(folder,'a'*40,allow_pending_smoke=True,pending_policy='1.3-focused')
            row['release_policy']='1.3-focused';row['validation']['inventory']['allocation']='FAIL';save()
            with self.assertRaises(ValueError):read_report(folder,'a'*40,allow_pending_smoke=True,pending_policy='1.3-focused')


if __name__=='__main__':unittest.main()
