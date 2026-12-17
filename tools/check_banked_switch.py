#!/usr/bin/env python3
"""Compare native BDOS drive selection and read schedules on disposable images."""
import argparse
from collections import namedtuple
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import build_banked as build
import check_banked_recovery_console as recovery
import check_banked_reference as reference
from check_banked_calls import ROOT, check, digest

HERE = Path(__file__).resolve()
HEADER = HERE.with_name('cpmsim_banked_switch.h')
FIXTURE = HERE.parent / 'fixtures/banked-switch.mac'
BUILDER = HERE.with_name('build_cpmsim_stack_trace.py')
NATIVE = reference.EVIDENCE / '2.0-reference-build/native.json'
Call = namedtuple('Call', 'function arg unit reads selects bank_changes rebuilds rebuild_tstates tstates')


class Session:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, exchange):
        row = recovery.AnsiConsole.row if self.ansi else bytes
        prompt = row(b'B31> _ ') + row(b'B31> ') if self.ansi else reference.console.prompt()
        exchange(b'', recovery.HINT)
        exchange(b'R', recovery.ANSI_MENU if self.ansi else recovery.MENU)
        exchange(b'M', prompt)
        reply = exchange(b'dscost\r', prompt)
        check(row(b'Drive timings passed') in reply, repr(reply[-320:]))
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def instrument(work, source, addresses):
    # Stage a separate observer so the existing stack tracer stays unchanged.
    shutil.copyfile(BUILDER, work / BUILDER.name)
    defines = ''.join(f'#define BC_{k} {v}\n' for k, v in addresses.items())
    header = work / 'cpmsim_stack_trace.h'
    header.write_text(defines + HEADER.read_text())
    out = work / 'observer'
    try:
        subprocess.run([sys.executable, '-B', work / BUILDER.name, source, '--output', out],
                       stdout=subprocess.DEVNULL, check=True)
    except subprocess.CalledProcessError:
        if (out / 'build.log').exists():
            print((out / 'build.log').read_text()[-3000:], file=sys.stderr)
        raise
    meta = json.loads((out / 'provenance.json').read_text())
    check(meta['observer_sha256'] == digest(header.read_bytes()), 'observer mismatch')
    inputs = {k: v for k, v in meta['input_sha256'].items()
              if k.endswith(('.c', '.h', 'Makefile', 'Makefile.in-os'))}
    source_hash = digest(json.dumps(inputs, sort_keys=True).encode())
    check(source_hash == reference.receipt('random-recovery')['observer']['source_set_sha256'],
          'cpmsim source drift')
    return Path(meta['binary']), dict(addresses=addresses, source_set_sha256=source_hash,
                                      observer_sha256=meta['observer_sha256'])


