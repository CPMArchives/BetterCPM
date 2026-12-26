"""Exercise raw cpmsim boundaries on a disposable image. Run with assertions enabled."""
import argparse
import os
from pathlib import Path
import re
import shutil
import tty
import subprocess
from tempfile import TemporaryDirectory
from test_romwbw_system import Terminal

CASES = [b'', b'X', b'X\r\n', b'\r\nX\r\n', b'X\r\n\r\n', b'X\r']


def guest(data, direct):
    # JP (HL) thunk calls CONOUT relative to the public WBOOT vector.
    code = bytearray()
    for byte in data:
        if direct:
            code.extend([14, byte, 0x2a, 1, 0, 0x11, 9, 0, 0x19, 0xcd])
            code.extend((0x103 + 12*len(data)).to_bytes(2, 'little'))
        else:
            code.extend([30, byte, 14, 2, 0xcd, 5, 0])
    return code + b'\xc3\0\0\xe9'


def run(args, work):
    disks = work/'disks'
    disks.mkdir()
    disk = disks/'drivea.dsk'
    shutil.copyfile(args.image, disk)
    stock = args.profile == 'stock'
    banked = args.profile == 'banked'
    if banked:
        from romwbw_media import DISKDEFS
        (work/'diskdefs').write_text(DISKDEFS)
        fmt = 'bettercpm-romwbw'
    elif stock:
        fmt = 'ibm-3740'
    else:
        shutil.copyfile(args.image.parent/'diskdefs', work/'diskdefs')
        fmt = 'bettercpm-default'
        for letter in 'bcd':
            (disks/f'drive{letter}.dsk').write_bytes(b'\xe5'*disk.stat().st_size)

    target = disk if banked else disks/'driveb.dsk'
    if stock:
        target.write_bytes(b'\xe5'*disk.stat().st_size)

    def put(name, data):
        (work/name).write_bytes(data)
        subprocess.run(['cpmcp','-T','raw','-f',fmt,target,name,'0:'+name],cwd=work,check=True)

    # Separate small guests keep the output probes independent of argument parsing.
    for direct in range(2):
        for i, data in enumerate(CASES):
            put(f'P{direct}{i}.COM', guest(data, direct))
    put('ABC.TXT' if stock else 'A_B.TXT', b'HELLO_1\r\n\x1a')
    put('NOEND.TXT', b'HELLO_2\x1a')
    prefix = b'A0 [ROOT]> ' if banked else b'A0> '
    ready = b'A>' if stock else b'\r'+prefix+b' \r'+prefix
    t = Terminal(args.sim,work,command=[str(args.sim)] if banked else [str(args.sim),'-z','-d',str(disks)])
    pattern = re.escape(ready.decode())
    try:
        t.expect(pattern)
        tty.setraw(t.master)
        if not stock:
            # Send immediately on readiness, then verify every complete redraw.
            # Include a literal underscore. The output must execute exactly once.
            start = t.cursor
            line = b'ECHO ON_E'
            for i, key in enumerate(line, 1):
                os.write(t.master, bytes([key]))
                row = b'\r'+prefix+line[:i]
                t.expect(re.escape((row+b' '+row).decode()))
            os.write(t.master,b'\r')
            t.expect(pattern)
            raw = bytes(t.data[start:t.cursor])
            assert raw.endswith(b'\r\nON_E\r\n'+prefix+ready),raw
            assert raw.count(b'\r\nON_E\r\n') == 1
            # The same recognizer must not accept an echo or partial replay.
            for bad in (ready[:-1],prefix+b'SUBMIT X\r\n',b'program: '+prefix):
                assert not re.search(pattern,bad.decode())
        def issue(line):
            if stock:
                line = line.replace(b'A_B.TXT',b'ABC.TXT')
            if not banked:
                if line.startswith(b'P'):
                    line = b'B:'+line
                elif line.startswith(b'REN '):
                    line = line.replace(b'=',b'=B:')
                elif line.startswith((b'DIR ',b'TYPE ',b'ERA ')):
                    line = line.replace(b' ',b' B:',1)
            start = t.cursor
            os.write(t.master,line+b'\r')
            if banked and line.startswith(b'ERA '):
                t.expect(r'Erase\? Y/N ')
                os.write(t.master,b'Y')
            t.expect(pattern)
            raw = bytes(t.data[start:t.cursor])
            if stock:
                print(line,repr(raw))
                return raw
            assert b'\r'+prefix+b'_ \r'+prefix not in raw
            body = raw.split(b'\r\n',1)[1]
            assert body.endswith(prefix+ready),raw[-140:]
            result = body[:-len(prefix+ready)]
            print(line,repr(result[:140]),flush=True)
            return result
        empty = issue(b'')
        missing = issue(b'DIR FRED.DAT')
        match = issue(b'DIR A_B.TXT')
        exact = issue(b'TYPE A_B.TXT')
        short = issue(b'TYPE NOEND.TXT')
        if stock:
            assert b'NO FILE' in missing and b'ABC' in match and b'HELLO_1' in exact
        if not stock:
            assert empty == b'' and b'NO FILE' in missing and b'A_B' in match
            assert exact == b'HELLO_1\r\n' and short == b'HELLO_2\r\n'
            for result in (missing,match,issue(b'DIR P*.COM'),issue(b'VER'),issue(b'TYPE FRED.DAT')):
                assert result and not result.startswith(b'\r\n') and not result.endswith(b'\r\n\r\n')
            assert issue(b'ECHO KEEP_ME') == b'KEEP_ME\r\n'
            assert issue(b'\x0b') == b'KEEP_ME\r\n'
            assert issue(b'ECHO BAD\x18ECHO GOOD') == b'GOOD\r\n'
            assert issue(b'ECHO ABX\x08C') == b'ABC\r\n'
            assert issue(b'ECHO AC\x1cB') == b'ABC\r\n'
            assert issue(b'ECHO ABXC\x1c\x1c\x07') == b'ABC\r\n'
            assert issue(b'FOO_BAD') == b'?\r\n'
        for direct in range(2):
            for i, data in enumerate(CASES):
                result = issue(f'P{direct}{i}'.encode())
                if stock:
                    assert result.endswith(b'\r\n'+data+b'\r\nA>'),result
                else:
                    assert result == data + (b'\r\n' if data and not data.endswith(b'\n') else b''),result
        if not stock:
            issue(b'REN NEW_.TXT=A_B.TXT')
            assert issue(b'TYPE NEW_.TXT') == exact
            issue(b'ERA NEW_.TXT')
            assert b'NO FILE' in issue(b'DIR NEW_.TXT')
            os.write(t.master,b'ABORT\x03')
            t.expect(pattern)
            if banked:
                os.write(t.master,b'PROMPT TEST_>\r')
                t.expect(r'\rTEST_>  \rTEST_> ')
                os.write(t.master,b'ECHO X_Y\r')
                t.expect(r'\r\nX_Y\r\nTEST_> \rTEST_>  \rTEST_> ')
            else:
                os.write(t.master,b'B2:\r')
                t.expect(r'\rB2>  \rB2> ')
            print('PASS warm boot and prompt change')
    finally:
        args.log.write_bytes(t.data)
        t.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile',choices=['stock','standard','banked'])
    for name in ('sim','image','log'):
        parser.add_argument(name,type=lambda s:Path(s).resolve())
    assert __debug__
    with TemporaryDirectory() as tmp:
        run(parser.parse_args(),Path(tmp))
