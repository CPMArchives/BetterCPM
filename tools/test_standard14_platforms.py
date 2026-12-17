"""Keep missing or stale desktop receipts from promoting a Z80-only run."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from run_model2_qualification import EMU_SHA
from platform_release import VERSION
from verify_standard14_platforms import sha, trs_checks, verify, resume_desktop


class DesktopEvidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.common = dict(target='trs80gp',system_sha256='a'*64)
        self.disk = self.common['system_sha256']
        z80 = self.root/'z80'
        z80.mkdir()
        record = dict(**self.common, status='PASS', com_bytes=54272, filesystem_unchanged=True,
                      installed_protected_sha256='b'*64,
                      checks=['SYSGEN','installed cold boot','VER','STAT MEM','CONFIG F',
                              'NDR/PATH','RSX unload','HELP VAR'])
        for job in ('install','cold'):
            log = z80/(job+'.bin')
            log.write_bytes(job.encode())
            record[job] = dict(transcript_sha256=sha(log))
        (z80/'result.json').write_text(json.dumps(record))
        self.smoke = dict(status='PASS_FOCUSED_SYSTEM_SMOKE', source_image_unchanged=True,
                          emulator_sha256=EMU_SHA,
                          observed=[VERSION,'candidate','Active H/M/V bytes: 192 0 0','WORK',
                                    'Enable variables','STAT 1.0','54272 bytes'])
        self.install = dict(status='PASS_FOCUSED_INSTALL', filesystem_unchanged=True,
                            source_master_unchanged=True, maximum_com=54272,
                            emulator_sha256=EMU_SHA, cold_boot_identity_and_ordinary_com='PASS',
                            installed_protected_sha256=record['installed_protected_sha256'])

    def receipt(self, job, values):
        path = self.root/('desktop-'+job)
        path.mkdir(exist_ok=True)
        (path/'result.json').write_text(json.dumps({**self.common, **values}))

    def check_status(self):
        return trs_checks(self.root,'trs80gp',self.disk)['status']

    def test_desktop_requires_both_runs(self):
        self.assertEqual(self.check_status(),'DESKTOP_PENDING')
        self.receipt('smoke', self.smoke)
        self.assertEqual(self.check_status(),'DESKTOP_PENDING')
        self.receipt('install', self.install)
        self.assertEqual(self.check_status(),'PASS')

    def test_launch_denied_is_pending_but_guest_failure_is_an_error(self):
        self.receipt('smoke', dict(status='FAIL',error='BOOTSTRAP_NOT_PRIVILEGED, code 1100'))
        self.assertEqual(self.check_status(),'DESKTOP_PENDING')
        self.receipt('smoke', dict(status='FAIL',error='wrong sign-on'))
        with self.assertRaises(ValueError):
            self.check_status()

    def test_reject_wrong_media_or_partial_smoke(self):
        for fault in (dict(target='trs80m2'),dict(system_sha256='x'*64),dict(observed=[])):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.receipt('smoke', {**self.smoke, **fault})
                self.check_status()

    def test_standalone_receipts_must_both_match_the_original_disk(self):
        separate = self.root/'independent'
        separate.mkdir()
        self.receipt('smoke', self.smoke)
        self.receipt('install', self.install)
        def verify_separate():
            return trs_checks(self.root, 'trs80gp', self.disk, separate)['status']
        (self.root/'desktop-install').rename(separate/'desktop-install')
        self.assertEqual(verify_separate(), 'DESKTOP_PENDING')
        (self.root/'desktop-smoke').rename(separate/'desktop-smoke')
        self.assertEqual(verify_separate(), 'PASS')
        path = separate/'desktop-install/result.json'
        path.write_text(json.dumps({**self.common, **self.install, 'system_sha256': '0'*64}))
        with self.assertRaisesRegex(ValueError, 'desktop-install'):
            verify_separate()

    def test_reject_partial_results_and_unpinned_emulators(self):
        for job, fields, change in (
            ('smoke', self.smoke, dict(observed=['Active H/M/V bytes: 192 0 0'])),
            ('smoke', self.smoke, dict(emulator_sha256='0'*64)),
            ('install', self.install, dict(emulator_sha256='0'*64)),
            ('install', self.install, dict(cold_boot_identity_and_ordinary_com='FAIL')),
        ):
            with self.subTest(job=job, change=change):
                self.receipt('smoke', self.smoke)
                self.receipt('install', self.install)
                self.receipt(job, {**fields, **change})
                with self.assertRaises(ValueError):
                    self.check_status()

    def test_reject_different_install(self):
        self.receipt('install', {**self.install, 'installed_protected_sha256':'c'*64})
        with self.assertRaises(ValueError):
            self.check_status()

    def test_reject_transcript_change(self):
        (self.root/'z80/cold.bin').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.check_status()

    @patch('sys.platform','darwin')
    @patch('trs80gp_launch.require_launch_services')
    @patch('verify_standard14_platforms.subprocess.run')
    def test_resume_preserves_blocked_receipt_and_skips_pass(self, run, lookup):
        folder = self.root/'trs80gp'
        old = folder/'desktop-install'
        old.mkdir(parents=True)
        (old/'result.json').write_text('blocked')
        state = dict(smoke='PASS', install='BLOCKED_LAUNCHSERVICES_1100')
        evidence = dict(pending=['trs80gp'], platforms=dict(trs80gp=dict(trs80gp=state)))
        lookup.side_effect = RuntimeError('denied')
        with self.assertRaises(RuntimeError):
            resume_desktop(self.root, evidence)
        self.assertTrue(old.exists())
        run.assert_not_called()
        lookup.side_effect = None
        resume_desktop(self.root, evidence)
        run.assert_called_once()
        self.assertEqual(Path(run.call_args.args[0][2]).name, 'test_release_13_install.py')
        saved, = folder.glob('previous-*/desktop-install/result.json')
        self.assertEqual(saved.read_text(),'blocked')

    def test_reject_same_build_twice(self):
        with self.assertRaisesRegex(ValueError,'second build'):
            verify(self.root,self.root,self.root)


if __name__ == '__main__':
    unittest.main()