def seed(builder, disk, fmt, unit, code, extra):
    work = builder.work
    builder.write_diskdefs(fmt)

    def copy(*operands):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, *operands], cwd=work, check=True)

    if unit == 1:
        (work / 'dscost.com').write_bytes(code)
        copy('dscost.com', '31:dscost.com')
    (work / 'sample.dat').write_bytes(b''.join(bytes([16*unit+i])*128 for i in range(4)))
    copy('sample.dat', '31:sample.dat')
    if extra:
        names = [f'f{i:03d}.dat' for i in range(extra)]
        for name in names:
            (work / name).write_bytes(bytes(128))
        copy(*names, '0:')
    data = disk.read_bytes()
    slots = fmt.raw_record_map()
    used = 0
    for record in range((fmt.drm+1)//4):
        track, sector = divmod(fmt.reserved_records + record, fmt.spt)
        start = (track*fmt.spt + slots[sector])*128
        used += sum(user < 32 for user in data[start:start+128:32])
    check(used == extra + (7 if unit == 1 else 1), f'unexpected directory size {used}')
    return data


def summarize(rows, labels, formats):
    dual = 'C' in formats
    schedules = {'select': 'BBCCBCB' if dual else 'BB', 'grouped': 'BBBBCCCC' if dual else 'BBBB'}
    if dual:
        schedules['alternating'] = 'BCBCBCBC'
    check(len(rows) == sum(map(len, schedules.values())), 'wrong number of timed calls')
    calls = iter(rows)
    result = {}
    scans = {}
    for name, schedule in schedules.items():
        # Function 37 invalidated B before the first select. Both read
        # schedules start on B with the files open and record numbers zero.
        select = name == 'select'
        active = None if select else 'B'
        sample = []
        for letter in schedule:
            call = next(calls)
            unit = 1 if letter == 'B' else 2
            arg = unit if select else labels['LEFT' if unit == 1 else 'RIGHT']
            changed = int(letter != active)
            reads = changed*((formats[letter].drm+1)//4) + int(not select)
            check(call.function == (14 if select else 20) and call.arg == arg and
                  call.unit == (unit if reads else 0) and call.reads == reads and
                  call.selects == call.rebuilds == changed and
                  call.bank_changes == (2 if select else 8), f'{name} {letter} {call}')
            check(0 <= call.rebuild_tstates < call.tstates and
                  bool(call.rebuild_tstates) == bool(changed), 'bad rebuild interval')
            if changed:
                check(scans.setdefault(letter, call.rebuild_tstates) == call.rebuild_tstates,
                      'rebuild cost varied on unchanged disk')
            sample.append(call)
            active = letter
        if select:
            result['select_tstates'] = {schedule: [call.tstates for call in sample]}
            result['rebuild_tstates'] = scans
        else:
            if name == 'grouped':
                result['first_four_B_tstates'] = sum(call.tstates for call in sample[:4])
            result[name] = {field: sum(getattr(call, field) for call in sample)
                            for field in Call._fields[3:]}
    return result


def exercise(args, work, key, boot_hash, parts, observer, program, extra):
    variant, choice, _, split_hex = key.split('/')
    source = args.images / key
    report = json.loads((source / 'map.json').read_text())
    boot = (source / 'drivea.dsk').read_bytes()
    check(digest(boot) == report['boot_sha256'] == boot_hash, 'boot drift')
    for name in ('bdos', 'files'):
        part = parts[name]
        start = part['offset']
        check(report['components'][name] == part and
              digest(boot[start:start+part['size']]) == part['sha256'], 'link drift ' + name)
    code, labels = program
    builder = build.Builder(args.workspace, work, args.assembler)
    formats = {'B': builder.format}
    if choice != 'b-only':
        formats['C'] = build.fdf_format.select_fdf(ROOT / 'metadata/DISK.FDF', choice)
    disks = work / 'disks'
    disks.mkdir()
    expected = {disks / 'drivea.dsk': boot}
    (disks / 'drivea.dsk').write_bytes(boot)
    for unit, (letter, fmt) in enumerate(formats.items(), 1):
        path = disks / f'drive{letter.lower()}.dsk'
        shutil.copyfile(source / path.name, path)
        pin = report['data_sha256'] if unit == 1 else report['storage']['drives'][letter]['sha256']
        check(digest(path.read_bytes()) == pin and path.stat().st_size == fmt.image_bytes, 'data disk')
        expected[path] = seed(builder, path, fmt, unit, code, extra)
    transcripts = []
    for simulator in (args.simulator, observer):
        _, trace, _, _ = reference.console.run_console(
            work, SimpleNamespace(simulator=simulator), int(split_hex, 16), key,
            scenario=Session(variant == 'ansi'))
        check(all(path.read_bytes() == data for path, data in expected.items()), 'media changed')
        transcripts.append(trace)
    check(transcripts[0] == transcripts[1], 'observer changed console output')
    raw = (work / 'drive.trace').read_bytes()
    rows = [Call(*map(int, line.split())) for line in raw.splitlines()]
    hashes = [trace, digest(raw)] + [digest(data) for data in expected.values()]
    return summarize(rows, labels, formats), hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--simulator', type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    control = reference.receipt('reference-build')
    for name in ('assembler', 'simulator'):
        path = Path(getattr(args, name)).resolve()
        setattr(args, name, path)
        check(digest(path.read_bytes()) == control[name + '_sha256'], name + ' drift')
    pins = json.loads(NATIVE.read_text())['profiles']
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        builder = build.Builder(args.workspace, work, args.assembler, recovery=True,
                                separate_mapper=True, native='b-only')
        builder.routes = {'B': 1}
        ub, _, _ = builder.storage(builder.gates(1), build.DRIVERS)
        programs = [builder.assemble('switch', 0x100, FIXTURE.read_text(), DUAL=i) for i in (0, 1)]
        tick = programs[0][1]['TICK']
        check(programs[1][1]['TICK'] == tick, 'different timing sites')
        addresses = dict(TICK=tick, SELECT=build.LAYOUT['LY_BIOS']+27, LOGIN=ub['UB_ALLOGIN'])
        observer, meta = instrument(work, args.source.resolve(), addresses)
        results, trials = {}, {}
        matrix = product(build.RECOVERY_VARIANTS, (1, 2), ('8000', 'C000'), build.NATIVE_PROFILES)
        for variant, abi, split, choice in matrix:
            key = f'{variant}/{choice}/abi{abi}/{split}'
            for extra in (0, 48):
                with tempfile.TemporaryDirectory() as trial:
                    metrics, hashes = exercise(args, Path(trial), key, pins[key]['boot'],
                                               builder.map, observer, programs[choice != 'b-only'], extra)
                case = f'{choice}/extra-{extra}'
                check(results.setdefault(case, metrics) == metrics, f'inconsistent costs {key} {metrics}')
                trials[f'{key}/{extra}'] = hashes
    check(len({m['first_four_B_tstates'] for m in results.values()}) == 1,
          'same-drive reads differ from B-only control')
    sources = {str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in
               (HERE, HEADER, FIXTURE, BUILDER, NATIVE, Path(build.__file__),
                Path(reference.console.__file__), Path(recovery.__file__))}
    print(json.dumps(dict(sources=sources, simulator_sha256=control['simulator_sha256'],
                          observer=meta, program_sha256=[digest(code) for code, _ in programs],
                          paired_boots=len(trials), trials_sha256=digest(json.dumps(trials, sort_keys=True).encode()),
                          costs=results), indent=2))


if __name__ == '__main__':
    main()
