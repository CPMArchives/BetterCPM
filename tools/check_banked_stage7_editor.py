#!/usr/bin/env python3
"""Drive stock CP/M 2.2 ED, RMAC and LINK on disposable Banked media."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_integration as test
from check_banked_calls import ROOT, check, digest
from check_banked_modules import expected_profiles
from check_banked_stage7_install import check_startup

SOURCE = [b' CSEG', b' LXI D,MSG', b' MVI C,9', b' CALL 5', b' JMP 0',
          b"MSG DB 'STAGE SEVEN OK',13,10,'$'", b' END']
MESSAGE = b'STAGE SEVEN OK'


class Session:
    def __init__(self, ansi, build):
        self.ansi, self.build = ansi, build

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.build:
            star = row(b'     : *')
            x(b'ED DEMO.ASM\r', star)
            x(b'I\r', row(b'    1:  '))
            for n, line in enumerate(SOURCE, 2):
                x(line+b'\r', row(f'{n:5}:  '.encode()))
            x(b'\x1a', star)
            x(b'E\r', prompt)
            for command, marker in [(b'RMAC DEMO', b'END OF ASSEMBLY'),
                                    (b'LINK DEMO', b'CODE SIZE    001C (0100-011B)')]:
                reply = x(command+b'\r', prompt)
                check(row(marker) in reply, (command, reply[-240:]))
        reply = x(b'DEMO\r', prompt)
        check(row(MESSAGE) in reply, reply[-300:])
        x(b'exit\r', b'System halted', b'System halted')


def run(work, args, key, inputs):
    image = args.images/key
    shutil.copytree(image, work/'disks')
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    report = json.loads((image/'map.json').read_text())
    disk = work/'disks/driveb.dsk'

    def copy(*paths):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, *paths], cwd=work, check=True)

    for name, path in inputs.items():
        copy(path, '31:'+name)
    boot = work/'disks/drivea.dsk'
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'source boot mismatch')
    traces = []
    for build in (True, False):
        if not build:
            saved = disk.read_bytes()
        session = Session(key.startswith('ansi'), build)
        _, trace, _, _ = test.console.run_console(work, args, report['split'], key, scenario=session)
        check(digest(boot.read_bytes()) == report['boot_sha256'], 'boot changed')
        if not build:
            check_startup(saved, disk.read_bytes())
        traces.append(trace)
    outputs = {}
    for ext in ('ASM', 'REL', 'COM'):
        name = 'DEMO.'+ext
        copy('31:'+name, name)
        data = (work/name).read_bytes()
        if ext == 'ASM':
            check(data.rstrip(b'\x1a') == b'\r\n'.join(SOURCE)+b'\r\n', ('saved source', data))
        elif ext == 'COM':
            program = bytes.fromhex('11 0B 01 0E 09 CD 05 00 C3 00 00')+MESSAGE+b'\r\n$'
            check(data == program.ljust(128, b'\x1a'), 'linked image')
        else:
            check(len(data) == 128, 'relocatable record')
        outputs[name] = digest(data)
    return dict(boot=report['boot_sha256'], outputs=outputs, traces=traces)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'simulator', 'rmac'):
        parser.add_argument('--'+key, required=True, type=Path)
    args = parser.parse_args()
    inputs = {'ED.COM': ROOT/'third_party/dri-ed/ED-CPM22-reference.COM',
              'RMAC.COM': args.rmac.resolve(), 'LINK.COM': ROOT/'third_party/dri-link/LINK.COM'}
    profiles = {}
    for key in sorted(expected_profiles(), reverse=True):
        print(key, file=sys.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            profiles[key] = run(Path(tmp), args, key, inputs)
    check(len({tuple(p['outputs'].values()) for p in profiles.values()}) == 1, 'output drift')
    print(json.dumps(dict(profiles=profiles, simulator=digest(args.simulator.read_bytes()),
                          inputs={k: digest(v.read_bytes()) for k, v in inputs.items()}),
                     indent=2, sort_keys=True))
