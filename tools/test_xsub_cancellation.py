#!/usr/bin/env python3
"""Regression on private copies. Requires cpmtools and pexpect.

Pass the native simulator, unmodified boot image and newly built XSUB.COM.
For Standard also pass the matching Utilities disk as --utilities.
For Banked use a factory cpmsim drivea.dsk at each supported TPA.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import pexpect


def run(sim, system, xsub, utilities):
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        disks = w / 'disks'
        (disks / 'images').mkdir(parents=True)
        boot = disks / 'drivea.dsk'
        shutil.copyfile(system, boot)
        if utilities:
            shutil.copyfile(utilities, disks / 'driveb.dsk')
            target = disks / 'drivec.dsk'
            geometry = """seclen 256
 tracks 80
 sectrk 18
 blocksize 2048
 maxdir 64
 skewtab 0,4,8,12,16,2,6,10,14,1,5,9,13,17,3,7,11,15
 boottrk 6"""
            prefix, good, bad = 'C:', 'C:XSUB B0:', 'C:XSUB C0:'
            args = ['-z', '-d', str(disks)]
        else:
            target = boot
            geometry = """seclen 512
 tracks 1040
 sectrk 16
 blocksize 4096
 maxdir 512
 skew 0
 boottrk 16"""
            prefix, good, bad = '', 'XSUB', 'XSUB B0:'
            args = []
        (w / 'diskdefs').write_text('diskdef test\n '+geometry+'\n os 2.2\nend\n')

        def tool(name, *params):
            subprocess.run([name, '-T', 'raw', '-f', 'test', str(target),
                            *params], check=True, cwd=w)

        if utilities:
            target.write_bytes(b'\xe5' * (80 * 18 * 256))
        else:
            tool('cpmrm', '0:XSUB.COM')
        tool('cpmcp', str(xsub), '0:XSUB.COM')
        # Print a marker, then jump to zero. READ requests one buffered line.
        mark = bytes.fromhex('0e09110b01cd0500c30000') + b'TAIL-RAN$'
        read = bytes.fromhex('1100020e0acd05000e09111301cd0500c30000')
        read = (read+b'READ-RAN$').ljust(256, b'\0') + bytes([40, 0])+bytes(42)

        def job(*lines):
            return ('\r\n'.join(lines)+'\r\n').encode().ljust(128, b'\x1a')

        for name, data in {
            'MARK.COM': mark, 'READ.COM': read,
            'CANCEL.SUB': job(bad, prefix+'READ', prefix+'MARK'),
            'SYNTAX.SUB': job(bad+' C0:', prefix+'MARK'),
            'OK.SUB': job(good, prefix+'READ', prefix+'MARK', prefix+'MARK')
        }.items():
            (w / name).write_bytes(data)
            tool('cpmcp', name, '0:'+name)
        env = dict(os.environ, PATH=str(sim.parent/'srctools')+':'+os.environ['PATH'],
                   XDG_CONFIG_HOME=str(w/'config'))
        child = pexpect.spawn(str(sim), args, cwd=tmp, env=env, timeout=12,
                              encoding='latin1')
        prompt = r'\rA0(?: \[ROOT\])?> _ \rA0(?: \[ROOT\])?> '
        try:
            child.expect(prompt)
            for script, message in [('CANCEL', 'Xsub Load Error'),
                                    ('SYNTAX', 'Invalid usage.'), ('OK', 'READ-RAN')]:
                child.send('SUBMIT '+prefix+script+'\r')
                child.expect(prompt)
                result = child.before
                if (message not in result or result.count('TAIL-RAN') != int(script == 'OK')
                        or result.count('READ-RAN') != int(script == 'OK')):
                    raise AssertionError(result)
            child.send(prefix+'MARK\r')
            child.expect_exact('TAIL-RAN')
            child.expect(prompt)
        finally:
            child.close(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['sim', 'system', 'xsub', '--utilities']:
        parser.add_argument(name, type=lambda value: Path(value).resolve())
    run(**vars(parser.parse_args()))
