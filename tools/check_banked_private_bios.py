#!/usr/bin/env python3
"""Trace the private BIOS without modifying RC2 media code or BIOSTEST."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_banked_integration as test
import check_banked_rc1_compat as controlled
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from check_banked_stage7_capacity import Probe, seed
from check_banked_stage7_install import check_startup


def run(work, simulator, image):
    work.mkdir()
    disks = work/'disks'
    shutil.copytree(image, disks)
    report = json.loads((disks/'map.json').read_text())
    split = report['split']
    source = (test.FIXTURES/'banked-private-bios.mac').read_text()
    binary, _ = assemble(work, 'z80asm', 'private', f'SPLIT EQU {split}\n'+source, 256)
    (work/'private.com').write_bytes(binary)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    b, e = disks/'driveb.dsk', disks/'drivee.dsk'
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', b, 'private.com', '31:PRIVATE.COM'],
                   cwd=work, check=True)
    before = {p: p.read_bytes() for p in disks.glob('drive?.dsk')}
    check(len(before) == 16 and before[e] == b'\xe5'*368640, 'blank E required')
    scenario = Probe(report['recovery']['variant'] == 'ansi', b'private\r', b'64 private records verified')
    _, trace, _, _ = test.console.run_console(work, argparse.Namespace(simulator=simulator),
                                              split, 'private', scenario=scenario)
    check_startup(before.pop(b), b.read_bytes())
    before.pop(e)
    for path, original in before.items():
        check(path.read_bytes() == original, path.name+' changed')
    data = b''.join(bytes(range(i, i+128)) for i in range(1, 65))
    expected = seed(False, {'PRIVATE.DAT': data})
    check(e.read_bytes() == expected, 'physical E layout mismatch')
    return dict(probe=digest(binary), console=trace, disk=digest(expected),
                boot=report['boot_sha256'])


def transfers(path):
    """Pair calls and returns, retaining only transactions on scratch E."""
    calls = iter(path.read_text().splitlines())
    drive = None
    setup = []
    for line in calls:
        call, slot, bc, de, before = line.split()
        ret, end, a, hl, after = next(calls, '').split()
        check((call, ret, slot) == ('c', 'r', end), 'unpaired call')
        slot, bc, de, before, a, hl, after = map(int, (slot, bc, de, before, a, hl, after))
        if slot == 9:
            check(not setup, 'incomplete setup at selection')
            drive = bc & 255
            if drive == 4:
                check(hl == 0x5000+4*80, 'wrong E DPH')
            continue
        if drive != 4:
            continue
        setup.append((slot, bc, de, hl))
        if slot in (13, 14):
            check([x[0] for x in setup] == [10, 16, 11, 12, slot] and a == 0,
                  '0449 missing or failed positioning/transfer')
            track, translation, sector, dma, _ = setup
            check(translation[2] == 0 and translation[1] == translation[3] == sector[1],
                  '0454 SECTRAN input, return or SETSEC mismatch')
            yield (slot, track[1], sector[1], dma[1], bc & 255 if slot == 14 else None,
                   before if slot == 14 else after)
            setup = []
    check(not setup, 'unfinished transfer')


def verify(path, image, suite=False):
    report = json.loads((image/'map.json').read_text())
    # The DPH directory pointer is separate from the file adapter's 36-byte FCB.
    native = report['components']['native']
    start = native['offset']+0x5000+4*80+8-native['address']
    directory = int.from_bytes((image/'drivea.dsk').read_bytes()[start:start+2], 'little')
    data = report['symbols']['bdos']['FCB']+36
    check(directory >= report['common'] and data+128 <= 0x4900, 'DMA layout')
    stream = list(transfers(path))
    reads, writes, types = [], [], [0, 0, 0]
    for slot, track, sector, dma, hint, tag in stream:
        check(6 <= track < 80 and sector < 36, '0453 invalid OFF or sector')
        record = (track-6)*36+sector
        check(dma == (directory if record < 16 else data), '0456 DMA mismatch')
        if slot == 14:
            expected = 1 if record < 16 else (2 if record % 16 == 0 else 0)
            check(hint == expected, '0458 wrong WRITE type')
            types[hint] += 1
        if record < 16:
            continue
        (reads if slot == 13 else writes).append((record, tag))
    check(all(types), 'missing write type')
    if suite:
        # Each selected scratch case runs the common controlled procedure.
        check(writes == [(n, 66) for n in (16, 16, 17, 18)]*13, 'BIOSTEST write sequence')
    else:
        # One 2 KiB directory block. Records 16..79 span tracks 6, 7 and 8.
        expected = [(15+i, i) for i in range(1, 65)]
        check(writes == reads == expected, '0453/0456 data position or tag mismatch')
        check(types == [60, 6, 4], 'unexpected WRITE counts')
    return dict(events=len(stream), data_reads=len(reads), data_writes=len(writes),
                write_types=types, directory_dma=directory, file_dma=data,
                trace_sha256=digest(path.read_bytes()))


def negative_controls(path, image):
    """Alter copies of captured events, never the guest or its media."""
    original = path.read_text().splitlines()
    drive = None
    for end, line in enumerate(original):
        op, slot, bc, _, _ = line.split()
        if op == 'c' and slot == '9':
            drive = int(bc) & 255
        if drive == 4 and op == 'c' and slot == '14' and int(bc) & 255 == 2:
            break
    else:
        raise ValueError('missing first data write')
    # Each of the four setup calls occupies two lines including its return.
    cases = {'0449': (-8, None, None), '0453': (-8, 2, 5), '0454': (-4, 2, 17),
             '0456': (-2, 2, 0), '0458': (0, 2, 0)}
    failures = {}
    for number, (delta, field, replacement) in cases.items():
        lines = original.copy()
        index = end+delta
        if field is None:
            del lines[index:index+2]
        else:
            row = lines[index].split()
            row[field] = str(replacement)
            lines[index] = ' '.join(row)
        altered = path.with_name(number+'.trace')
        altered.write_text('\n'.join(lines)+'\n')
        try:
            verify(altered, image)
        except ValueError as exc:
            check(str(exc).startswith(number), 'wrong failure for '+number)
            failures[number] = str(exc)
        else:
            raise ValueError('accepted corrupt trace for '+number)
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'ccs', 'suite', 'workspace', 'simulator'):
        parser.add_argument('--'+key, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    args.assembler = shutil.which('z80asm')
    args.rc2 = True
    runtime = args.simulator
    receipts = ROOT/'docs/engineering/evidence/2.0-stage7/rc2'
    approved = json.loads((receipts/'install.json').read_text())['profiles']
    reference = json.loads((receipts/'context.json').read_text())
    check(digest(runtime.read_bytes()) == reference['simulator'], 'runtime drift')
    results = dict(profiles={}, independent={})
    with tempfile.TemporaryDirectory() as tmp:
        hook = (test.FIXTURES/'banked-private-bios.h').read_text()
        _, observer, meta = test.simulators(Path(tmp), runtime.parent.parent, hook)
        results['observer'] = meta
        for key in sorted(expected_profiles()):
            image = args.images/key
            for name, sha in approved[key]['files'].items():
                check(digest((image/name).read_bytes()) == sha, 'RC2 image drift')
            with tempfile.TemporaryDirectory() as work:
                base = run(Path(work)/'plain', runtime, image)
                watched = Path(work)/'watched'
                check(run(watched, observer, image) == base, 'observer changed result')
                results['profiles'][key] = dict(base, **verify(watched/'private.trace', image))
                if key == 'basic/abi2/8000':
                    results['rejected_controls'] = negative_controls(watched/'private.trace', image)
        for split in ('8000', 'C000'):
            image = args.ccs/'basic'/controlled.suite.build.LETTERS/'abi2'/split
            for simulator in (runtime, observer):
                args.simulator = simulator
                with tempfile.TemporaryDirectory() as work:
                    case = controlled.trial(Path(work), args, image)
                    expected = {k: v for k, v in reference[split].items()
                                if k not in ('context', 'isolated_0450')}
                    check(case == expected, 'controlled suite drift')
                    if simulator == observer:
                        results['independent'][split] = dict(
                            binary=case['binary'], cases=case['cases'], console=case['trace'],
                            **verify(Path(work)/'private.trace', image, suite=True))
    print(json.dumps(results, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
