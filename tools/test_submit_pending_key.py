#!/usr/bin/env python3
"""Run on a disposable cpmsim copy. Requires pexpect and cpmtools."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import pexpect


def program(message, tail='c30000'):
    code = bytes.fromhex('0e09110001cd0500'+tail)
    return code[:3]+bytes([len(code)])+code[4:]+message.encode()+b'\r\n$'


def exercise(sim, system, diskdefs):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        disks = work/'disks'
        disks.mkdir()
        shutil.copyfile(system, disks/'drivea.dsk')
        shutil.copyfile(diskdefs, work/'diskdefs')
        b = disks/'driveb.dsk'
        b.write_bytes(b'\xe5' * (80 * 18 * 256))
        # HOLD polls Function 11 until a byte is pending, then jumps to zero
        # without consuming it. No host timing determines the test result.
        job = b'B:HOLD\r\nB:MARK\r\nB:TAIL\r\n'
        for name, data in {
            'HOLD.COM': program('HOLDING', '0e0bcd0500b728f8c30000'),
            'MARK.COM': program('MARK-RAN', 'c9'),
            'TAIL.COM': program('TAIL-RAN', '0e00cd0500'),
            'WARM.COM': program('WARMING'),
            'RUN.SUB': job.replace(b'HOLD', b'WARM').ljust(128,b'\x1a'),
            'WAIT.SUB': job.ljust(128, b'\x1a'),
            'LAST.SUB': b'B:HOLD\r\n'.ljust(128, b'\x1a'),
        }.items():
            (work/name).write_bytes(data)
            subprocess.run(['cpmcp','-T','raw','-f','bettercpm-default',b,name,
                            '0:'+name], cwd=tmp, check=True)
        env = dict(os.environ, XDG_CONFIG_HOME=str(work/'config'),
                   PATH=str(sim.parent/'srctools')+':'+os.environ['PATH'])
        child = pexpect.spawn(str(sim), ['-z','-d',str(disks)], cwd=tmp,
                              env=env, timeout=12, encoding='latin1')
        prompt = r'\rA0> _ \rA0> '
        try:
            child.expect(prompt)
            for key in [None,'Q','\x03']*3:
                child.send('SUBMIT B:WAIT\r' if key else 'SUBMIT B:RUN\r')
                child.expect_exact('HOLDING' if key else 'WARMING')
                if key:
                    child.send(key)
                child.expect(prompt)
                result = child.before
                for tag in ['MARK-RAN','TAIL-RAN']:
                    if result.count(tag) != int(key is None):
                        raise AssertionError((key, result))
                child.send('B:MARK\r')
                child.expect_exact('MARK-RAN')
                child.expect(prompt)
            # No remaining record. Preserve interactive typeahead.
            child.send('SUBMIT B:LAST\r')
            child.expect_exact('HOLDING')
            child.send('B:MARK\r')
            child.expect_exact('MARK-RAN')
            child.expect(prompt)
        finally:
            child.close(force=True)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    for name in ('sim','system','diskdefs'):
        args.add_argument(name,type=lambda s:Path(s).resolve())
    exercise(**vars(args.parse_args()))
    print('PASS pending keys, normal returns, subsequent commands and last-record typeahead')
