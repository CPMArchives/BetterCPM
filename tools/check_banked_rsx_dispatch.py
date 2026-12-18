#!/usr/bin/env python3
"""Time two calls on one grant and check the dispatch fault detection window."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import check_banked_rsx_time as bench
from check_banked_calls import assemble, check, digest

guest, test = bench.guest, bench.test
OBSERVER = test.FIXTURES/'banked-rsx-dispatch.h'
TWICE = test.FIXTURES/'banked-rsx-twice.mac'
PHASES = ('engine', 'verify', 'tick', 'sum', 'pagecrc', 'graph')
NORMAL = ('compact', 'mixed')
DEFERRED = ('arithmetic', 'padding', 'neighbour', 'record')
IMMEDIATE = ('page', 'entry', 'size', 'imports')
# PR #799 predates timing symbols in the map. Accept its exact engines only.
CONTROL = {
    1: 'f7557463db513f326932cd8473f5f3e8524b7a89e084ac1c7d1c4c5f1bf4f626',
    2: '269c39e57069a69fb29214d2b5a5af9609bafee4bc6265a651a82bb0bcc1eaa4',
}


def fixtures(work, args):
    carriers = bench.packages.fixtures(work, args)
    sdk = work/'sdk'

    def build(*cmd):
        subprocess.run([sys.executable, '-B', 'leaf.py', *cmd], cwd=sdk, check=True,
                       stdout=subprocess.DEVNULL)

    # Keep large and compact carriers in separate SDK files.
    names = ['A'+suffix+'.RSX' for suffix in 'ABCDEF']
    build('group', 'SIX.RSG', *names)
    names = [name[:2]+'.small' for name in names]
    for name in names:
        build('pack', name[:2], name[:2], 'tick.bin', name, '--fixup', '1')
    build('group', 'TWO.RSG', *names[1:3])
    build('group', 'THREE.RSG', *names[3:])
    files = {k: (sdk/k).read_bytes() for k in ('TWO.RSG', 'THREE.RSG', 'SIX.RSG')}
    files['AA.RSX'] = (sdk/names[0]).read_bytes()
    files.update({k: carriers[k] for k in ('COUNT.COM', 'COUNTER.RSX')})
    files['TWICE.COM'], labels = assemble(work, args.assembler, 'twice', TWICE.read_text(), 256)
    check(digest(files['COUNTER.RSX']) ==
          '7f230a8e1dbb8e2d9d519a25fc532e9e3461d87451941c0e82ef8fa954e01437',
          'TICK changed, review the instruction and padding probes')
    return files, labels['CALLIT']


class Scenario:
    def __init__(self, info, case):
        self.ansi = info['recovery']['variant'] == 'ansi'
        self.case = case

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        menu = test.recovery.ANSI_MENU if self.ansi else test.recovery.MENU
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)

        def command(line, expected=b'RSX updated'):
            answer = x(line.encode()+b'\r', prompt)
            check(row(expected) in answer, (line, answer[-200:]))

        def twice():
            command('TWICE', b'Two increments passed')

        command('RSX COUNTER.RSX')
        if self.case == 'compact':
            twice()
            for name in ('AA.RSX', 'TWO.RSG', 'THREE.RSG'):
                command('RSX '+name)
                twice()
            for suffix in 'ABCDEF':
                command('RSX /U A'+suffix)
            twice()
        elif self.case == 'mixed':
            command('RSX SIX.RSG')
            twice()
        else:
            command('RSX AA.RSX')
            answer = x(b'TWICE\r', menu)
            check(b'RSX binding lost' in answer, ('fault recovery', answer[-260:]))
            check(b'RSX binding lost' in x(b'L', menu), 'recovery log')
            x(b'M', prompt)
            command('COUNT', b'Service unavailable')
        x(b'exit\r', b'System halted', b'System halted')


def config(info, case, callpc, control):
    slots = info['rsx']['directory']
    if control:
        check(info['components']['leaf-engine']['sha256'] == CONTROL[info['abi']],
              'use unmodified 29282009 control images')
        symbols = dict(GATE0=0xfb7f, VERIFY=0x16e1, SUM=0x1746, PAGECRC=0x172c, GRAPH=0x162c)
    else:
        symbols = info['rsx']['timing']
    fault = dict(arithmetic=0x3250, padding=0x327f, neighbour=0x337f, record=slots+1,
                 entry=slots+5, page=slots, size=slots+68, imports=slots+58).get(case, 0)
    values = (callpc, symbols['GATE0']+7, symbols['VERIFY'], symbols['SUM'],
              symbols['PAGECRC'], symbols['GRAPH'], fault)
    return ' '.join(f'{value:x}' for value in values)


def run(args, image, info, cpu, case, files, cfg):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(image, work/'disks')
        runtime = SimpleNamespace(profile=args.profile, simulator=cpu, assembler=args.assembler)
        guest.add(work, runtime, info, files)
        (work/'probe.cfg').write_text(cfg)
        _, trace, _, _ = test.console.run_console(
            work, runtime, info['split'], 'two', scenario=Scenario(info, case))
        log = work/'probe.log'
        return trace, log.read_text().splitlines() if log.exists() else []


def verify(case, events, control):
    calls, warm = [], []
    for line in events:
        if line.startswith('warm '):
            _, cycles, count = line.split()
            check(count == '1', 'warm validation missing')
            warm.append(int(cycles))
        if line.startswith('call '):
            values = list(map(int, line.split()[1:]))
            check(len(values) == 14, line)
            counts = dict(zip(PHASES, values[2:-1:2]))
            check(counts['tick'] == counts['engine'] == 1, line)
            check(counts['verify'] == (2 if control else 0), line)
            if not control:
                check(not any(counts[k] for k in ('sum', 'pagecrc', 'graph')), line)
            call = dict(zip(PHASES, values[1:-1:2]))
            call.update(total=values[0], gateway=values[0]-call['engine'], result=values[-1])
            check(call['tick'] == 49 and call['gateway'] > 0, line)
            calls.append(call)
    if case in NORMAL:
        check(len(warm) == (5 if case == 'compact' else 1) and len(calls) == 2*len(warm), events)
        check([v['result'] for v in calls] == list(range(1, len(calls)+1)), events)
        # Report one sample per pair only after proving both calls cost the same.
        for first, second in zip(calls[::2], calls[1::2]):
            del first['result'], second['result']
            check(first == second, 'successive calls changed cost')
        return dict(pairs=calls[::2], warm=warm)
    delayed = not control and case in DEFERRED
    check(sum(v.startswith('damage ') for v in events) == 1, events)
    check(('ran' in events) == delayed and ('refused' in events) != delayed, events)
    check(len(warm) == int(delayed), events)
    expected = [1]+([1 if case == 'arithmetic' else 2] if delayed else [])
    check([v['result'] for v in calls] == expected, events)
    return dict(results=expected, recovery='warm' if delayed else 'before entry')


def measure(args, image, observer, files, callpc, control):
    info = json.loads((image/'map.json').read_text())
    boot = (image/'drivea.dsk').read_bytes()
    leaf = info['components']['leaf-engine']
    engine = boot[leaf['offset']:leaf['offset']+leaf['size']]
    check(digest(boot) == info['boot_sha256'] and digest(engine) == leaf['sha256'], 'image changed')
    result = dict(boot=info['boot_sha256'])
    for case in NORMAL+DEFERRED+IMMEDIATE:
        cfg = config(info, case, callpc, control)
        trace, events = run(args, image, info, observer, case, files, cfg)
        result[case] = verify(case, events, control)
        if case in NORMAL:
            plain, _ = run(args, image, info, args.simulator, case, files, cfg)
            check(trace == plain, 'observer changed guest output')
            result[case]['trace'] = trace
    if not control:
        times = [v['total'] for case in NORMAL for v in result[case]['pairs']]
        check(len(set(times)) == 1, 'unrelated providers changed dispatch latency')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'images', 'source', 'simulator'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--control', type=Path, help='optional 29282009 images')
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    for name, value in vars(args).items():
        if value:
            setattr(args, name, value.resolve())
    profiles = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        observer = bench.instrument(work, args.source, OBSERVER)
        files, callpc = fixtures(work, args)
        for key in sorted(guest.expected_profiles()):
            print('Testing '+key, file=sys.stderr)
            current = measure(args, args.images/key, observer, files, callpc, False)
            record = profiles[key] = dict(current=current)
            if args.control:
                old = record['control'] = measure(args, args.control/key, observer, files, callpc, True)
                for case in NORMAL:
                    check(old[case]['trace'] == current[case]['trace'], 'changed output')
                    for before, after in zip(old[case]['pairs'], current[case]['pairs']):
                        check(after['total'] < before['total'], 'no dispatch improvement')
    print(json.dumps(dict(units='Z80 T-states', profiles=profiles, observer=digest(OBSERVER.read_bytes()),
                          simulator=digest(args.simulator.read_bytes()),
                          files={k: digest(v) for k, v in files.items()}), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
