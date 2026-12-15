#!/usr/bin/env python3
"""Run CCS extent tests on the pinned Banked recovery boots."""
import argparse
import json
from pathlib import Path
import tempfile

import check_banked_random_recovery as retry
from check_banked_calls import ROOT, check, digest

console, named, recovery = retry.console, retry.named, retry.recovery
BASELINE = retry.DATA/'results.json'
NAME = b'GROW    DAT'


# FCB bytes 0..32. The last three bytes are specific to each request.
def fcb(pos, count, blocks, clean=True, cr=None):
    return (b'\x02'+NAME+bytes([pos//128 % 32, 0, pos//4096 | (128 if clean else 0), count])
            +bytes(blocks).ljust(16, b'\0')+bytes([pos % 128 if cr is None else cr]))


def call(code, pos, state, data=retry.SENTINEL, status=0, result=None, rr=None):
    row = (bytes([code, status, data if result is None else result])+state+
           (pos if rr is None else rr).to_bytes(3, 'little'))
    return (code, pos, data), row


def exercise(work, args, watched, boot, split, limits, gate, case, requests, images):
    plan = requests(*case)
    before, expected = images(work, args, *case, plan)
    stages = {}
    for name, rows in plan.items():
        session = retry.Session(name)
        after, proof = recovery.boot_once(work, args, watched, split, session, boot, before, limits, gate)
        check(len(session.rows) == len(rows), f'{case} {name} trace length')
        for i, (row, (_, model)) in enumerate(zip(session.rows, rows)):
            check(row == model, f'{case} {name} step {i}: {row.hex()} expected {model.hex()}')
        check(after == expected[name], f'{case} {name} unexpected B disk change')
        recovery.filesystem(work, 'disks/driveb.dsk')
        stages[name] = proof
        before = after
    return stages


def qualify(work, args, observer, abi, baseline, common, cases, requests, images):
    work.mkdir()
    layout, item, linked = named.setup(work, args)
    linked = retry.ed.cold.link(work, args, linked)
    profile = retry.SafeRetry(work, args, layout, abi)
    (work/'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
    watched = argparse.Namespace(**vars(args))
    watched.simulator = observer
    proofs = {}
    for split in console.mem.SPLITS:
        image, sizes, _ = console.build(work, args, layout, item, linked, split, profile=profile)
        boot = retry.ed.cold.variant(image, 'disabled')
        pins = baseline['boots'][f'{split:04X}']
        check(digest(image) == pins['boot_sha256'] and digest(boot) == pins['comparison_sha256'],
              'random recovery boot drift')
        limits, budget = named.stacks.placement(layout, linked, sizes, names=profile.floor-layout.sym['BOUND'])
        budget['packed_names'] = budget.pop('ndr_guard')
        check(budget == baseline['budget'] and sizes['files'] == baseline['adapter_bytes'], 'memory drift')
        for case in cases:
            result = exercise(work, args, watched, boot, split, limits, layout.sym['GATE'],
                              case, requests, images)
            key = '-'.join(map(str, case))
            # Keep common transcripts and disks once. Stack addresses depend on ABI.
            traces = [p.pop('trace_sha256') for p in result.values()]
            check(common.setdefault(key, result) == result, 'configuration drift '+key)
            check(proofs.setdefault(key, traces) == traces, 'split trace drift '+key)
    return dict(budget=budget, adapter_bytes=sizes['files'], traces_sha256=digest(json.dumps(proofs).encode()))


def run(script, description, scope, cases, requests, images):
    args = named.arguments(description)
    check(not args.export, 'use the random recovery launcher for the identical interactive build')
    baseline = json.loads(BASELINE.read_text())
    for path in (BASELINE, console.DATA/'results.json'):
        receipt = json.loads(path.read_text())
        for name, expected in receipt['sources'].items():
            check(digest((ROOT/name).read_bytes()) == expected, 'stale evidence for '+name)
    for tool in ('assembler', 'simulator'):
        check(digest(getattr(args, tool).read_bytes()) == receipt[tool+'_sha256'], 'unexpected '+tool)
    common = {}
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        observer, provenance = named.stacks.instrument(work, args.source.resolve())
        check(provenance == baseline['observer'], 'stack observer drift')
        tests = {key: qualify(work/key, args, observer, abi, baseline[key], common, cases, requests, images)
                 for abi, key in enumerate(('abi1', 'abi2'), 1)}
    sources = [Path(script).resolve(), Path(__file__).resolve(), BASELINE,
               Path(recovery.__file__).resolve(), retry.DATA/'probe.mac']
    print(json.dumps(dict(scope=scope,
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in sources},
                          splits=[f'{s:04X}' for s in console.mem.SPLITS], **tests, cases=common), indent=2))
