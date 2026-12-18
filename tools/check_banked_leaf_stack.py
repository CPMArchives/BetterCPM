#!/usr/bin/env python3
"""Exercise the SDK's complete private stack allowance at slots one and seven."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import check_banked_modules as guest
from check_banked_calls import assemble, check, digest

test = guest.test
fixtures = test.FIXTURES


def build(work, args, large):
    sdk = work/'sdk'
    shutil.copytree(guest.SDK, sdk)
    source = (fixtures/'banked-leaf-stack.mac').read_text()
    assemble(sdk, args.assembler, 'deep', source.replace('WORKSPACE', '436' if large else '52'), 0)
    client, _ = assemble(sdk, args.assembler, 'client',
                         (fixtures/'banked-leaf-stack-client.mac').read_text(), 256)

    def pack(*cmd):
        subprocess.run([sys.executable, '-B', 'leaf.py', *cmd], cwd=sdk, check=True,
                       stdout=subprocess.DEVNULL)

    names = ['DEEP', 'AA', 'AB', 'AC', 'AD', 'AE']
    for name in names:
        pack('pack', name, name, 'deep.bin', name+'.RSX', '--fixup', '1',
             *(['--large'] if large else []))
    pack('group', 'FILL.RSG', *(n+'.RSX' for n in names[1:]))
    return {'DEPTH.COM': client, 'DEEP.RSX': (sdk/'DEEP.RSX').read_bytes(),
            'FILL.RSG': (sdk/'FILL.RSG').read_bytes()}


class Session:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)

        def line(command, expected=b'RSX updated'):
            reply = x(command+b'\r', prompt)
            check(row(expected) in reply, (command, reply[-260:]))

        line(b'RSX DEEP.RSX')
        for first, second in [(b'1', b'3'), (b'4', b'6')]:
            if first == b'4':
                line(b'RSX FILL.RSG')
                line(b'RSX DEEP.RSX R')
            line(b'DEPTH', b'Stack result '+first)
            line(b'BIG', test.commands.BIG)
            line(b'DEPTH R', b'Stack result '+second)
        line(b'RSX /U DEEP')
        x(b'DIR C0:\r', prompt)  # Exercise the FDF stack too.
        line(b'BIG', test.commands.BIG)
        x(b'exit\r', b'System halted', b'System halted')


def run(image, args, plain, observer, files, large):
    report = json.loads((image/'map.json').read_text())
    boot = report['boot_sha256']
    traces = []
    for simulator in (plain, observer):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copytree(image, work/'disks')
            guest.add(work, args, report, files)
            runtime = SimpleNamespace(simulator=simulator)
            session = Session(report['recovery']['variant'] == 'ansi')
            _, trace, _, _ = test.console.run_console(work, runtime, report['split'], 'two', scenario=session)
            traces.append(trace)
            check(digest((work/'disks/drivea.dsk').read_bytes()) == boot, 'boot disk changed')
            if simulator == observer:
                measured = test.measure(work, report)
                calls = [tuple(int(t, 16) for t in row.split())
                         for row in (work/'calls.trace').read_text().splitlines()]
    check(traces[0] == traces[1], 'observer changed console')
    first, last = (0x394c, 0x4b4c) if large else (0x324c, 0x384c)
    check([c[0] for c in calls] == [first, first, last, last], calls)
    check(calls[0][3] != calls[1][3] and [c[3] for c in calls[:2]] == [c[3] for c in calls[2:]],
          'missing distinct direct and callback continuations')
    top = report['symbols']['gates']['LEAFSP']
    check(all(start-low == 64 and top-256 <= low < start < top for _, start, low, _ in calls), calls)
    check(measured['peaks']['leaf']['bytes'] == max(top-c[2] for c in calls), measured)
    return dict(boot=boot, trace=trace, calls=[dict(entry=f'{pc:04X}', overhead=top-sp,
                used=sp-low, resume=f'{ret:04X}') for pc, sp, low, ret in calls], **measured)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'profile', 'source'):
        parser.add_argument('--'+key, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        hook = (fixtures/'banked-leaf-stack.h').read_text()
        plain, observer, meta = test.simulators(Path(tmp), args.source, hook)
        for carrier in ('compact', 'large'):
            large = carrier == 'large'
            with tempfile.TemporaryDirectory() as sdk:
                files = build(Path(sdk), args, large)
            for key in sorted(guest.expected_profiles()):
                print(carrier, key, file=sys.stderr, flush=True)
                results[carrier+'/'+key] = run(args.images/key, args, plain, observer, files, large)
    print(json.dumps(dict(simulators=meta, profiles=results), indent=2, sort_keys=True))
