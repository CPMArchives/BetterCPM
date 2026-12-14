"""Standard control disk and application checks for the banked console trial."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import check_banked_files as fs
from check_banked_calls import ROOT, assemble, check, digest

DATA = ROOT/'docs/engineering/evidence/2.0-console'
DUMP = ROOT/'third_party/dri-dump'
SOURCES = [Path(__file__).resolve(), DATA/'keys.mac', DATA/'lines.mac',
           DUMP/'DUMP.COM', DUMP/'provenance.json', ROOT/'tools/build_checked_package.py']


def programs(work, args, diagnostic):
    def client(name):
        code, _ = assemble(work, args.assembler, name, (DATA/(name+'.mac')).read_text(), 256)
        return code.ljust((len(code)+127)//128*128, b'\0')

    original = (DUMP/'DUMP.COM').read_bytes()
    hashes = json.loads((DUMP/'provenance.json').read_text())['sha256']
    check(digest(original) == hashes['DUMP.COM'], 'DRI reference changed')
    files = [(9, b'DUMP    COM', 9, original), (11, b'KEYS    COM', 11, client('keys'))]
    if diagnostic:
        files.append((12, b'LINES   COM', 13, client('lines')))
    return files


def standard(work, args):
    # Compose the original system tracks in a disposable profile copy.
    # B is the same test disk on all three boots. A has no startup files.
    root = work/'standard'
    shutil.copytree(args.workspace, root)
    builder = Path('tools/build_checked_package.py')
    check((root/builder).read_bytes() == (ROOT/builder).read_bytes(), 'package builder drift')
    env = dict(os.environ, BETTERCPM_BUILD_CONTEXT=str(root/'build/profile/context.json'))
    out = work/'control'
    subprocess.run([sys.executable, '-B', str(builder), '--assembler', args.assembler, '--output', out],
                   cwd=root, env=env, stdout=subprocess.DEVNULL, check=True, timeout=120)
    payload = (out/'system-tracks.bin').read_bytes()
    fmt = args.fmt
    raw = bytearray(b'\xe5'*fmt.image_bytes)
    slots = fmt.raw_record_map()
    check(len(payload) == 160*fs.RECORD <= fmt.reserved_records*fs.RECORD, 'system track size')
    for i in range(160):
        track, slot = divmod(i, fmt.spt)
        at = track*fmt.raw_track_bytes+slots[slot]*fs.RECORD
        raw[at:at+fs.RECORD] = payload[i*fs.RECORD:(i+1)*fs.RECORD]
    return raw


def exercise(exchange, prompt, banked):
    """Keep a byte-exact comparison from the B0 prompt through the common tests."""
    exchange(b'B0:\r', b' \r\n'+prompt)
    observed = bytearray()

    def expect(keys, reply):
        got = exchange(keys, reply)
        check(got == reply, f'unexpected application output for {keys!r}: {got[-150:]!r}')
        observed.extend(got)

    def run(name, reply):
        observed.extend(exchange(name+b'\r', b'\rB0> '+name+b' \r\n'+reply))

    rows = b''.join(f'\r\n{i:04X} '.encode()+fs.TEST[i:i+16].hex(' ').upper().encode()
                    for i in range(0, len(fs.TEST), 16))
    run(b'dump test.dat', rows+b'\r\n'+prompt)
    run(b'dump b:test.dat', rows+b'\r\n'+prompt)
    run(b'dump a:test.dat', b'\r\nNO INPUT FILE PRESENT ON DISK\r\n'+prompt)
    run(b'dump absent.dat', b'\r\nNO INPUT FILE PRESENT ON DISK\r\n'+prompt)

    cooked = b'Press a key (cooked): '
    direct = b'K\r\nPress a key (direct): '
    edit = b'Q\r\nType a line: '
    run(b'keys', cooked)
    expect(b'\x03', prompt)
    for keys, result in ((b'\x03', b''),
                         (b'hellp\x08o\r', b'hellp\x08 \x08o\r\nYou typed: hello\r\n'),
                         (b'xyz\x15abc\x12\r', b'xyz#\r\nabc#\r\nabc\r\nYou typed: abc\r\n')):
        run(b'keys', cooked)
        expect(b'K', direct)
        expect(b'Q', edit)
        expect(keys, result+prompt)

    run(b'lines', b'Raw: ')
    expect(b'\x03', b'Short: ')
    expect(b'abc\r', b'abc\rFull: ')
    full = (b'ABCDEFGHIJKLMNOPQRSTUVWXYZ'*10)[:255]
    # The first full line is shared. Only Banked can use F7FFh-F8FFh.
    output = exchange(full, full+b'\r'+(b'Full: ' if banked else b'Lines OK\r\n'+prompt))
    check(output.startswith(full+b'\r'), 'full line echo')
    observed.extend(output[:256])
    if banked:
        exchange(full, full+b'\r\rLines OK\r\n'+prompt)
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n'+prompt)
    return digest(observed)
