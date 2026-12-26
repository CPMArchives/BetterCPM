#!/usr/bin/env python3
"""Check BDOS 13 and 37 after a checksum-equivalent CCS disk change.

Supply cpmsim and its boot image, adding --banked for Banked 62K or 63K.
Requires pexpect and z80asm. Only the copied boot image and temporary B:
are used. The host replacement is a controlled simulation, never a
recommended way to exchange a real disk.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def probe(work, assembler, reset):
    code = ['ASEG', 'ORG 100H', 'LD SP,4000H']

    def call(fn, de=None, check=False):
        if de is not None:
            code.append(f'LD DE,{de}')
        code.extend([f'LD C,{fn}', 'CALL 5'])
        if check:
            code.extend(['CP 4' if fn in (15, 16, 22) else 'CP 1', 'JP NC,BAD'])

    def read(fcb, value):
        call(26, 'BUF')
        call(15, fcb, True)
        call(20, fcb, True)
        code.extend(['LD A,(BUF)', f'CP {value}', 'JP NZ,BAD'])
        call(16, fcb, True)

    read('OLD', 65)
    call(9, 'WAIT')
    call(1)
    if reset == 13:
        call(13)
    else:
        call(14, 0)
        call(37, 2, True)
        call(14, 1)
    read('NEW', 66)
    call(22, 'AFTER', True)
    call(26, 'TEXT')
    call(40, 'AFTER', True)
    call(16, 'AFTER', True)
    code.extend(['LD DE,OK', 'JR SHOW', 'BAD: LD DE,FAIL', 'SHOW: LD C,9',
                 'CALL 5', 'JP 0', "WAIT: DB 'MEDIA-READY','$'",
                 "OK: DB 'MEDIA-OK','$'", "FAIL: DB 'MEDIA-FAIL','$'"])
    for fcb, name in [('OLD', 'ABC'), ('NEW', 'ABB'), ('AFTER', 'AFTER')]:
        code.extend([f"{fcb}: DB 2,'{name:<8}DAT'", 'DS 24,0'])
    code.extend(['BUF: DS 128,0', 'TEXT: DS 128,67', 'END'])
    (work/'media.mac').write_text('\n'.join(
        line if ':' in line else '        ' + line for line in code))
    subprocess.run([assembler, '-fb', '-omedia.com', 'media.mac'],
                   cwd=work, check=True)
    binary = (work/'media.com').read_bytes()
    if len(binary) > 1024:
        raise ValueError('Probe exceeds eight records')
    return binary.ljust(1024, b'\0')


def fixtures(binary):
    # CCS MMF017, six reserved tracks, 256-byte sectors, 2 KiB blocks.
    skew = (0, 4, 8, 12, 16, 2, 6, 10, 14, 1, 5, 9, 13, 17, 3, 7, 11, 15)
    image = bytearray([229]) * (80 * 18 * 256)
    directory = 6 * 18 * 256

    def install(slot, name, block, data, fill=229):
        pos = directory + 32 * slot
        entry = bytes(1) + name + bytes([0, 0, 0, len(data)//128, block]) + bytes(15)
        if len(entry) != 32:
            raise ValueError(name)
        image[pos:pos+32] = entry
        payload = data.ljust(2048, bytes([fill]))
        for i in range(8):
            track, sector = divmod(block * 8 + i, 18)
            start = directory + (track * 18 + skew[sector]) * 256
            image[start:start+256] = payload[i*256:i*256+256]

    install(0, b'MEDIA   COM', 1, binary)
    install(1, b'GUARD   DAT', 2, b'Y'*128)
    install(2, b'ABC     DAT', 3, b'A'*128)
    old = bytes(image)
    # C to B offsets the block change from 3 to 4.
    install(2, b'ABB     DAT', 4, b'B'*128)
    replacement = bytes(image)
    if sum(old[directory:directory+128]) != sum(replacement[directory:directory+128]):
        raise ValueError('Checksum mismatch')
    # F40 must use the sole newly freed low block and zero the rest.
    install(3, b'AFTER   DAT', 3, b'C'*128, 0)
    return old, replacement, bytes(image)


def exercise(sim, system, banked, assembler, reset):
    import pexpect
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        disks = work/'disks'
        (disks/'images').mkdir(parents=True)
        shutil.copyfile(system, disks/'drivea.dsk')
        target = disks/('images/TEST.DSK' if banked else 'driveb.dsk')
        old, replacement, expected = fixtures(probe(work, assembler, reset))
        target.write_bytes(old)
        args = [] if banked else ['-z', '-d', str(disks)]
        env = dict(os.environ, XDG_CONFIG_HOME=str(work/'config'),
                   PATH=str(sim.parent/'srctools') + os.pathsep + os.environ['PATH'],
                   CPMSIM_WRITABLE='TEST.DSK')
        prompt = r'\r[A-B]0(?: \[ROOT\])?> _ \r[A-B]0(?: \[ROOT\])?> '
        for cold in (False, True):
            child = pexpect.spawn(str(sim), args, cwd=tmp, env=env, timeout=20,
                                  encoding='latin1')
            try:
                child.expect(prompt)
                if banked:
                    child.send('CONFIG /BIND B 1 MMF017\r')
                    child.expect('Drive changed')
                    child.expect(prompt)
                    child.send('MOUNT B: TEST.DSK\r')
                    child.expect('mounted read/write')
                    child.expect(prompt)
                if cold:
                    for name, char in [('ABB', 'B'), ('AFTER', 'C'), ('GUARD', 'Y')]:
                        child.send('TYPE B:' + name + '.DAT\r')
                        child.expect(char * 128)
                        child.expect(prompt)
                else:
                    child.send('B:MEDIA\r')
                    child.expect('MEDIA-READY')
                    if target.read_bytes() != old:
                        raise AssertionError('Unexpected change before media exchange')
                    with target.open('r+b') as disk:
                        disk.write(replacement)
                    child.send('G')
                    if child.expect(['MEDIA-OK', 'MEDIA-FAIL']):
                        raise AssertionError('BDOS operation failed')
                    child.expect(prompt)
            finally:
                child.close(force=True)
            if target.read_bytes() != expected:
                raise AssertionError(f'F{reset} unexpected image, cold={cold}')
        print(f'PASS F{reset} ownership, full image and cold reads')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sim', 'system'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    parser.add_argument('--banked', action='store_true')
    parser.add_argument('--assembler', default='z80asm')
    options = vars(parser.parse_args())
    for fn in (13, 37):
        exercise(**options, reset=fn)
