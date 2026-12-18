#!/usr/bin/env python3
"""Measure service calls and warm checks on unmodified Stage 6 images."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import check_banked_packages as packages
from check_banked_calls import check, digest

guest = packages.guest
test = guest.test
hook = test.FIXTURES/'banked-rsx-time.h'


def instrument(work, source, observer=hook):
    anchor = '    bc_bank = selbnk;'
    header = test.stacks.HEADER.read_text()
    check(header.count(anchor) == 1, 'stack observer changed')
    (work/'cpmsim_stack_trace.h').write_text(header.replace(anchor, anchor+'\n'+observer.read_text()))
    builder = work/test.stacks.BUILDER.name
    shutil.copyfile(test.stacks.BUILDER, builder)
    result = subprocess.run([sys.executable, '-B', builder, source, '--output', work/'timed'],
                            check=True, capture_output=True, text=True)
    return Path(json.loads(result.stdout)['binary'])


def check_updates(work, args):
    """Run the assembled loops, including the length and pointer contract."""
    src = guest.ROOT/'src/banked'
    reference = (src/'crc.inc').read_text().replace('CRC16', 'BITCRC')
    update = guest.base.section((src/'rsx-leaf.mac').read_text(), 'CRC16:', 'OP:')
    source = (test.FIXTURES/'banked-rsx-crc.mac').read_text()
    code, labels = packages.assemble(work, args.assembler, 'compare',
                                    source+reference+update+'        END\n', 256)
    (work/'disks').mkdir()
    (work/'check.bin').write_bytes(b'\xff\x00\x01'+code)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', 'check.bin'],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=15)
    marker = f"HALT Op-Code reached at 0x{labels['PASSED']:04x}".encode()
    check(run.returncode == 0 and marker.lower() in run.stdout.lower(),
          f'CRC update probe failed: {run.stdout[-300:]!r}')
    cut = labels['CRC16']-256
    return code[cut:], code[labels['BITCRC']-256:cut]


def validate(image, routine):
    info = json.loads((image/'map.json').read_text())
    disk = (image/'drivea.dsk').read_bytes()
    check(digest(disk) == info['boot_sha256'], f'{image}: boot disk changed')
    leaf = info['components']['leaf-engine']
    engine = disk[leaf['offset']:leaf['offset']+leaf['size']]
    check(digest(engine) == leaf['sha256'] and routine in engine,
          f'{image}: unexpected engine or CRC')
    return info


class Calls:
    def __init__(self, image, carrier):
        self.ansi = image['recovery']['variant'] == 'ansi'
        self.carrier = carrier

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        check(row(b'RSX updated') in x(b'RSX '+self.carrier.encode()+b'\r', prompt), 'install')
        for message in (b'01 counter', b'02 counter'):
            check(row(message) in x(b'COUNT\r', prompt), 'counter result')
        x(b'exit\r', b'System halted', b'System halted')


def measure(args, binary, image, info, files, carrier):
    traces = []
    for cpu in (args.simulator, binary):
        runtime = SimpleNamespace(profile=args.profile, assembler=args.assembler, simulator=cpu)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            shutil.copytree(image, work/'disks')
            guest.add(work, runtime, info, {k: files[k] for k in (carrier, 'COUNT.COM')})
            _, trace, _, _ = test.console.run_console(
                work, runtime, info['split'], 'timing', scenario=Calls(info, carrier))
            traces.append(trace)
            if cpu == binary:
                events = [tuple(map(int, line.split())) for line in
                          (work/'service.trace').read_text().splitlines()]
    check(traces[0] == traces[1], 'observer changed guest output')
    indices = [i for i, event in enumerate(events) if event[0] == 4]
    check(len(indices) == 2 and all(i+1 < len(events) and events[i+1][0] == 16 for i in indices),
          f'expected two calls followed by warm checks, got {events}')
    return dict(trace=trace, calls=[events[i][1] for i in indices],
                warm=[events[i+1][1] for i in indices])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ('images', 'profile', 'source', 'simulator'):
        parser.add_argument('--'+opt, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--control', type=Path, help='comparison images with the bit loop')
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    for name, value in vars(args).items():
        if value is not None:
            setattr(args, name, value.resolve())
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        binary = instrument(work, args.source)
        files = packages.fixtures(work, args)
        current, original = check_updates(work, args)
        carriers = ('COUNTER.RSX', 'FULL.RSG')
        for key in sorted(guest.expected_profiles()):
            def run(root, routine):
                image = root/key
                info = validate(image, routine)
                return dict(boot=info['boot_sha256'], **{
                    name: measure(args, binary, image, info, files, name) for name in carriers})

            result = results[key] = dict(current=run(args.images, current))
            if args.control:
                result['control'] = run(args.control, original)
                for name in carriers:
                    before, after = (result[k][name] for k in ('control', 'current'))
                    check(before['trace'] == after['trace'], f'{key} {name} changed output')
                    for field in ('calls', 'warm'):
                        check(max(after[field]) < min(before[field]), f'{key} {name} {field}')
    print(json.dumps(dict(units='Z80 T-states', profiles=results, crc_states=65536,
                          simulator=digest(args.simulator.read_bytes()),
                          observer=digest(hook.read_bytes()),
                          fixtures={k: digest(files[k]) for k in (*carriers, 'COUNT.COM')}),
                     indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
