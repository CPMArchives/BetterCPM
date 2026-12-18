#!/usr/bin/env python3
"""Boot and edit real Banked disks on disposable cpmsim sets. Compare whole images."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import build_banked as build
import check_banked_letters as letters
import check_banked_recovery_console as recovery
import check_banked_reference as reference
from check_banked_calls import ROOT, check, digest

DEFAULT = bytes(range(16))
# Exchange the CCS slices and move the two non-CCS formats to new logical
# drives. An independent hole tests search and selection with a sparse map.
EDIT = b'config /save a=15 c=3 d=2 e=- p=15+80'
CHANGED = bytes([15, 1, 3, 2, 255, *range(5, 15), 0])


def seed(work, args, source, report, split):
    """Give each slice a unique marker. The guest copies record 0 onto record 1."""
    builder = build.Builder(args.workspace, work, args.assembler)
    disks = work / 'disks'
    disks.mkdir()
    for path in source.glob('drive?.dsk'):
        shutil.copyfile(path, disks / path.name)
    formats = report['saved_map']['formats']
    media = [build.fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', formats[c]) for c in build.LETTERS]
    markers = bytes(65 + slot if slot != 255 else 0 for slot in CHANGED)
    spt = bytes(media[slot].spt if slot != 255 else 0 for slot in CHANGED)
    # Retain the fixed-map probe's reset, DMA, ALV, FCB and protection checks.
    probe = letters.FIXTURE.read_text().replace('        CP 36\n', '''        LD B,(HL)
        LD A,(NUMBER)
        LD E,A
        LD D,0
        LD HL,SPT
        ADD HL,DE
        LD A,(HL)
        CP B
''').replace('        LD A,(STEP)\n', '''        LD A,(NUMBER)
        LD E,A
        LD D,0
        LD HL,TABLE
        ADD HL,DE
        LD A,(HL)
        LD HL,SPLIT-64
''')
    app, _ = builder.assemble('changed', 0x100, probe, SPLIT=split,
                              includes={'letters.inc': build.directives(markers) + '\nSPT:\n' + build.directives(spt)})
    changes = {}
    for slot, fmt in enumerate(media):
        builder.write_diskdefs(fmt)
        unit = slot or 15
        path = disks / ('drive' + build.LETTERS[unit].lower() + '.dsk')
        start = fmt.image_bytes if not slot else 0
        image = path.read_bytes()
        part = work / 'slice.dsk'
        part.write_bytes(image[start:start+fmt.image_bytes])

        def copy(*args):
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', *args], cwd=work, check=True)

        if slot == 1:
            (work / 'changed.com').write_bytes(app)
            copy(part, 'changed.com', '31:changed.com')
            copy(args.demo / f"abi{report['abi']}" / f'{split:04X}' / 'driveb.dsk', '0:big.com', 'big.com')
            letters.install_demo(copy, part, 'big.com', work)
        marker = bytes([65+slot])*128
        payload = marker + bytes(range(128))
        (work / 'marker').write_bytes(payload)
        copy(part, 'marker', '31:letter.dat')
        data = part.read_bytes()
        check(len(data) == fmt.image_bytes and data.count(payload) == 1, 'slice layout')
        path.write_bytes(image[:start] + data + image[start+len(data):])
        if slot in CHANGED:
            changes.setdefault(path, []).append((payload, marker*2))
    return changes


class Session:
    def __init__(self, ansi, boot, report, changes, action):
        self.menu = recovery.ANSI_MENU if ansi else recovery.MENU
        self.row = recovery.AnsiConsole.row if ansi else bytes
        self.boot, self.report, self.changes, self.action = boot, report, changes, action

    def exercise(self, exchange):
        row = self.row
        prompt = (row(b'B31> _ ') + row(b'B31> ') if self.menu == recovery.ANSI_MENU
                  else b'\r\nB31> \rB31> _ \rB31> ')

        def line(command, expected):
            result = exchange(command + b'\r', prompt)
            check(row(expected) in result, f'{command}: {result[-330:]!r}')
            return result

        def active(slots):
            listing = line(b'config /show', b'BetterCP/M Banked  Active drives')
            for letter, slot in zip(build.LETTERS, slots):
                desc = 'unassigned'
                if slot != 255:
                    fmt = self.report['saved_map']['formats'][build.LETTERS[slot]]
                    desc = f'{fmt}  unit {slot or 15}  first track {0 if slot else 80}'
                check(row(f'{letter}:  {desc}'.encode()) in listing, 'wrong CONFIG row ' + letter)

        boot = self.boot
        before = boot.read_bytes()
        exchange(b'', recovery.HINT)
        if self.action == 'edit':
            exchange(b'R', self.menu)
            exchange(b'M', prompt)
            active(DEFAULT)
            line(b'stat mem', b'7E00-7EEC    237  Bank 0 drive configuration')
            for bad in (b'a=15', b'p=15+80', b'c=3', b'b=-', b'b=2 c=1'):
                line(b'config /save '+bad, b'Invalid map.')
            for bad in (b'a=0', b'p=15+1', b'c=16', b'c=2 c=2', b'q=2', b'd=', b'c=2x'):
                line(b'config /save '+bad, b'CONFIG /SHOW or CONFIG /MEDIA')
            check(boot.read_bytes() == before, 'rejected edit changed boot media')
            line(b'config /save c=MMI008@2', b'Format mismatch.')
            edit = EDIT
            if 'fdf' in self.report['components']:
                edit = edit.replace(b'c=3 d=2', b'c=mmi008@3 d=mmf055@2')
            line(edit, b'Saved. Drive changes take effect at cold boot.')
            active(DEFAULT)
            line(b'config /save b=-', b'Invalid map.')
            line(b'big', b'62 KiB COM passed')
        elif self.action == 'read':
            exchange(b'R', self.menu)
            check(b'Checks passed' in exchange(b'V', self.menu), 'verify failed')
            exchange(b'B', prompt)
            active(CHANGED)
            volumes = line(b'config /media', b'MMF017@15+80')
            check(row(b'MMF017@4') in volumes, 'detached volume not listed')
            line(b'dir e:', b'INVALID DRIVE')
            line(b'dir /whereis letter.dat', b'15 MATCHES')
            expected = {p: p.read_bytes() for p in boot.parent.glob('drive?.dsk')}
            for p, edits in self.changes.items():
                for old, new in edits:
                    check(expected[p].count(old) == 1, 'missing original record')
                    expected[p] = expected[p].replace(old, new)
            line(b'changed', b'Drive map passed')
            line(b'big', b'62 KiB COM passed')
            active(CHANGED)
            for p, data in expected.items():
                check(p.read_bytes() == data, 'unexpected disk change ' + p.name)
            exchange(b'cold\r', recovery.HINT)
            exchange(b'\r', prompt)
            active(CHANGED)
            check(boot.read_bytes() == before, 'warm or cold return changed saved map')
        elif self.action == 'dependency':
            exchange(b'R', self.menu)
            check(b'FDF unavailable' in exchange(b'V', self.menu), 'silent provider failure')
            exchange(b'B', prompt)
            slots = bytes(255 if slot in (2, 14) else slot for slot in CHANGED)
            active(slots)
            line(b'dir d:', b'INVALID DRIVE')
            line(b'dir c:', b'LETTER')
            line(b'stat log', b'FDF unavailable')
            line(b'config /save', b'Save refused.')
            line(b'big', b'62 KiB COM passed')
        else:
            check(b'Saved drive map' in exchange(b'\r', self.menu), 'bad map accepted')
            check(b'Saved drive map' in exchange(b'V', self.menu), 'verify accepted bad map')
            check(b'Using installed drive defaults' in exchange(b'M', prompt), 'no fallback')
            active(DEFAULT)
            check(boot.read_bytes() == before, 'minimal boot rewrote bad map')
            line(b'config /save', b'Saved.')
            exchange(b'cold\r', recovery.HINT)
            exchange(b'\r', prompt)
            active(DEFAULT)
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def trial(args, work, variant, kind, abi, split):
    source = args.images / variant / kind / f'abi{abi}' / f'{split:04X}'
    report = json.loads((source / 'map.json').read_text())
    check(report['bound'] == 0xfcff and report['common'] == 0xf900, 'common RAM grew')
    check(report['recovery']['variant'] == variant and report['abi'] == abi and report['split'] == split,
          'wrong saved profile')
    check(('fdf' in report['components']) == (kind == 'mixed'), 'wrong media plan')
    changes = seed(work, args, source, report, split)
    boot = work / 'disks/drivea.dsk'
    initial = boot.read_bytes()
    check(digest(initial) == report['boot_sha256'], 'boot mismatch')
    start = report['saved_map']['record'] * 128
    trace = {}

    def run(name):
        session = Session(variant == 'ansi', boot, report, changes, name)
        _, trace[name], _, _ = reference.console.run_console(work, args, split, name, scenario=session)

    run('edit')
    record = build.saved_record(bytes.fromhex(report['map_id']), CHANGED)
    check(boot.read_bytes() == initial[:start]+record+initial[start+128:], 'bad save or collateral writes')
    run('read')
    # Exercise semantic rejection independently of the CRC check.
    for name, offset, value in [('tag', 0, initial[start] ^ 1), ('duplicate', 16, 15),
                                ('system', 17, 255), ('range', 18, 16), ('padding', 32, 1),
                                ('crc', 127, initial[start+127] ^ 1)]:
        damaged = bytearray(initial)
        damaged[start+offset] = value
        if name != 'crc':
            struct.pack_into('<H', damaged, start+126, build.crc(damaged[start:start+126]))
        boot.write_bytes(damaged)
        run(name)
        check(boot.read_bytes() == initial, 'repair did not restore original boot image')
    if 'fdf' in report['components']:
        damaged = bytearray(initial)
        damaged[start:start+128] = record
        damaged[report['components']['fdf']['offset']] ^= 1
        boot.write_bytes(damaged)
        run('dependency')
        check(boot.read_bytes() == damaged, 'failed provider changed boot disk')
    return dict(boot=digest(initial), saved=digest(record), traces=trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    for key in ('images', 'demo', 'simulator'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, path in vars(args).items():
        setattr(args, key, Path(path).resolve())
    profiles = {}
    for variant in build.RECOVERY_VARIANTS:
        for kind in ('ccs', 'mixed'):
            for abi in (1, 2):
                for split in (0x8000, 0xc000):
                    key = f'{variant}/{kind}/abi{abi}/{split:04X}'
                    with tempfile.TemporaryDirectory() as folder:
                        profiles[key] = trial(args, Path(folder), variant, kind, abi, split)
    sources = {name: digest((ROOT / name).read_bytes()) for name in (
        'tools/build_banked.py', 'tools/check_banked_saved.py', 'tools/fixtures/banked-letters.mac',
        'src/banked/saved-map.mac', 'src/banked/config-save.inc', 'src/banked/config-show.mac',
        'src/banked/drive-query.mac', 'src/banked/public-bdos.mac', 'src/banked/recovery.mac',
        'src/banked/ccs-slice.inc', 'src/banked/startup-report.inc', 'src/banked/fdf-check.mac',
        'src/platform/z80pack/disk.mac', 'src/rsx/fdf.mac', 'metadata/DISK.FDF')}
    print(json.dumps(dict(sources=sources, profiles=profiles), indent=2))


if __name__ == '__main__':
    main()
