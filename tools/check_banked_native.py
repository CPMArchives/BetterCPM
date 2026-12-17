#!/usr/bin/env python3
"""Stage 5C interactive native-drive tests on disposable cpmsim disk sets."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import build_banked as build
import check_banked_mapper as mapper
import check_banked_recovery_console as recovery
import check_banked_reference as reference
import install_banked as installer
from check_banked_calls import check, digest

FIXTURE = Path(__file__).parent / 'fixtures/banked-native.mac'

# The executable's location must not change an unqualified file open.
PROBE = """        ASEG
        ORG 0100H
        LD DE,FCB
        LD C,15
        CALL 5
        CP 4
        JP NC,0
        LD DE,FCB
        LD C,20
        CALL 5
        OR A
        JP NZ,0
        LD A,(0080H)
        LD (MARK),A
        LD DE,TEXT
        LD C,9
        CALL 5
        JP 0
TEXT:   DB 'Default file '
MARK:   DB '?',13,10,'$'
FCB:    DB 0,'SAME    DAT'
        DS 24,0
        END
"""


class Session:
    def __init__(self, ansi, dual):
        self.ansi, self.dual = ansi, dual

    def exercise(self, exchange):
        row = recovery.AnsiConsole.row if self.ansi else bytes

        def prompt(drive=b'B', user=31):
            mark = drive + str(user).encode() + b'> '
            if self.ansi:
                return row(mark + b'_ ') + row(mark)
            return reference.console.prompt(user).replace(b'B', drive)

        def line(command, expected, drive=b'B', user=31):
            reply = exchange(command + b'\r', prompt(drive, user))
            if expected:
                check(row(expected) in reply, f'{command!r}: {reply[-320:]!r}')

        exchange(b'', recovery.HINT)
        exchange(b'R', recovery.ANSI_MENU if self.ansi else recovery.MENU)
        reply = exchange(b'M', prompt())
        check(b'Startup skipped' in reply and recovery.STACK in reply, 'minimal recovery')
        line(b'stat mem', b'4510-45FF    240  Bank 0 drive tables')
        if self.dual:
            exchange(b'dual\r', row(b'Line> '))
            reply = exchange(b'x'*254 + b'z', prompt())
            check(row(b'Two drives passed') in reply, f'alternating I/O: {reply[-320:]!r}')
            line(b'path c0: b0:', b'PATH: C0: | B0:')
            line(b'probe', b'Default file B')
            line(b'c:', None, b'C')
            line(b'probe', b'Default file C', b'C')
            line(b'c0:', None, b'C', 0)
            line(b'probe', b'Default file c', b'C', 0)
            line(b'b0:', None, b'B', 0)
            line(b'c0:probe', b'Default file b', b'B', 0)
            line(b'b31:', None)
        line(b'big', b'62 KiB COM passed')
        line(b'xl', b'FILE WILL NOT FIT')
        line(b'big', b'62 KiB COM passed')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def after_submit(data):
    # CCS reserves six 4608-byte tracks. The minimal disk has five
    # directory entries. Block 11 starts on track 10 in raw slot 11.
    expected = bytearray(data)
    entry = 6*4608 + 5*32
    record = 10*4608 + 11*256
    check(expected[entry:entry+32] == b'\xe5'*32 and expected[record:record+128] == b'\xe5'*128,
          'CCS seed placement changed')
    expected[entry:entry+32] = b'\xe5$$$     SUB\0\0\0\1\x0b'.ljust(32, b'\0')
    expected[record:record+128] = b'\x07B0:INFO\0$'.ljust(128, b'\x1a')
    return expected


def exercise(args, work, variant, choice, abi, split):
    tail = Path(f'abi{abi}') / f'{split:04X}'
    source = args.images / variant / choice / tail
    report = json.loads((source / 'map.json').read_text())
    boot = (source / 'drivea.dsk').read_bytes()
    dual = choice != 'b-only'
    drives = report['storage']['drives']
    check(report['split'] == split and report['abi'] == abi and report['recovery']['variant'] == variant
          and digest(boot) == report['boot_sha256'] and report['assembler_sha256'] == digest(args.assembler.read_bytes()),
          'wrong build')
    check(set(drives) == (set('BC') if dual else {'B'}) and report['bound'] == 0xfcff
          and report['common'] == 0xf900, 'drive count changed common memory')
    parts = report['components']
    for key, part in parts.items():
        start = part['offset']
        check(digest(boot[start:start+part['size']]) == part['sha256'], 'damaged ' + key)
    check(parts['native']['address'] == 0x4510 and parts['native']['size'] == 240, 'private table layout')
    offset = parts['native']['offset'] + 224
    check(boot[offset:offset+16] == bytes([255, 0, 1 if dual else 255] + [255]*13), 'selectors')
    disks = work / 'disks'
    disks.mkdir()
    raw = disks / 'drivea.dsk'
    raw.write_bytes(boot)
    for disk in source.glob('drive[bc].dsk'):
        shutil.copyfile(disk, disks / disk.name)
    _, startup, _, _ = reference.console.run_console(work, args, split, choice,
                                                     scenario=mapper.Submit(variant == 'ansi'))
    check(raw.read_bytes() == boot and
          (disks / 'driveb.dsk').read_bytes() == after_submit((source / 'driveb.dsk').read_bytes()),
          'unexpected startup writes')
    if dual:
        check((disks / 'drivec.dsk').read_bytes() == (source / 'drivec.dsk').read_bytes(),
              'startup changed C:')
    for disk in disks.glob('drive[bc].dsk'):
        disk.unlink()
    try:
        installer.select(boot, report, 3)
    except ValueError as exc:
        check('fixed native' in str(exc), 'unexpected installer refusal')
    else:
        raise AssertionError('pair installer accepted fixed native media')
    failures = {}
    wrong = bytearray(boot)
    wrong[installer.OFFSET:installer.OFFSET+128] = installer.record(bytes.fromhex(report['map_id']), abi, 2)
    damaged = {'Installation': wrong}
    if choice == 'MMF055':
        missing = bytearray(boot)
        start = installer.FDF_RECORD*128
        missing[start:start+installer.FDF_LENGTH] = bytes(installer.FDF_LENGTH)
        damaged['Required FDF'] = missing
    for reason, image in damaged.items():
        raw.write_bytes(image)
        refused = mapper.Refused(variant == 'ansi', reason.encode())
        _, failures[reason], _, _ = reference.console.run_console(work, args, split, choice, scenario=refused)
        check(raw.read_bytes() == image, 'recovery changed boot media')
    raw.write_bytes(boot)
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.write_diskdefs()

    def copy(*operands):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', *operands], cwd=work, check=True)

    for name in ('big.com', 'xl.com', 'path.com'):
        copy(args.demo / tail / 'driveb.dsk', '0:'+name, name)
    oracle = {}
    for letter in drives:
        key = 'MMF017' if letter == 'B' else choice
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key)
        builder.write_diskdefs(fmt)
        disk = disks / f'drive{letter.lower()}.dsk'
        shutil.copyfile(source / disk.name, disk)
        expected = report['data_sha256'] if letter == 'B' else drives[letter]['sha256']
        check(digest(disk.read_bytes()) == expected and disk.stat().st_size == fmt.image_bytes, 'data disk')
        if letter == 'B':
            copy(disk, 'path.com', '0:path.com')
            if dual:
                c = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', choice)
                builder.assemble('dual', 0x100, FIXTURE.read_text(), CSPT=c.spt)
                copy(disk, 'dual.bin', '31:dual.com')
        else:
            builder.assemble('probe', 0x100, PROBE)
            copy(disk, 'probe.bin', '0:probe.com')
        if letter == 'C' or not dual:
            for name in ('big.com', 'xl.com'):
                copy(disk, name, '0:'+name)
        if dual:
            for user, marker in ((0, letter.lower()), (31, letter)):
                seed = marker.encode()*128 + (marker+'1').encode()*64 + (marker+'2').encode()*64
                (work / 'seed').write_bytes(seed)
                copy(disk, 'seed', f'{user}:same.dat')
            data = disk.read_bytes()
            old = (letter+'1').encode()*64
            check(data.count(old) == 1, 'ambiguous target record')
            oracle[letter] = data.replace(old, (b'C' if letter == 'B' else b'B')*128)
        else:
            oracle[letter] = disk.read_bytes()
    _, trace, _, _ = reference.console.run_console(work, args, split, choice,
                                                   scenario=Session(variant == 'ansi', dual))
    check((disks / 'drivea.dsk').read_bytes() == boot, 'raw boot disk changed')
    for letter, expected in oracle.items():
        actual = (disks / f'drive{letter.lower()}.dsk').read_bytes()
        check(actual == expected, 'unexpected write on ' + letter)
    return dict(boot=digest(boot), startup=startup, trace=trace, failures=failures,
                disks={k: digest(v) for k, v in oracle.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--demo', type=Path, required=True)
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    control = reference.receipt('reference-build')
    for name in ('assembler', 'simulator'):
        path = Path(getattr(args, name)).resolve()
        setattr(args, name, path)
        check(digest(path.read_bytes()) == control[name + '_sha256'], name + ' drift')
    args.demo = args.demo.resolve()
    profiles = {}
    for variant in build.RECOVERY_VARIANTS:
        for choice in build.NATIVE_PROFILES:
            for abi in (1, 2):
                for split in (0x8000, 0xc000):
                    with tempfile.TemporaryDirectory() as folder:
                        key = f'{variant}/{choice}/abi{abi}/{split:04X}'
                        profiles[key] = exercise(args, Path(folder), variant, choice, abi, split)
    sources = {name: digest((build.ROOT / name).read_bytes()) for name in (
        'tools/build_banked.py', 'tools/check_banked_native.py', 'tools/fixtures/banked-native.mac',
        'src/banked/gates.mac', 'src/banked/bios.mac', 'src/banked/files.mac', 'src/banked/system.mac',
        'src/banked/console.mac', 'src/banked/install.mac', 'src/banked/fdf-check.mac',
        'src/platform/z80pack/disk.mac', 'src/ccp/ccp.mac', 'src/bdos/unified.mac', 'metadata/DISK.FDF',
        'tools/install_banked.py', 'tools/check_banked_mapper.py', 'tools/check_banked_recovery_console.py')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
