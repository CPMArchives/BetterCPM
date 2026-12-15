#!/usr/bin/env python3
"""Observe the unchanged Banked console boots in a private build of cpmsim."""
from __future__ import annotations
import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_console as console
from check_banked_calls import ROOT, check, digest

HERE = Path(__file__).resolve()
HEADER = HERE.with_name('cpmsim_banked_stacks.h')
BUILDER = HERE.with_name('build_cpmsim_stack_trace.py')
REFERENCE = console.DATA/'results.json'


def instrument(work, source):
    # The existing builder takes its two CPU hooks from a sibling header.
    # Stage a separate pair so the Standard observer and its pins stay intact.
    shutil.copyfile(BUILDER, work/BUILDER.name)
    shutil.copyfile(HEADER, work/'cpmsim_stack_trace.h')
    out = work/'observer'
    try:
        subprocess.run([sys.executable, '-B', work/BUILDER.name, source, '--output', out],
                       stdout=subprocess.DEVNULL, check=True)
    except subprocess.CalledProcessError:
        if (out/'build.log').exists():
            print((out/'build.log').read_text()[-3000:], file=sys.stderr)
        raise
    meta = json.loads((out/'provenance.json').read_text())
    check(meta['observer_sha256'] == digest(HEADER.read_bytes()), 'observer mismatch')
    inputs = {k: v for k, v in meta['input_sha256'].items()
              if k.endswith(('.c', '.h', 'Makefile', 'Makefile.in-os'))}
    return Path(meta['binary']), dict(
        source_set_sha256=digest(json.dumps(inputs, sort_keys=True).encode()),
        simio_sha256=inputs['cpmsim/srcsim/simio.c'],
        instrumented_cpu_sha256=meta['instrumented_cpu_sha256'],
        binary_sha256=meta['binary_sha256'])


@dataclass(frozen=True)
class Stack:
    bank: int | None  # None for a common stack visible across bank changes
    low: int
    top: int
    guard: int = 0

    def contains(self, bank, sp):
        return self.bank in (bank, None) and self.low+self.guard <= sp <= self.top


def placement(layout, linked, sizes, *, names=console.launch.NAMES):
    s = layout.sym
    ly, _, ccp, _, ub = linked
    gate, bound = s['GATE'], s['BOUND']
    entry = bound+names
    end = entry+console.launch.STACK
    check(gate-256 == 62*1024 and gate+len(layout.common) == bound and
          s['XTOP'] == s['WINDOW'] == bound-128 and
          names in (0, console.launch.NAMES) and
          bound+console.launch.NAMES+console.launch.STACK == console.commands.INITSP,
          'common map drift')
    # The fill routine runs above the one-record bootstrap, before CP/M page zero.
    # The three 256-byte paint windows are observation limits, not allocations.
    stacks = dict(
        cold=Stack(0, console.RECORD, 0x100),
        ccp=Stack(0, ccp['CCP_STACK'], ccp['CCP_STKTOP']),
        bdos=Stack(0, ub['UB_STACK'], ub['UB_STKTOP'], 1),
        os=Stack(0, s['OSSP']-256, s['OSSP']),
        boot=Stack(0, s['BOOTSP']-256, s['BOOTSP']),
        leaf=Stack(2, s['LEAFSP']-256, s['LEAFSP']),
        exchange=Stack(None, s['XSTACK'], s['XTOP']),
        entry=Stack(1, entry, end, 1))
    check(sizes['first'] <= console.RECORD and
          ccp['CCP_ENTRY'] <= stacks['ccp'].low < stacks['ccp'].top ==
          ccp['CCP_ENTRY']+sizes['ccp'] <= s['OSBASE'], 'cold or CCP stack overlap')
    check(console.WORKER+sizes['pds'] <= ly['LY_BDOS'] <= stacks['bdos'].low <
          stacks['bdos'].top <= ly['LY_BDOS']+sizes['bdos'] == ly['LY_EXT'] and
          ly['LY_EXT']+6 <= stacks['os'].low, 'worker, BDOS or extension overlap')
    check(s['OSSP'] < s['CBSP'] < stacks['boot'].low and
          console.fs.recipes.SHA+sizes['sha'] < s['SVSP'] < stacks['leaf'].low and
          max(s['LEAFSP'], s['BOOTSP']) <= min(console.mem.SPLITS), 'private map overlap')
    return stacks, dict(tpa=gate-256, gateway=bound-gate, entry=end-entry,
                        free_before_ndr=65536-bound-(end-entry),
                        ndr_guard=entry-bound, unassigned=65536-end)


def measure(trace, stacks, gate):
    """Deduplication in cpmsim preserves both endpoints of every relative move."""
    peaks = {}
    transients = []
    for line in trace.splitlines():
        selected, at, old, new, kind = line.split()
        bank, pc, before, sp = (int(x, 16) for x in (selected, at, old, new))
        check((kind == 'L' and before == 0) or
              (kind == 'R' and 0 < abs(sp-before) <= 2), 'invalid trace record: '+line)
        points = (sp,) if kind == 'L' else (before, sp)
        if bank == 1 and all(0x100 <= x <= gate for x in points):
            transients.extend(points)
            continue
        matches = [name for name, stack in stacks.items()
                   if all(stack.contains(bank, x) for x in points)]
        check(len(matches) == 1, 'unowned SP, guard or boundary crossing: '+line)
        name = matches[0]
        used = stacks[name].top-min(points)
        if name not in peaks or peaks[name]['bytes'] < used:
            peaks[name] = dict(bytes=used, sp=f'{min(points):04X}', bank=bank, pc=f'{pc:04X}')
    check(stacks.keys() == peaks.keys() and all(p['bytes'] for p in peaks.values()),
          'missing stack coverage')
    return peaks, sorted(set(transients))


