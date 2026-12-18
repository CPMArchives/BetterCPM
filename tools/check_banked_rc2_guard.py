#!/usr/bin/env python3
"""Exercise incomplete BIOS transfers before and after warm boot on RC2 disks."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from check_banked_stage7_install import check_startup


class Guard:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        for _ in range(2):
            reply = x(b'guard\r', prompt)
            check(row(b'Nine stale contexts rejected') in reply, reply[-320:])
        x(b'exit\r', b'System halted', b'System halted')


def trial(work, image, args):
    disks = work/'disks'
    shutil.copytree(image, disks)
    report = json.loads((disks/'map.json').read_text())
    bios = report['symbols']['gates']['BIOS']
    split = report['split']
    source = (test.FIXTURES/'banked-rc2-guard.mac').read_text()
    binary, _ = assemble(work, shutil.which('z80asm'), 'guard',
                         f'BIOS EQU {bios}\nSPLIT EQU {split}\n'+source, 256)
    (work/'guard.com').write_bytes(binary)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    b = disks/'driveb.dsk'
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', b, 'guard.com', '31:GUARD.COM'],
                   cwd=work, check=True)
    before = {p: p.read_bytes() for p in disks.glob('drive?.dsk')}
    check(len(before) == 16 and digest(before[disks/'drivea.dsk']) == report['boot_sha256'],
          'wrong image set')
    scenario = Guard(report['recovery']['variant'] == 'ansi')
    _, trace, _, _ = test.console.run_console(work, args, split, 'guard', scenario=scenario)
    check_startup(before.pop(b), b.read_bytes())
    for path, data in before.items():
        check(path.read_bytes() == data, path.name+' changed')
    return dict(boot=report['boot_sha256'], trace=trace, probe=digest(binary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('images', 'simulator'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    results = {}
    for key in sorted(expected_profiles()):
        with tempfile.TemporaryDirectory() as tmp:
            results[key] = trial(Path(tmp), args.images/key, args)
    print(json.dumps(dict(profiles=results, simulator=digest(args.simulator.read_bytes())),
                     indent=2, sort_keys=True))
