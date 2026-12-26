#!/usr/bin/env python3
"""Distribution failure gates: no silent omissions, overfill, or stale cache."""
import json
from pathlib import Path
import tempfile
import unittest
from build_distribution import capacity, selected_files, current_build, digest, publish_named, publish_generation, validate_config_fingerprint, development_identity, validate_cpmsim_banner


class DistributionGates(unittest.TestCase):
    def test_package_identity_is_independent_of_rcp_development(self):
        from unittest.mock import patch
        package = json.loads((Path(__file__).resolve().parents[1]/'metadata/release-package.json').read_text())
        expected = 'BetterCP/M ' + package['version']
        if package['version'] in ('1.3', '1.4') and not package['status'].startswith('qualified'):
            expected += ' candidate'
        for development in (True, False):
            with patch('utility_versions.display_development',return_value=development):
                self.assertEqual(development_identity(), expected)
        source=(Path(__file__).resolve().parents[1]/'src/cpx/rcp.mac').read_text()
        self.assertRegex(source,r'BC_VERSION:\s*; @release-heading@')

    def test_cpmsim_cold_banner_and_ver(self):
        from build_rcp_transients import release_banner
        banner = release_banner('z80pack')
        identity = development_identity()
        echo = '\rA0>  \rA0> V \rA0> VE \rA0> VER \rA0> VER\rA0> VER \r\n'
        prompt = '\r\nA0> \rA0>  \rA0> '
        transcript = banner + echo + identity + prompt
        validate_cpmsim_banner(transcript, identity)
        validate_cpmsim_banner(banner + echo + identity + ' candidate' + prompt,
                                identity + ' candidate')
        for case, invalid in {
            'wrong platform': transcript.replace(' - cpmsim', ' - IMSAI'),
            'missing hint': transcript.replace('Type TYPE README.TXT for more', ''),
            'warm banner': transcript + banner,
            'late banner': echo + identity + prompt + banner,
            'missing VER': banner + echo + prompt,
            'wrong VER': banner + echo + identity + '.99' + prompt,
            'repeated VER': transcript + '\r\n' + identity + prompt,
            'identity from ED': banner + echo + prompt + 'A0> ED /VER\r\n' + identity + prompt,
        }.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate_cpmsim_banner(invalid, identity)

    def test_planned_missing_is_reported(self):
        m={'system_disk':[{'name':'WHEREIS.COM','targets':['z80pack'],
                           'status':'planned','reason':'not implemented'}]}
        selected,omitted=selected_files(m,'z80pack',Path('/nonexistent'))
        self.assertEqual(selected,[])
        self.assertEqual(omitted[0]['status'],'planned')

    def test_implemented_missing_fails(self):
        m={'system_disk':[{'name':'DIR.COM','targets':['z80pack'],
                           'status':'implemented','artifact':'missing','user':0}]}
        with self.assertRaises(FileNotFoundError):
            selected_files(m,'z80pack',Path('/nonexistent'))

    def test_startup_requires_script_and_submit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'submit').write_bytes(b'program')
            manifest = {'cold_start_command': 'SUBMIT STARTUP', 'system_disk': [
                {'name': 'SUBMIT.COM', 'targets': ['z80pack'], 'status': 'implemented',
                 'artifact': 'submit', 'user': 0}]}
            with self.assertRaisesRegex(ValueError, 'requires SUBMIT.COM and STARTUP.SUB'):
                selected_files(manifest, 'z80pack', root)
            (root / 'startup').write_bytes(b'VER\r\n\x1a')
            manifest['system_disk'].append(
                {'name': 'STARTUP.SUB', 'targets': ['z80pack'], 'status': 'implemented',
                 'artifact': 'startup', 'user': 0})
            selected, omitted = selected_files(manifest, 'z80pack', root)
            self.assertEqual(len(selected), 2)
            self.assertEqual(omitted, [])

    def test_clock_release_scope_and_no_default_load(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'metadata/distribution.json').read_text())
        for target in ('z80pack','trs80gp'):
            entries=[e for e in manifest['system_disk'] if target in e['targets']]
            clock=[e for e in entries if e['name']=='P2DOS.RSX']
            self.assertEqual(len(clock),1)
            self.assertEqual(clock[0]['user'],0)
            self.assertFalse({'T104C3.RSX','T104Z8.RSX'} & {e['name'] for e in entries})
            script=next(e for e in entries if e['name']=='STARTUP.SUB')
            text=(root/script['artifact']).read_bytes()
            self.assertNotIn(b'P2DOS',text)
            self.assertNotIn(b'ZPRTC',text)
            self.assertNotIn(b'FREHDCLK',text)

    def test_platform_monitor_startup(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'metadata/distribution.json').read_text())
        for target,expected in [('trs80gp',True),('z80pack',False)]:
            entries=[e for e in manifest['system_disk'] if target in e['targets']]
            scripts=[e for e in entries if e['name']=='STARTUP.SUB']
            self.assertEqual(len(scripts),1)
            data=(root/scripts[0]['artifact']).read_bytes()
            self.assertEqual(b'RSX LOAD ADM3A' in data,expected)
            for name in ['ADM3A.RSX','ADMTST.COM']:
                self.assertTrue(any(e['name']==name for e in entries))
            self.assertNotIn(b'RSX LOAD M4SCRN',data)
            if expected:
                self.assertLess(data.index(b'RSX LOAD ADM3A'),data.index(b'CLS'))
                self.assertLess(data.index(b'CLS'),data.index(b':VER /BANNER'))

    def test_portable_vt52_backend_manifest(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'metadata/distribution.json').read_text())
        for target,backend,other in [('trs80gp','M4SCRN.RSX','ANSISCRN.RSX'),
                                     ('z80pack','ANSISCRN.RSX','M4SCRN.RSX')]:
            names={e['name'] for e in manifest['system_disk'] if target in e['targets'] and e['status']=='implemented'}
            self.assertTrue({'VT52.RSX','VT52TST.COM','ANSI.RSX','ANSITST.COM',backend}.issubset(names))
            self.assertNotIn(other,names)

    def test_system_editor_manifest(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'metadata/distribution.json').read_text())
        entries=[e for e in manifest['system_disk'] if e['name']=='ED.COM']
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0]['status'],'implemented')
        self.assertEqual(entries[0]['artifact'],'build/utilities/ED.COM')
        self.assertEqual(set(entries[0]['targets']),
                         {'z80pack','trs80gp','trs80m2','altair','cromemco','imsai'})

    def test_config_fingerprint_manifest(self):
        root=Path(__file__).resolve().parents[1]
        manifest=json.loads((root/'metadata/distribution.json').read_text())
        self.assertFalse(any(e['name']=='SYSGEN.DAT' for e in manifest['system_disk']))

    def test_config_fingerprint_matches_installed_carrier(self):
        import struct
        from config_validation import validation_record
        from system_layout import LAYOUT
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);raw=root/'system.raw'
            base=LAYOUT['SYSTEM'];resident=bytearray(52*128)
            resident[:8]=b'BDCF'+bytes((5,4,4,64))
            struct.pack_into('<HH',resident,8,base+64,base+96)
            image=bytearray(80*128);image[8*128:60*128]=resident;raw.write_bytes(image)
            record=validation_record(resident,base,52,8,80)
            files=[({'name':'CONFIG.COM','user':0},b'program'+record)]
            validate_config_fingerprint('trs80gp',raw,files,root)
            for bad in [b'program',record[:-1],validation_record(resident,base,52,8,36),
                        record+record]:
                with self.assertRaisesRegex(ValueError,'fingerprint does not match'):
                    validate_config_fingerprint('trs80gp',raw,[({'name':'CONFIG.COM','user':0},bad)],root)
            image[8*128+500]^=1;raw.write_bytes(image)
            with self.assertRaisesRegex(ValueError,'fingerprint does not match'):
                validate_config_fingerprint('trs80gp',raw,files,root)

    def test_capacity_accounts_for_directory_and_extents(self):
        geometry={'block':1024,'blocks':5,'directory_blocks':2,'entries':1}
        with self.assertRaises(ValueError):
            capacity([({'name':'BIG.COM'},bytes(3073))],geometry)
        with self.assertRaises(ValueError):
            capacity([({'name':'A.COM'},b'a'),({'name':'B.COM'},b'b')],geometry)

    def test_named_publication_preserves_previous_image_on_bad_copy(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);generation=root/'generation';target=generation/'trs80gp'
            target.mkdir(parents=True)
            name='BetterCPM-Distribution-trs80gp-80T-DS-System.dmk'
            source=target/name;source.write_bytes(b'new')
            destination=root/'build/trs80'/name
            destination.parent.mkdir(parents=True);destination.write_bytes(b'previous')
            report={'target':'trs80gp','sha256':digest(b'expected')}
            with self.assertRaises(ValueError):
                publish_named(generation,[(target,source,report)],root)
            self.assertEqual(destination.read_bytes(),b'previous')
            report['sha256']=digest(b'new')
            publish_named(generation,[(target,source,report)],root)
            self.assertEqual(destination.read_bytes(),b'new')

    def test_model2_generation_and_private_profile_match(self):
        from trs80m2_distribution import SYSTEM_NAME
        from trs80m2_utilities import system_digest
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            publication = root/'stage'
            out = publication/'trs80m2'
            out.mkdir(parents=True)
            image = out/SYSTEM_NAME
            image.write_bytes(b'qualified System disk')
            archive = out/'System.zip'
            archive.write_bytes(b'qualified kit')
            report = {'target':'trs80m2','profile':'model2-fullram','image':image.name,
                      'sha256':digest(image.read_bytes()),'compatibility_id':'matching',
                      'system_archive':{'name':archive.name,'sha256':digest(archive.read_bytes())}}
            (out/'report.json').write_text(json.dumps(report))
            reports = [(out,image,report)]
            generation = root/'release'
            publish_generation(publication,generation,reports)
            self.assertEqual(publish_named(generation,reports,root),[root/'build/trs80m2'/SYSTEM_NAME])
            self.assertEqual(system_digest(generation/'trs80m2','matching'),report['sha256'])
            with self.assertRaises(ValueError):
                system_digest(generation/'trs80m2','another profile')
            (generation/'trs80m2'/archive.name).write_bytes(b'damaged')
            with self.assertRaises(ValueError):
                publish_generation(publication,generation,reports)

    def test_repeat_build_reuses_release_and_restores_named_image(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);candidate=root/'candidate';target=candidate/'trs80gp'
            target.mkdir(parents=True)
            image=target/'disk.dmk';image.write_bytes(b'qualified image')
            report={'target':'trs80gp','sha256':digest(image.read_bytes())}
            (target/'report.json').write_text(json.dumps(report))
            (target/'build.log').write_text('first build')
            reports=[(target,image,report)];generation=root/'release'
            self.assertFalse(publish_generation(candidate,generation,reports))
            (target/'build.log').write_text('repeat build')
            self.assertTrue(publish_generation(candidate,generation,reports))
            self.assertEqual((generation/'trs80gp/build.log').read_text(),'first build')
            named=root/'build/trs80/disk.dmk';named.parent.mkdir(parents=True)
            named.write_bytes(b'changed by emulator')
            publish_named(generation,reports,root)
            self.assertEqual(named.read_bytes(),b'qualified image')

    def test_repeat_build_rejects_damaged_or_different_release(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);candidate=root/'candidate';target=candidate/'trs80gp'
            target.mkdir(parents=True)
            image=target/'disk.dmk';image.write_bytes(b'qualified image')
            report={'target':'trs80gp','sha256':digest(image.read_bytes())}
            (target/'report.json').write_text(json.dumps(report))
            reports=[(target,image,report)];generation=root/'release'
            publish_generation(candidate,generation,reports)
            stored=generation/'trs80gp/disk.dmk';stored.write_bytes(b'damaged')
            with self.assertRaisesRegex(ValueError,'integrity'):
                publish_generation(candidate,generation,reports)
            self.assertEqual(stored.read_bytes(),b'damaged')
            stored.write_bytes(image.read_bytes())
            saved=generation/'trs80gp/report.json'
            saved.write_text(json.dumps(dict(report,source='different')))
            with self.assertRaisesRegex(ValueError,'differs'):
                publish_generation(candidate,generation,reports)
            saved.unlink()
            with self.assertRaisesRegex(ValueError,'incomplete'):
                publish_generation(candidate,generation,reports)

    def test_cache_rejects_source_and_artifact_drift(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t);root=work/'z80pack';root.mkdir()
            (root/'artifact').write_bytes(b'good')
            stamp={'source':{'revision':'x'},'artifacts':{'artifact':digest(b'good')}}
            (root/'build-state.json').write_text(json.dumps(stamp))
            self.assertEqual(current_build(work,'z80pack',stamp['source'],True),root)
            with self.assertRaises(ValueError):
                current_build(work,'z80pack',{'revision':'y'},True)
            (root/'artifact').write_bytes(b'old')
            with self.assertRaises(ValueError):
                current_build(work,'z80pack',stamp['source'],True)


if __name__=='__main__':
    unittest.main()