def boundary(trace, entry, peak, case):
    """Require CALL, gateway restore and RET at every intended address."""
    changes = [(kind, int(old, 16), int(new, 16))
               for bank, _, old, new, kind in map(str.split, trace.splitlines()) if bank == '1']
    overrun = case == 'stack-guard'
    lowest = entry.low if overrun else entry.low+entry.guard
    check(peak['bytes'] == entry.top-lowest, 'wrong deliberate entry depth')
    words = [entry.low+2, entry.low+1]
    if overrun:
        words.append(entry.low)
    elif case == 'stack':
        words.extend([0x7fff, 0xbfff, 0xf8fe, 0x6ffe])
    for sp in words:
        for change in [('R', sp+2, sp), ('L', 0, sp), ('R', sp, sp+2)]:
            check(change in changes, f'missing stack transition at {sp:04X}')
    return dict(entry_peak=peak, return_words=[f'{sp:04X}' for sp in words],
                entry_guard_touched=overrun)


def replay(work, args, reference):
    layout, item, linked = console.setup(work, args)
    console.apps.standard(work, args)
    boots = {s: console.build(work, args, layout, item, linked, s) for s in console.mem.SPLITS}
    sizes = reference['sizes']
    check(all(b[1] == sizes for b in boots.values()), 'console layout drift')
    console.mem.build(work, args, layout, linked, sizes, {s: b[2] for s, b in boots.items()})
    stacks, budget = placement(layout, linked, sizes)
    runs, maxima = {}, {}
    trace = work/'stack.trace'
    for expected in reference['runs']:
        split, case = int(expected['split'], 16), expected['case']
        disk = boots[split][0]
        if case == 'move-faults':
            disk = console.build(work, args, layout, item, linked, split, faults=True)[0]
        actual = console.trial(work, args, disk, split, case)
        check(actual == expected, f'{split:04X} {case} differs from ordinary cpmsim')
        raw = trace.read_bytes()
        trace.unlink()
        trace_text = raw.decode('ascii')
        limits = stacks
        if case == 'stack-guard':
            # One negative boot must reach the guard but never the NDR area.
            limits = dict(stacks, entry=replace(stacks['entry'], guard=0))
        peaks, private = measure(trace_text, limits, layout.sym['GATE'])
        row = dict(depths={k: v['bytes'] for k, v in peaks.items()},
                   distinct_transient_sp=len(private), trace_sha256=digest(raw))
        cases = runs.setdefault(split, {})
        check(case not in cases, 'duplicate case')
        cases[case] = row
        if case in ('stack', 'stack-guard', 'ndr-guard'):
            row['boundary'] = boundary(trace_text, stacks['entry'], peaks['entry'], case)
            continue  # Keep deliberate extremes separate from ordinary workloads.
        for name, peak in peaks.items():
            if name not in maxima or peak['bytes'] > maxima[name]['bytes']:
                maxima[name] = dict(case=case, **peak)
    check(set(runs) == set(console.mem.SPLITS) and len(runs[0x8000]) == 14 and
          {'stack', 'stack-guard', 'ndr-guard'} <= runs[0x8000].keys() and
          runs[0x8000] == runs[0xc000],
          'missing cases or unequal SP traces between splits')
    summary = {}
    for name, stack in stacks.items():
        peak = maxima[name]
        summary[name] = dict(low=f'{stack.low:04X}', top_exclusive=f'{stack.top:04X}',
                             guard=stack.guard, observed=peak,
                             remaining_above_guard=stack.top-stack.low-stack.guard-peak['bytes'])
    return dict(budget=budget, stacks=summary, paired_cases=runs[0x8000])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--source', required=True, type=Path, help='z80pack source root')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.workspace = args.workspace.resolve()
    args.fmt = console.fs.fdf_format.select_fdf(console.fs.CATALOG, console.fs.boot.CCS)
    args.export = None
    reference = json.loads(REFERENCE.read_text())
    check(digest(args.assembler.read_bytes()) == reference['assembler_sha256'], 'wrong assembler')
    for name, expected in reference['sources'].items():
        check(digest((ROOT/name).read_bytes()) == expected, 'rerun console for '+name)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        args.simulator, observer = instrument(work, args.source.resolve())
        result = replay(work, args, reference)
    sources = {str(p.relative_to(ROOT)): digest(p.read_bytes())
               for p in (HERE, HEADER, BUILDER, REFERENCE)}
    print(json.dumps(dict(scope='Polling, 11 ordinary and 3 boundary cases paired on 8000h and C000h. Stack maxima cover ordinary cases.',
                          sources=sources, observer=observer, **result), indent=2))


if __name__ == '__main__':
    main()
