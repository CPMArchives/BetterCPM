#!/usr/bin/env python3
"""Exercise a paired MCON and TCAP change, including damaged source media."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import check_banked_modules as guest
from check_banked_calls import assemble, check, digest

test = guest.test
row = test.commands.ROW


class Switch:
    def __init__(self, report, disk):
        self.disk = disk
        self.slot = report['components'].get('ansi')
        self.steps = []

    def exercise(self, x):
        plain = test.commands.prompt()
        ansi = row(b'B31> _ ')+row(b'B31> ')
        start = b'\x1b[24;1H'
        bold = start+b'\x1b[0;7m'+row(b'B31> ')[len(start):]+b'\x1b[0m'
        styled = bold+b'_\x1b[24;7H \x1b[24;8H'+bold
        basic, full = b'Basic console', b'ANSI console, TCAP 2.0'
        fail = b'Monitor request rejected'

        def line(command, mark, expect=b''):
            reply = x(command+b'\r', mark)
            rendered = expect if mark == plain else row(expect)
            check(rendered in reply, f'{command}: {reply[-450:]!r}')
            self.steps.append([command.decode(), expect.decode()])

        x(b'', test.recovery.HINT)
        x(b'\r', ansi if self.slot else plain)
        if self.slot:
            line(b'MONITOR', ansi, full)
            line(b'OWNER', ansi, b'Ownership checked')
            line(b'PROMPT $B$D$U>', styled)
            # Damage the on-disk candidate after boot. Rejection must leave
            # the active parser, capability operations and prompt untouched.
            offset = self.slot['offset']+self.slot['size']-1
            with self.disk.open('r+b', buffering=0) as disk:
                disk.seek(offset)
                old = disk.read(1)
                disk.seek(offset)
                disk.write(bytes([old[0]^1]))
                try:
                    line(b'MONITOR ANSI', styled, fail)
                    line(b'MONITOR', styled, full)
                    line(b'MONITOR BASIC', plain, basic)
                    line(b'MONITOR ANSI', plain, fail)
                    line(b'MONITOR', plain, basic)
                finally:
                    disk.seek(offset)
                    disk.write(old)
            line(b'MONITOR ANSI', styled, full)
            line(b'MONITOR ANSI', styled, full)
            line(b'BIG', styled, test.commands.BIG)
            line(b'PROMPT', ansi)
            line(b'MONITOR BASIC', plain, basic)
        else:
            line(b'MONITOR ANSI', plain, fail)
            line(b'OWNER', plain, b'Ownership checked')
        line(b'MONITOR', plain, basic)
        line(b'DIR C0:', plain)
        line(b'BIG', plain, test.commands.BIG)
        x(b'exit\r', b'System halted', b'System halted')


def trial(work, image, args):
    report = json.loads((image/'map.json').read_text())
    shutil.copytree(image, work/'disks')
    boot = work/'disks/drivea.dsk'
    source = (test.FIXTURES/'banked-monitor.mac').read_text()
    probe, _ = assemble(work, args.assembler, 'owner', source, 256)
    guest.add(work, args, report, {'OWNER.COM': probe})
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'input changed')
    run = Switch(report, boot)
    _, trace, _, _ = test.console.run_console(work, args, report['split'], 'monitor', scenario=run)
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'boot not restored')
    return dict(boot=report['boot_sha256'], trace=trace, checks=run.steps)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'simulator', 'images'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for name, value in vars(args).items():
        setattr(args, name, value.resolve())
    results = {}
    for key in sorted(guest.expected_profiles()):
        with tempfile.TemporaryDirectory() as tmp:
            results[key] = trial(Path(tmp), args.images/key, args)
    print(json.dumps(results, indent=2, sort_keys=True))
