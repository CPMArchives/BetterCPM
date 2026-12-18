#!/usr/bin/env python3
"""Run independent, operator-controlled console and scratch-media BIOS cases."""
import argparse
import json
from pathlib import Path
import re
import shutil
import tempfile

import check_banked_compat as suite
from check_banked_calls import check, digest


class Controlled(suite.Session):
    def exercise(self, x):
        x(b'', suite.recovery.HINT)
        x(b'R', suite.recovery.MENU)
        x(b'M', b'\r\nB31> \rB31> _ \rB31> ')
        self.run_cases(x)

    cases = (468, 469, 424, 425, 426, 427, 431, 432, 433, 449, 450, 453, 454, 456, 458)

    def run_cases(self, x):
        x(b'b0:\r', suite.PROMPT)
        for n in self.cases:
            cmd = f'biostest /{n:04d}\r'.encode()
            if n in (468, 469):
                x(cmd, b'Run controlled console/logical-device tests (Y/N)? ')
                x(b'Y', b'Type one uppercase K now: ')
                answer = x(b'K', suite.PROMPT)
            else:
                x(cmd, b'Enter its configured drive letter, or Q to skip (B-P or Q): ')
                x(b'E', b'scratch disk empty. Continue (Y/N)? ')
                answer = x(b'Y', suite.PROMPT)
            line = re.search(rb'^%04d +([PFOE-]) +[A-Z] +([^\r\n]*)' % n, answer, re.M)
            check(line, answer[-450:])
            self.results[f'{n:04d}'] = line[0].decode()
        x(b'exit\r', b'\r\nSystem halted', b'System halted')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('workspace','suite','images','simulator'):
        p.add_argument('--'+arg, type=Path, required=True)
    args = p.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    args.assembler = shutil.which('z80asm')
    results = {}
    for split in ('8000','C000'):
        image = args.images/'basic'/suite.build.LETTERS/'abi2'/split
        report = json.loads((image/'map.json').read_text())
        scenario = Controlled('BIOSTEST')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            binary = suite.seed(work, args, 'BIOSTEST', image, report)
            disk = work/'disks/drivee.dsk'
            check(disk.read_bytes() == b'\xe5'*368640, 'scratch E not blank')
            _, trace, _, _ = suite.reference.console.run_console(work,args,report['split'],'controlled',scenario=scenario)
            check(digest((work/'disks/drivea.dsk').read_bytes()) == report['boot_sha256'], 'boot changed')
            results[split] = dict(binary=binary, boot=report['boot_sha256'], trace=trace, cases=scenario.results)
    print(json.dumps(results, indent=2, sort_keys=True))
