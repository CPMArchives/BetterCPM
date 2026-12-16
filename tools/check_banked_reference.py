#!/usr/bin/env python3
"""Replay Stage 5 recovery and extent controls on independently built Stage 5B disks."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace

import banked_extent_trial as extent
import build_banked as build
import check_banked_random_s2 as seek
import check_banked_rollover as rollover
from check_banked_calls import ROOT, check, digest

retry = extent.retry
console, named, recovery = retry.console, retry.named, retry.recovery
EVIDENCE = ROOT / 'docs/engineering/evidence'


def receipt(name):
    return json.loads((EVIDENCE / ('2.0-' + name) / 'results.json').read_text())


class Minimal:
    case = 'minimal'

    def exercise(self, exchange):
        exchange(b'', b'Minimal B disk. Use EXIT to halt cpmsim.\r\n'
                 b'RANDOM, BIG and STAT MEM require the demo B disk.\r\n' + console.prompt())
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def read_profile(args, key, split, pins):
    tail = Path(key) / f'{split:04X}'
    first, second = args.images / tail, args.repeat / tail
    files = {}
    for name in ('map.json', 'drivea.dsk', 'driveb.dsk'):
        files[name] = (first / name).read_bytes()
        check(files[name] == (second / name).read_bytes(), f'build drift {tail}/{name}')
    report = json.loads(files['map.json'])
    boot, data = files['drivea.dsk'], files['driveb.dsk']
    check(digest(boot) == report['boot_sha256'] == pins['boot_sha256'], 'recovery boot drift')
    check(digest(data) == report['data_sha256'], 'data disk drift')
    check(report['split'] == split and key == f"abi{report['abi']}", 'incorrect profile')
    check(report['assembler_sha256'] == digest(args.assembler.read_bytes()), 'assembler drift')
    for name, part in report['components'].items():
        start = part['offset']
        check(part['size'] <= part['capacity'] and
              digest(boot[start:start+part['size']]) == part['sha256'], 'bad component ' + name)
    return report, boot, data, digest(files['map.json'])


def layout_from_map(report, boot, abi):
    # Adapt the published map to the existing STAT and stack observers.
    parts, symbols = report['components'], report['symbols']

    def image(name):
        part = parts[name]
        return boot[part['offset']:part['offset']+part['size']]

    layout = SimpleNamespace(sym=symbols['gates'], common=image('common'),
                             os=image('os'), rsx=image('provider'))
    linked = (build.LAYOUT, None, symbols['ccp'], None, symbols['bdos'])
    sizes = dict(ccp=len(image('ccp')), first=len(image('boot')), pds=len(image('worker')),
                 bdos=len(image('bdos')), sha=len(image('sha256')), ndr_abi=abi)
    profile = SimpleNamespace(abi=abi, floor=report['entry_guard'])
    return profile, layout, linked, sizes


def placement(work, args, profiles, abi):
    report, boot, _, _ = profiles[0x8000]
    profile, layout, linked, sizes = layout_from_map(report, boot, abi)
    symbols = report['symbols']
    tags = {}
    for split, (other, _, _, _) in profiles.items():
        check(other['symbols'] == symbols and other['entry_guard'] == profile.floor, 'split map drift')
        tags[split] = bytes.fromhex(other['map_id'])
    console.mem.build(work, args, layout, linked, sizes, tags)
    limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
    budget['packed_names'] = budget.pop('ndr_guard')
    return profile, layout, limits, budget


def extents(work, args, watched, split, boot, limits, gate, key, test, name, cases):
    expected = receipt(name)
    traces = {}
    for case in cases:
        result = extent.exercise(work, args, watched, boot, split, limits, gate, case,
                                 test.requests, test.images)
        label = '-'.join(map(str, case))
        traces[label] = [proof.pop('trace_sha256') for proof in result.values()]
        check(result == expected['cases'][label], name + ' drift ' + label)
    check(digest(json.dumps(traces).encode()) == expected[key]['traces_sha256'], name + ' stack drift')
    return len(traces)


def qualify(work, args, watched, abi, programs):
    key = f'abi{abi}'
    baseline = receipt('random-recovery')[key]
    previous = receipt('console-random')[key]
    profiles = {s: read_profile(args, key, s, baseline['boots'][f'{s:04X}']) for s in console.mem.SPLITS}
    (work / 'disks').mkdir(parents=True)
    for drive in 'cd':
        (work / f'disks/drive{drive}.dsk').write_bytes(bytes(console.fs.boot.DISKSIZE))
    (work / 'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    console.apps.standard(work, args)
    profile, layout, limits, budget = placement(work, args, profiles, abi)
    check(budget == baseline['budget'], 'common memory drift')
    gate = layout.sym['GATE']
    results = {}
    for split, (report, image, data, map_hash) in profiles.items():
        label = f'{split:04X}'
        pins = baseline['boots'][label]
        print(f'Checking {key}/{label}', file=sys.stderr, flush=True)
        after, smoke = recovery.boot_once(work, args, watched, split, Minimal(), image, data, limits, gate)
        recovery.filesystem(work, 'disks/driveb.dsk')
        check(retry.ed.inventory(data, args.fmt) == retry.ed.inventory(after, args.fmt), 'startup queue')
        actual = retry.regress(work, args, watched, split, image, abi, profile, layout, programs,
                               previous['cases'][label], limits)
        check(actual == pins['regressions'], 'console regression drift')
        boot = retry.ed.cold.variant(image, 'disabled')
        check(digest(boot) == pins['comparison_sha256'], 'startup-disabled drift')
        for case in retry.CASES:
            kind, n, fn = case
            probes = retry.sequences(n, fn)
            before = retry.media(work, args, n, kind, probes)
            proof = retry.verify(work, args, watched, split, boot, before, limits, gate, case, probes)
            check(proof == baseline['cases'][f'{kind}-{n}-{fn}'], 'retry drift')
        dirty = [(n, target, kind, fn) for n, target in seek.SEEKS for kind, fn in seek.FAULTS]
        rolls = [(n, kind, fn) for n in rollover.LAST for kind in ('disk', 'directory')
                 for fn in (34, 40) if kind == 'disk' or (n+1) % 256 == 0]
        totals = {}
        for test, name, cases in [(seek, 'random-s2', dirty), (rollover, 'rollover', rolls)]:
            totals[name] = extents(work, args, watched, split, boot, limits, gate, key, test, name, cases)
        results[label] = dict(map_sha256=map_hash, boot_sha256=digest(image), data_sha256=digest(data),
                              minimal=smoke, regressions=actual, retry=len(retry.CASES), **totals)
    return dict(budget=budget, profiles=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    for name in ('images', 'repeat', 'simulator', 'source'):
        parser.add_argument('--'+name, required=True, type=Path)
    parser.add_argument('--export', type=Path, help='new directory for demo disks')
    args = parser.parse_args()
    if args.images.resolve() == args.repeat.resolve():
        parser.error('use separate build directories')
    args.workspace = args.workspace.resolve()
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    args.fmt = console.fs.fdf_format.select_fdf(console.fs.CATALOG, console.fs.boot.CCS)
    if args.export:
        args.export.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        check(provenance == receipt('random-recovery')['observer'], 'observer drift')
        watched = argparse.Namespace(**vars(args))
        watched.simulator = observer
        programs = retry.random_io.xsub.clients(work, args)
        programs['ed'] = retry.ed.editor(work / 'standard', args)
        results = {f'abi{abi}': qualify(work / f'abi{abi}', args, watched, abi, programs)
                   for abi in (1, 2)}
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
