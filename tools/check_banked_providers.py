#!/usr/bin/env python3
"""Exercise multiple BRSX providers in the unmodified Stage 6 guest."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_modules as guest
from check_banked_calls import assemble, check, digest

test = guest.test


def fixtures(work, args):
    sdk = work/'sdk'
    shutil.copytree(guest.SDK, sdk)

    def run(*cmd):
        subprocess.run(cmd, cwd=sdk, check=True, stdout=subprocess.DEVNULL)

    client = (sdk/'client.mac').read_text()
    for name, service in [('COUNT', 'TICK'), ('DOUBLE', 'STEP'), ('LAST', 'LAST')]:
        (sdk/'use.mac').write_text(client.replace('TICK', service))
        run(args.assembler, '-fb', '-o'+name+'.COM', 'use.mac')
    for name in ('counter', 'double'):
        run(args.assembler, '-fb', '-o'+name+'.bin', name+'.mac')
    for name, service, file, code in [
        ('COUNTER', 'TICK', 'COUNTER', 'counter'), ('DOUBLE', 'STEP', 'DOUBLE', 'double'),
        ('COUNTER', 'ELSE', 'SAMENAME', 'double'), ('OTHER', 'STEP', 'SAMEID', 'counter'),
        ('DOUBLE', 'STEP', 'CHANGED', 'counter'), ('COUNTER', 'TICK', 'PINNED', 'counter'),
        *[(key, key, key, 'counter') for key in ('AB', 'AC', 'AD', 'AE', 'LAST', 'MORE')]
    ]:
        run(sys.executable, '-B', 'leaf.py', 'pack', name, service, code+'.bin', file+'.RSX',
            '--fixup', '1', *(['--cold'] if file == 'PINNED' else []))
    pair, _ = assemble(work, args.assembler, 'pair', (test.FIXTURES/'banked-pair.mac').read_text(), 256)
    files = {p.name: p.read_bytes() for p in sdk.iterdir() if p.suffix in ('.RSX', '.COM')}
    files['PAIR.COM'] = pair
    return files


class Session:
    def __init__(self, mode, ansi):
        self.mode, self.ansi = mode, ansi
        self.history = []

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ') + row(b'B31> ') if self.ansi else test.commands.prompt()

        def line(cmd, *messages):
            result = x(cmd.encode()+b'\r', prompt)
            for msg in messages:
                check(row(msg.encode()) in result, f'{cmd} missing {msg}: {result[-350:]!r}')
            self.history.append(cmd)
            return result

        ok, no = 'RSX updated', 'RSX rejected'
        absent = 'Service unavailable'
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.mode != 'mixed':
            line('RSX COUNTER.RSX', ok)
        line('RSX DOUBLE.RSX', ok)
        line('RSX /L', 'NDR ', 'TICK 1.0', 'STEP 1.0')
        line('RSX /U', no)
        line('RSX /U NDR', no)
        line('RSX /U NONE', no)
        if self.mode == 'pair':
            line('PAIR', 'Independent calls and retirement passed')
            line('COUNT', absent)
            line('DOUBLE', '0E counter')
            line('RSX /U', ok)
            line('DOUBLE', absent)
        elif self.mode == 'full':
            for key in ('AB', 'AC', 'AD', 'AE', 'LAST'):
                line('RSX '+key+'.RSX', ok)
            line('RSX /L', 'NDR ', 'TICK 1.0', 'STEP 1.0', 'AB   1.0', 'AC   1.0',
                 'AD   1.0', 'AE   1.0', 'LAST 1.0')
            line('LAST', '01 counter')
            line('RSX MORE.RSX', no)
            line('RSX DOUBLE.RSX R', no)
            line('RSX /U AC', ok)
            line('RSX MORE.RSX', no)
            line('LAST', '02 counter')
            line('RSX /U LAST', ok)
            line('LAST', absent)
            x(b'cold\r', test.recovery.HINT)
            x(b'\r', prompt)
            line('RSX MORE.RSX', ok)
        else:
            line('COUNT', '01 counter')
            line('DOUBLE', '02 counter')
            for name in ('SAMENAME', 'SAMEID', 'DOUBLE'):
                line('RSX '+name+'.RSX', no)
            line('RSX CHANGED.RSX R', no)
            line('RSX DOUBLE.RSX R', ok)
            line('COUNT', '02 counter')
            line('DOUBLE', '04 counter')
            line('RSX /U TICK', no if self.mode == 'mixed' else ok)
            line('COUNT', '03 counter' if self.mode == 'mixed' else absent)
            line('DOUBLE', '06 counter')
            line('RSX /U STEP', ok)
            line('DOUBLE', absent)
            if self.mode == 'mixed':
                line('COUNT', '04 counter')
        line('RSX /L', 'NDR ')
        line('BIG', '62 KiB COM passed')
        x(b'exit\r', b'System halted', b'System halted')


def run(work, args, image, files, mode):
    report = json.loads((image/'map.json').read_text())
    shutil.copytree(image, work/'disks')
    boot = work/'disks/drivea.dsk'
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'wrong input')
    if mode == 'mixed':
        with boot.open('r+b') as stream:
            stream.seek(report['rsx']['cold_record']*128)
            stream.write(files['PINNED.RSX'])
    before = boot.read_bytes()
    guest.add(work, args, report, files)
    scenario = Session(mode, report['recovery']['variant'] == 'ansi')
    _, trace, _, _ = test.console.run_console(work, args, report['split'], mode, scenario=scenario)
    check(boot.read_bytes() == before, 'boot disk changed')
    return dict(boot=digest(before), trace=trace, commands=len(scenario.history))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'simulator', 'images'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for name, value in vars(args).items():
        setattr(args, name, value.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        files = fixtures(Path(tmp), args)
    results = {}
    for key in sorted(guest.expected_profiles(), reverse=True):
        print('Testing '+key, file=sys.stderr)
        results[key] = {}
        for mode in ('pair', 'hot', 'mixed', 'full'):
            with tempfile.TemporaryDirectory() as tmp:
                results[key][mode] = run(Path(tmp), args, args.images/key, files, mode)
    print(json.dumps(dict(profiles=results, files={k: digest(v) for k, v in files.items()}),
                     indent=2, sort_keys=True))
