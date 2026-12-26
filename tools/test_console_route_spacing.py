"""Check prompt placement after silent CONOUT on a disposable cpmsim disk.

Pass cpmsim and a boot image. Include --diskdefs for Standard, omit for
Banked HD512. Requires cpmtools, z80asm and pexpect.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import pexpect


def program(work, terminated):
    # A suppressed LF must not hide a needed break. A suppressed X must
    # not add one. Restore both copies of the route via BDOS Function 8.
    lines = ['ASEG', 'ORG 100H', 'LD SP,5000H']
    for c in b'XYZ' + (b'\r\n' if terminated else b''):
        lines.extend([f'LD E,{c}', 'LD C,2', 'CALL 5'])
    lines.extend(['LD A,(3)', 'PUSH AF', 'OR 3', 'LD (3),A',
                  'LD HL,(1)', 'LD DE,9', 'ADD HL,DE',
                  'LD C,88' if terminated else 'LD C,10',
                  'CALL OUTPUT', 'POP AF', 'LD E,A', 'LD C,8', 'CALL 5',
                  'JP 0', 'OUTPUT: JP (HL)', 'END'])
    (work/'route.mac').write_text(''.join(('' if ':' in x else '        ') + x + '\n' for x in lines))
    subprocess.run(['z80asm', '-fb', '-oroute.com', 'route.mac'], cwd=work, check=True)


def run(sim, system, diskdefs):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        disks = work/'disks'
        (disks/'images').mkdir(parents=True)
        boot = disks/'drivea.dsk'
        shutil.copyfile(system, boot)
        if diskdefs:
            shutil.copyfile(diskdefs, work/'diskdefs')
            fmt, target = 'bettercpm-default', disks/'driveb.dsk'
            target.write_bytes(b'\xe5' * 368640)
            args, prefix = ['-z', '-d', str(disks)], b'A0> '
        else:
            (work/'diskdefs').write_text(
                'diskdef hd512\n seclen 512\n tracks 1040\n sectrk 16\n'
                ' blocksize 4096\n maxdir 512\n skew 0\n boottrk 16\n os 2.2\nend\n')
            fmt, target, args, prefix = 'hd512', boot, [], b'A0 [ROOT]> '
        for i in (0, 1):
            program(work, i)
            subprocess.run(['cpmcp', '-T', 'raw', '-f', fmt, target, 'route.com',
                            f'0:ROUTE{i}.COM'], cwd=tmp, check=True)
        env = dict(os.environ, XDG_CONFIG_HOME=tmp,
                   PATH=str(sim.parent/'srctools') + ':' + os.environ['PATH'])
        child = pexpect.spawn(str(sim), args, cwd=tmp, env=env, timeout=45)
        try:
            ready = b'\r' + prefix + b' \r' + prefix
            child.expect_exact(ready)
            for i in (0, 1):
                command = (b'B:' if diskdefs else b'') + f'ROUTE{i}'.encode()
                child.send(command + b'\r')
                child.expect_exact(ready)
                expected = b'\r' + prefix + command + b' \r\nXYZ\r\n' + prefix
                if not child.before.endswith(expected):
                    raise AssertionError((command, child.before[-100:]))
            print('PASS silent LF and silent X after IOBYTE restore')
        finally:
            child.close(force=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('sim', 'system', '--diskdefs'):
        parser.add_argument(key, type=lambda p: Path(p).resolve())
    run(**vars(parser.parse_args()))
