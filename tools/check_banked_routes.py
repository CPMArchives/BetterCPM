#!/usr/bin/env python3
"""Stage 5B host provider preflight and isolated cpmsim sparse-drive reads."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import build_banked as build
import check_banked_calls as calls
import check_banked_reference as reference
import model_banked_rsx as model
from check_banked_calls import check, digest

SLOTS = 0x1200
SELECTORS = 0x1100
FDF_BASE = 0x2000
FDF_RECORD = 100
LETTERS = 'ABCDEFGHIJKLMNOP'


def plan(drives, system, required, defaults=()):
    """Check analysis descriptors before emitting any guest selectors."""
    units = build.resolve_units(build.DRIVERS, [(letter, 'mapper', unit)
                                               for letter, unit, _ in drives])
    check(system in units, 'unbound system drive')
    names = [name for name, _ in (*required, *defaults)]
    check(len(names) == len(set(names)), 'duplicate provider')
    manager = model.Manager(name for name, _ in required)
    report = manager.boot(required, defaults)
    _, order = model.registry(manager.active)
    fdf = manager.active.get('FDF')
    available = fdf is not None and (183, model.LEAF) in fdf.module.hooks
    active, withheld = {}, []
    selectors = bytearray([0xff] * 16)
    for letter, unit, key in drives:
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key)
        binding = fmt.binding(unit)
        if binding[19] & 15 or binding[52]:
            if letter == system:
                check(available and 'FDF' in manager.required, 'required FDF missing')
            if not available:
                withheld.append(letter)
                continue
        selectors[LETTERS.index(letter)] = unit
        active[letter] = (unit, fmt)
    return selectors, active, dict(order=order, withheld=withheld,
                                   fallback=report.get('defaults_rejected'))


def trial(args, work, split, drives, system, required, defaults, expected, damage=False):
    selectors, active, info = plan(drives, system, required, defaults)
    disks = work / 'disks'
    disks.mkdir(parents=True)
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.place('selectors', SELECTORS, SLOTS, selectors)
    # Both invalid indices would select a real disk without the guest bound.
    guard = active[system][0]
    for index in (16, 255):
        builder.place(f'guard{index}', SELECTORS + index, SLOTS, bytes([guard]))
    for letter, (unit, fmt) in active.items():
        slot = SLOTS + unit * 80
        header = bytearray(16)
        header[10:12] = (slot + 17).to_bytes(2, 'little')
        builder.place(letter, slot, slot + 80, header + fmt.binding(unit))
    # Seed the requested physical media independently of the plan. Even a
    # withheld disk remains physically present, with a readable marker.
    before = {}
    for letter, unit, key in drives:
        fmt = build.fdf_format.select_fdf(build.ROOT / 'metadata/DISK.FDF', key)
        image = bytearray(b'\xe5' * fmt.image_bytes)
        offset = 2 * fmt.raw_track_bytes + fmt.raw_record_map()[5] * 128
        image[offset:offset+128] = letter.encode() * 128
        before[f'drive{"abcd"[unit]}.dsk'] = image

    fdf = b''
    if 'FDF' in info['order']:
        check(dict([*required, *defaults])['FDF'] ==
              model.layouts(args.workspace)[0]['FDF'].pack(), 'unexpected FDF descriptor')
        code = calls.provider(work, args.assembler, 'fdf', 'FD_DISPATCH', FDF_BASE + 8, SLOTS)
        fdf = code + bytes(-len(code) % 128)
        check(FDF_BASE + len(fdf) < 0x6000, 'FDF overlaps stack reservation')
        builder.store('fdf', FDF_RECORD * 128, fdf, len(fdf))
        if damage:
            builder.disk[FDF_RECORD * 128] ^= 1

    length = FDF_BASE - 0x100
    _, reader = builder.assemble('first', 0, CORELEN=length, CORECRC=0)
    links = dict(LY_BIOS=0x600, LY_DISK=0x800, LY_TAB=SLOTS, LY_BUF=0xc00,
                 LY_TPA=0xf900, LY_CFG=0xc00)
    bios = builder.component('routes', 0x100, 0x600, SPLIT=split, SELECTORS=SELECTORS,
                             FDFBASE=FDF_BASE, FDFCOUNT=len(fdf)//128, FDFCRC=build.crc(fdf),
                             FDFPOS=build.position(FDF_RECORD), **build.select(reader, 'READ CRC16'),
                             includes={'recordio.inc': (build.PLATFORM / 'recordio.inc').read_text()},
                             **links)
    builder.mapper(links, bios)
    first, _ = builder.assemble('first', 0, CORELEN=length,
                                CORECRC=build.crc(builder.disk[128:128+length]))
    builder.store('first', 0, first, 128)
    before['drivea.dsk'] = builder.disk
    for name, data in before.items():
        (disks / name).write_bytes(data)
    result = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'], cwd=work,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=10, check=True)
    trace = '[!]' if damage else '[' + expected + '--]'
    check(trace.encode() + b'\r\nSystem halted' in result.stdout, repr(result.stdout[-300:]))
    for name, data in before.items():
        check((disks / name).read_bytes() == data, 'changed disk ' + name)
    return dict(info, trace=trace, selectors=selectors.hex(), boot=digest(builder.disk),
                provider_records=len(fdf)//128)


def exercise(args, root):
    modules, _ = model.layouts(args.workspace)
    fdf = modules['FDF']
    test = modules['TEST']
    # Inject a named import into the analysis descriptor only. The executable
    # FDF body has no such import and is exercised separately below.
    consumer = replace(fdf, imports=((b'TEST', 1, 0, 1),))
    sparse = [('P', 1, 'MMI008'), ('B', 3, 'MMF017')]
    mixed = sparse + [('A', 2, 'MMF009')]

    def pack(*items):
        return [(item.name, item.pack()) for item in items]

    def preflight(*items):
        return plan(mixed, 'A', pack(*items))[2]['order']

    check(preflight(consumer, test) == preflight(test, consumer) == ['TEST', 'FDF'],
          'provider order')
    rejected = {}

    def reject(label, reason, attempt):
        try:
            attempt()
        except ValueError as error:
            check(reason in str(error), f'{label}: {error}')
            rejected[label] = str(error)
        else:
            raise ValueError('unexpected admission: ' + label)

    reject('unbound', 'unbound system drive', lambda: plan(sparse, 'A', []))
    reject('missing', 'required FDF missing', lambda: preflight())
    reject('optional', 'required FDF missing', lambda: plan(mixed, 'A', [], pack(fdf)))
    reject('hook', 'required FDF missing', lambda: preflight(replace(fdf, hooks=())))
    reject('duplicate', 'duplicate provider', lambda: preflight(fdf, fdf))
    reject('default import', 'missing dependency',
           lambda: plan(mixed, 'A', pack(consumer), pack(test)))
    for label, version in [('major', (2, 0, 1)), ('minor', (1, 1, 1)), ('caps', (1, 0, 2))]:
        invalid = replace(fdf, imports=((b'TEST', *version),))
        reject(label, 'incompatible', lambda: preflight(invalid, test))
    left = replace(consumer, exports=((b'LEFT', 1, 0, 8, 0),))
    right = replace(test, imports=((b'LEFT', 1, 0, 0),))
    reject('cycle', 'cycle', lambda: preflight(left, right))

    boots = {}
    for split in (0x8000, 0xc000):
        def run(name, drives, system, expected, required=(), defaults=(), damage=False):
            key = f'{split:04X}/{name}'
            boots[key] = trial(args, root / key, split, drives, system, required,
                               defaults, expected, damage)
            return boots[key]

        for i, letter in enumerate(LETTERS):
            run(letter, [(letter, 1 + i % 3, 'MMF017')], letter,
                '-' * i + letter + '-' * (15-i))
        holes = '-B-------------P'
        full = 'AB-------------P'
        run('sparse', sparse, 'P', holes)
        run('system', mixed, 'A', full, pack(fdf))
        run('damaged', mixed, 'A', full, pack(fdf), damage=True)
        run('default', mixed, 'B', full, defaults=pack(fdf))
        fallback = run('fallback', mixed, 'B', holes, defaults=pack(consumer))
        check(fallback['withheld'] == ['A'] and fallback['fallback'] == 'missing dependency',
              'unavailable data provider')
    return dict(rejected=rejected, boots=boots)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('z80asm required')
    args.simulator = args.simulator.resolve()
    args.assembler = args.assembler.resolve()
    control = reference.receipt('reference-build')
    check(digest(args.assembler.read_bytes()) == control['assembler_sha256'], 'assembler drift')
    check(digest(args.simulator.read_bytes()) == control['simulator_sha256'], 'simulator drift')
    with tempfile.TemporaryDirectory() as folder:
        results = exercise(args, Path(folder))
    results['sources'] = {path: digest((build.ROOT / path).read_bytes()) for path in (
        'tools/build_banked.py', 'tools/check_banked_routes.py', 'tools/model_banked_rsx.py',
        'tools/check_banked_calls.py', 'src/banked/routes.mac', 'src/banked/first.mac',
        'src/banked/reader.inc', 'src/banked/crc.inc', 'src/platform/z80pack/disk.mac',
        'src/platform/z80pack/recordio.inc', 'src/rsx/fdf.mac', 'metadata/DISK.FDF')}
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
