#!/usr/bin/env python3
"""Stage 5C native one-, four- and sixteen-drive cpmsim qualification."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import build_banked as build
import check_banked_native as native
import check_banked_recovery_console as recovery
import check_banked_reference as reference
from check_banked_calls import ROOT, check, digest

FIXTURE = ROOT / 'tools/fixtures/banked-letters.mac'
LETTERS = 'ABCDEFGHIJKLMNOP'


class Session:
    def __init__(self, variant, letters):
        self.ansi = variant == 'ansi'
        self.letters = letters

    def exercise(self, exchange):
        row = recovery.AnsiConsole.row if self.ansi else bytes

        def prompt(label=b'B31'):
            mark = label + b'> '
            if self.ansi:
                return row(mark+b'_ ') + row(mark)
            return b'\r\n'+mark+b'\r'+mark+b'_ \r'+mark

        def line(keys, expected, *where):
            reply = exchange(keys+b'\r', prompt(*where))
            check(row(expected) in reply, f'{keys!r}: {reply[-320:]!r}')
            return reply

        exchange(b'', recovery.HINT)
        menu = recovery.ANSI_MENU if self.ansi else recovery.MENU
        exchange(b'R', menu)
        check(b'Checks passed' in exchange(b'V', menu), 'raw verification failed')
        exchange(b'M', prompt())
        line(b'stat mem', b'5000-55FF   1536  Bank 0 drive tables')
        exchange(b'public\r', row(b'LCP?'))
        reply = exchange(b'K', prompt())
        check(row(b'Public calls passed') in reply, f'public: {reply[-320:]!r}')
        line(b'queries', b'Drive queries passed')
        line(b'letters', b'Drive map passed')
        report = line(b'config /show', b'BetterCP/M Banked  Active drives (read only)')
        for index, letter in enumerate(LETTERS):
            desc = (f'MMF017  unit {index or 15}  first track {0 if index else 80}'
                    if letter in self.letters else 'unassigned')
            check(row(f'{letter}:  {desc}'.encode()) in report, f'wrong CONFIG row for {letter}')
        line(b'config /save', b'Use CONFIG /SHOW. This build is read only.')
        results = line(b'dir /whereis letter.dat', b'B31:LETTER.DAT')
        summary = f"{len(self.letters)} MATCH" + ('ES' if len(self.letters) != 1 else '')
        check(row(summary.encode()) in results and row(b'Search incomplete.') not in results,
              'partial global scan')
        for letter in LETTERS:
            hit = row(f'{letter}31:LETTER.DAT'.encode())
            check(results.count(hit) == int(letter in self.letters), f'WHEREIS scope {letter}')
        if 'P' in self.letters:
            line(b'dir /whereis p0:same.dat', b'P0:SAME.DAT')
        else:
            line(b'dir /whereis p0:same.dat', b'DIR: P: unavailable.')
        if not self.ansi:
            line(b'dir p:', b'LETTER' if 'P' in self.letters else b'INVALID DRIVE')
            line(b'dir b0:', b'DIR')
            if 'P' in self.letters:
                exchange(b'p:\r', prompt(b'P31'))
                line(b'dir', b'LETTER', b'P31')
                exchange(b'b31:\r', prompt())
        exchange(b'cold\r', recovery.HINT)
        exchange(b'R', menu)
        exchange(b'M', prompt())
        if 'P' in self.letters:
            updated = b'Named directories updated (not saved).'
            line(b'ndr tools p0:', updated)
            line(b'ndr work p31:', updated)
            line(b'path tools: b0:', b'PATH: P0:[TOOLS] | B0:')
            line(b'probe', b'Default file B')
            exchange(b'work:\r', prompt(b'P31 [WORK]'))
            line(b'probe', b'Default file P', b'P31 [WORK]')
            exchange(b'tools:\r', prompt(b'P0 [TOOLS]'))
            line(b'probe', b'Default file p', b'P0 [TOOLS]')
            exchange(b'b31:\r', prompt())
        line(b'big', b'62 KiB COM passed')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def install_demo(copy, disk, name, work):
    # Module images already ship these clients. Require byte identity.
    entries = subprocess.check_output(['cpmls', '-T', 'raw', '-f', 'banked', disk, '0:'+name],
                                      cwd=work, text=True)
    if name in entries.lower().split():
        copy(disk, '0:'+name, 'installed.com')
        check((work/'installed.com').read_bytes() == (work/name).read_bytes(), name+' drift')
        (work/'installed.com').unlink()
    else:
        copy(disk, name, '0:'+name)


def seed(builder, image, letter, letters, demo, split, bios, devices):
    """Seed one CCS slice separately. Locate its sole allowed changed record."""
    work = builder.work
    disk = work / 'slice.dsk'
    disk.write_bytes(image)

    def copy(*operands):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', *operands], cwd=work, check=True)

    def put(name, contents):
        (work / 'seed').write_bytes(contents)
        copy(disk, 'seed', name)

    if letter == 'B':
        table = bytes(ord(c) if c in letters else 0 for c in LETTERS)
        probe, _ = builder.assemble('letters', 0x100, FIXTURE.read_text(),
                                    SPLIT=split, includes={'letters.inc': build.directives(table)})
        put('31:letters.com', probe)
        replies = bytearray()
        for index, drive in enumerate(LETTERS):
            unit = index or 15
            logical = (builder.format.binding(unit) + bytes([0 if index else 80, 0])
                       if drive in letters else b'\xff' + bytes(65))
            active = index and (drive in letters or (index == 15 and 'A' in letters))
            physical = bytes([5, 40, 2, 0, 0, 0]) if active else bytes(6)
            for content in (logical, physical):
                replies.extend((bytes([index]) + content).ljust(80, b'Z'))
        code = FIXTURE.with_name('banked-queries.mac').read_text()
        put('31:queries.com', builder.assemble('queries', 0x100, code, SPLIT=split,
            includes={'replies.inc': build.directives(replies)})[0])
        public = FIXTURE.with_name('banked-public.mac').read_text()
        put('31:public.com', builder.assemble('public', 0x100, public, BIOS=bios, SPLIT=split,
                                              LISTOFF=0x81 if devices else 1, DEFAULT=0 if 'A' in letters else 1)[0])
        put('31:cold.com', build.jump(bios))
        for name in ('big.com', 'path.com', 'ndr.com'):
            copy(demo, '0:'+name, name)
            install_demo(copy, disk, name, work)
    if letter == 'P':
        put('0:probe.com', builder.assemble('probe', 0x100, native.PROBE)[0])
        put('0:same.dat', b'p'*128)
    if letter in 'BP':
        put('31:same.dat', letter.encode()*128)
    marker = letter.encode()*128
    payload = marker + bytes(range(128))
    put('31:letter.dat', payload)
    before = disk.read_bytes()
    check(before.count(payload) == 1 and len(before) == len(image), 'marker layout')
    after = before.replace(payload, marker*2)
    if letter == 'B':
        # The first 256-byte physical sector is outside the filesystem.
        before = bytes(range(128)) + before[128:]
        after = before[:128] + bytes(range(255, 127, -1)) + after[256:]
    return before, after


def trial(args, work, variant, letters, abi, split):
    tail = Path(f'abi{abi}') / f'{split:04X}'
    source = args.images / variant / letters / tail
    report = json.loads((source / 'map.json').read_text())
    parts = report['components']
    drives = report['storage']['drives']
    boot = (source / 'drivea.dsk').read_bytes()
    check(digest(boot) == report['boot_sha256'] and report['abi'] == abi and report['split'] == split
          and report['recovery']['variant'] == variant and set(drives) == set(letters), 'profile')
    check(report['common'] == 0xf900 and report['bound'] == 0xfcff, 'common RAM changed')
    for name, part in parts.items():
        offset = part['offset']
        check(digest(boot[offset:offset+part['size']]) == part['sha256'], 'component ' + name)
    selectors = parts['selectors']['offset']
    check(boot[selectors:selectors+16] == bytes(i if c in letters else 255 for i, c in enumerate(LETTERS)),
          'selector map')
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.write_diskdefs()
    size = builder.format.image_bytes
    disks = work / 'disks'
    disks.mkdir()
    expected = {}
    for disk in source.glob('drive?.dsk'):
        shutil.copyfile(disk, disks / disk.name)
        expected[disk.name] = bytearray(disk.read_bytes())
    for letter in letters:
        unit = 15 if letter == 'A' else LETTERS.index(letter)
        base = size if letter == 'A' else 0
        name = 'drive' + LETTERS[unit].lower() + '.dsk'
        drive = drives[letter]
        check(drive['unit'] == unit and drive['first_track'] == (80 if base else 0), 'wrong slice')
        image = (source / name).read_bytes()[base:base+size]
        check(len(image) == size and digest(image) == drive['sha256'], 'volume hash')
        before, after = seed(builder, image, letter, letters, args.demo / tail / 'driveb.dsk',
                             split, report['symbols']['gates']['BIOS'], 'character-devices' in parts)
        with (disks / name).open('r+b') as stream:
            stream.seek(base)
            stream.write(before)
        expected[name][base:base+size] = after
    _, trace, _, _ = reference.console.run_console(work, args, split, letters, scenario=Session(variant, letters))
    for name, contents in expected.items():
        check((disks / name).read_bytes() == contents, 'unexpected changes on ' + name)
    return dict(boot=digest(boot), trace=trace, result=digest(b''.join(expected[n] for n in sorted(expected))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    for name in ('images', 'demo', 'simulator'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    control = reference.receipt('reference-build')
    for name in ('assembler', 'simulator'):
        path = Path(getattr(args, name)).resolve()
        setattr(args, name, path)
        check(digest(path.read_bytes()) == control[name+'_sha256'], name+' drift')
    args.demo = args.demo.resolve()
    profiles = {}
    for variant in build.RECOVERY_VARIANTS:
        for letters in (LETTERS, 'BDFP', 'B'):
            for abi in (1, 2):
                for split in (0x8000, 0xc000):
                    key = f'{variant}/{letters}/abi{abi}/{split:04X}'
                    with tempfile.TemporaryDirectory() as folder:
                        profiles[key] = trial(args, Path(folder), variant, letters, abi, split)
    sources = {name: digest((ROOT / name).read_bytes()) for name in (
        'tools/build_banked.py', 'tools/check_banked_letters.py', 'tools/fixtures/banked-letters.mac',
        'src/banked/drive-query.mac', 'src/banked/query-id.inc', 'src/banked/config-show.mac',
        'src/banked/dir-domain.inc', 'tools/fixtures/banked-queries.mac',
        'src/utilities/dir-whereis.inc', 'src/utilities/common/eraraw.inc',
        'tools/fixtures/banked-public.mac', 'tools/build_rcp_transients.py',
        'src/banked/public-bdos.mac', 'src/banked/public-bios.mac', 'src/banked/rawio.mac',
        'src/banked/files.mac', 'src/banked/system.mac', 'src/banked/launch.mac', 'src/banked/recovery-warm.mac',
        'tools/check_banked_native.py', 'src/banked/ccs-slice.inc', 'src/banked/drive-mask.inc',
        'src/platform/z80pack/disk.mac', 'src/bdos/unified.mac', 'src/banked/bios.mac')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
