#!/usr/bin/env python3
"""Link the two cpmsim storage components in either order and boot each B: route."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

import build_banked as build
import check_banked_reference as reference
from check_banked_calls import check, digest


def trial(path, work, args, split, unit, expected):
    report = json.loads((path / 'map.json').read_text())
    check(report['storage'] == {
        'raw_boot': {'driver': 'reader', 'unit': 0},
        'drives': {'B': {'driver': 'mapper', 'unit': unit, 'format': build.FORMAT}},
    }, 'unexpected route in map')
    name = f'drive{"abcd"[unit]}.dsk'
    check({p.name for p in path.iterdir()} == {'drivea.dsk', name, 'map.json'}, 'disk names')
    boot = (path / 'drivea.dsk').read_bytes()
    data = (path / name).read_bytes()
    check(digest(boot) == report['boot_sha256'], 'boot image differs from map')
    check(digest(data) == report['data_sha256'] == expected['data_sha256'], 'data image drift')
    if unit == 1:
        check(digest(boot) == expected['boot_sha256'], 'identity boot image drift')
        # The new storage report is the only allowed change to the original maps.
        del report['storage']
        original = json.dumps(report, indent=2, sort_keys=True) + '\n'
        check(digest(original.encode()) == expected['map_sha256'], 'reference map drift')

    # The queue created by SUBMIT leaves a distinctive change on the selected disk.
    # Empty decoys at the other units must neither supply startup nor receive writes.
    disks = work / 'disks'
    disks.mkdir(parents=True)
    before = {'drivea.dsk': boot}
    for letter in 'bcd':
        filename = f'drive{letter}.dsk'
        before[filename] = data if filename == name else b'\xe5' * len(data)
    for filename, content in before.items():
        (disks / filename).write_bytes(content)
    _, transcript, _, _ = reference.console.run_console(
        work, args, split, 'minimal', scenario=reference.Minimal())
    pins = expected['minimal']
    check(transcript == pins['transcript_sha256'], 'startup transcript changed')
    for filename, content in before.items():
        after = (disks / filename).read_bytes()
        if filename == name:
            check(after != data and digest(after) == pins['after_sha256'], 'wrong startup writes')
        else:
            check(after == content, 'unexpected writes to ' + filename)
    return dict(boot=digest(boot), map=digest((path / 'map.json').read_bytes()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.simulator = args.simulator.resolve()
    control = reference.receipt('reference-build')
    check(digest(args.assembler.read_bytes()) == control['assembler_sha256'], 'assembler drift')
    check(digest(args.simulator.read_bytes()) == control['simulator_sha256'], 'simulator drift')
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        for unit in build.DATA_UNITS:
            print('Physical unit', unit, file=sys.stderr, flush=True)
            root = Path(folder) / str(unit)
            for order, drivers in enumerate((build.DRIVERS, build.DRIVERS[::-1])):
                dest = root / str(order)
                build.build_set(args.workspace.resolve(), args.assembler.resolve(), dest,
                                bindings=(('B', 'mapper', unit),), drivers=drivers)
                for key in ('abi1', 'abi2'):
                    for split in ('8000', 'C000'):
                        tail = Path(key) / split
                        path = dest / tail
                        if order:
                            for item in path.iterdir():
                                check(item.read_bytes() == (root / '0' / tail / item.name).read_bytes(),
                                      'link order changed ' + str(tail / item.name))
                        expected = control['reference'][key]['profiles'][split]
                        results[f'{unit}/{tail}'] = trial(
                            path, root / 'runs' / str(order) / tail, args, int(split, 16), unit, expected)
    sources = {name: digest((Path(__file__).parent / name).read_bytes())
               for name in ('build_banked.py', 'check_banked_bindings.py', 'test_build_banked.py')}
    print(json.dumps(dict(boots=2*len(results), units=list(build.DATA_UNITS),
                          drivers=list(build.DRIVERS), sources=sources, sha256=results), indent=2))


if __name__ == '__main__':
    main()
