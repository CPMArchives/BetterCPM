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
DIR_SHA256 = 'a5be1cc0e714dce3ca29db4e29254c131b3fe2b6715b16d763f8f4e8a9296ea5'
SOURCES = [Path(__file__).resolve(), DATA/'keys.mac', DATA/'lines.mac', DATA/'scan.mac',
           DUMP/'DUMP.COM', DUMP/'provenance.json', ROOT/'tools/build_checked_package.py',
           ROOT/'tools/build_rcp_transients.py']


def directory_program(work):
    # Take the actual Standard transient, including its normal CCP wrapper.
    # Pad only the final 128-byte logical record.
    program = (work/'standard/build/utilities/DIR.COM').read_bytes()
    check(digest(program) == DIR_SHA256,
          'review changed Standard DIR.COM')
    return program.ljust((len(program)+127)//128*128, b'\0')


def scan_program(work, args, extra):
    # Freeze the allocation and directory positions before embedding the
    # four expected records in the last 512 bytes of the diagnostic file.
    source = fs.equates(DPB=0xf9af, ALV=0xfa8e)+(DATA/'scan.mac').read_text()
    code, _ = assemble(work, args.assembler, 'scan', source, 256)
    check(len(code) <= 1024, 'SCAN overlaps expected records')
    slot = (14, b'SCAN    COM', 27)
    fmt = args.fmt
    _, image = fs.media(work, fmt, b'', 'missing', None, extra=extra+[(*slot, bytes(1536))])
    records = bytearray()
    for i in range(4):
        track, logical = divmod(fmt.reserved_records+i, fmt.spt)
        off = track*fmt.raw_track_bytes+fmt.raw_record_map()[logical]*fs.RECORD
        records.extend(image[off:off+fs.RECORD])
    check(records[14*32+1:14*32+12] == slot[1], 'SCAN directory position')
    return (*slot, code.ljust(1024, b'\0')+records)


def programs(work, args, diagnostic):
    def client(name):
        code, _ = assemble(work, args.assembler, name, (DATA/(name+'.mac')).read_text(), 256)
        return code.ljust((len(code)+127)//128*128, b'\0')

    original = (DUMP/'DUMP.COM').read_bytes()
    hashes = json.loads((DUMP/'provenance.json').read_text())['sha256']
    check(digest(original) == hashes['DUMP.COM'], 'DRI reference changed')
    files = [(9, b'DUMP    COM', 9, original), (11, b'KEYS    COM', 11, client('keys')),
             (13, b'DIR     COM', 15, directory_program(work))]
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


def listing(diagnostic):
    if diagnostic:
        return (b'\r\nB0:\r\n'
                b'BIG      COM  62K : DIR      COM  12K : DUMP     COM   2K : EXIT     COM   2K\r\n'
                b'HELLO    COM   2K : KEYS     COM   2K : LINES    COM   2K : SCAN     COM   2K\r\n'
                b'TEST     DAT   2K : XL       COM  64K\r\n'
                b'---- 10 FILES, 152K TOTAL, 178K FREE ----\r\n')
    return (b'\r\nB0:\r\n'
            b'BIG      COM  62K : COPY     COM  16K : DIR      COM  12K : DUMP     COM   2K\r\n'
            b'EXIT     COM   2K : HELLO    COM   2K : KEYS     COM   2K : MOVE     COM   8K\r\n'
            b'STAT     COM  10K : TEST     DAT   2K : XL       COM  64K\r\n'
            b'---- 11 FILES, 182K TOTAL, 148K FREE ----\r\n')


def dump_rows(data):
    return b''.join(f'\r\n{i:04X} '.encode()+data[i:i+16].hex(' ').upper().encode()
                    for i in range(0, len(data), 16))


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

    run(b'scan', b'Search OK\r\n'+prompt)
    run(b'dir', listing(True)+prompt)
    run(b'dir *.dat', b'\r\nB0:\r\nTEST     DAT  2K\r\n'
                      b'---- 1 FILE, 2K TOTAL, 178K FREE ----\r\n'+prompt)
    run(b'dir b0:d???.com', b'\r\nB0:\r\nDIR      COM  12K : DUMP     COM   2K\r\n'
                            b'---- 2 FILES, 14K TOTAL, 178K FREE ----\r\n'+prompt)
    run(b'dir *.zzz', b'\r\nB0: NO FILE\r\n---- 178K FREE ----\r\n'+prompt)
    run(b'dir b31:', b'\r\nB31: NO FILE\r\n---- 178K FREE ----\r\n'+prompt)

    rows = dump_rows(fs.TEST)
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
