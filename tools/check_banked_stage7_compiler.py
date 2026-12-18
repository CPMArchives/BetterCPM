#!/usr/bin/env python3
"""Compile, link and check a random-access ledger with BASCOM and L80 on disposable Banked media."""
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

SOURCE = (ROOT/'tools/fixtures/banked-ledger.bas').read_bytes().splitlines()


class Session:
    def __init__(self, ansi, build, damaged):
        self.ansi, self.build, self.damaged = ansi, build, damaged

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.build:
            for command in (b'BASCOM =LEDGER/O', b'L80 LEDGER,BOOK/N/E'):
                reply = x(command+b'\r', prompt)
                marker = b'00000 Fatal Error(s)' if command.startswith(b'BASCOM') else b'Link-80'
                check(row(marker) in reply, reply[-350:])
        x(b'BOOK\r', row(b'MODE? '))
        mode = b'W' if self.build else b'R'
        # Acknowledge the runtime echo before sending Return.
        x(mode, mode+b'\x1b[24;8H' if self.ansi else mode)
        reply = x(b'\r', prompt)
        marker = b'BAD RECORD 65 ' if self.damaged else b'LEDGER OK'
        check(row(marker) in reply, reply[-350:])
        if self.damaged:
            check(row(b'LEDGER OK') not in reply, 'accepted damaged ledger')
        x(b'exit\r', b'System halted', b'System halted')


def run(work, args, key, inputs):
    image = args.images/key
    shutil.copytree(image, work/'disks')
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    report = json.loads((image/'map.json').read_text())
    disk = work/'disks/driveb.dsk'

    def copy(*paths):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disk, *paths], cwd=work, check=True)

    # Reclaim the oversized COM fixture on the private test disk.
    subprocess.run(["cpmrm", "-f", "banked", disk, "0:xl.com"], cwd=work, check=True)
    for name, path in inputs.items():
        copy(path, '31:'+name)
    source = b'\r\n'.join(SOURCE)+b'\r\n\x1a'
    (work/'LEDGER.BAS').write_bytes(source)
    copy(work/'LEDGER.BAS', '31:LEDGER.BAS')
    boot = work/'disks/drivea.dsk'
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'source boot mismatch')
    traces = {}
    for case in ('build', 'damaged', 'restored'):
        if case == 'damaged':
            snapshot = disk.read_bytes()
            record = b'065B'+b'N'*124
            check(snapshot.count(record) == 1, 'cannot locate record 65')
            disk.write_bytes(snapshot.replace(record, b'065X'+record[4:]))
        elif case == 'restored':
            disk.write_bytes(snapshot)
        saved = disk.read_bytes()
        session = Session(key.startswith('ansi'), case == 'build', case == 'damaged')
        _, trace, _, _ = test.console.run_console(work, args, report['split'], key, scenario=session)
        check(digest(boot.read_bytes()) == report['boot_sha256'], 'boot changed')
        if case != 'build':
            check_startup(saved, disk.read_bytes())
        traces[case] = trace
    outputs = {}
    for ext in ('REL', 'COM', 'DAT'):
        name = 'BOOK.COM' if ext == 'COM' else 'LEDGER.'+ext
        copy('31:'+name, name)
        data = (work/name).read_bytes()
        if ext == 'DAT':
            expected = b''.join(f'{i:03d}'.encode() + (b'B' if i in (1,65,129) else b'A')
                                + bytes([65+i%26])*124 for i in range(1,130))
            check(data == expected, 'ledger record mismatch')
        check(len(data) > 0, 'empty '+name)
        outputs[name] = digest(data)
    return dict(boot=report['boot_sha256'], source=digest(source), outputs=outputs, traces=traces)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'simulator', 'compiler'):
        parser.add_argument('--'+key, required=True, type=Path)
    args = parser.parse_args()
    inputs = {name: args.compiler.resolve()/name for name in
              ('BASCOM.COM', 'L80.COM', 'OBSLIB.REL')}
    profiles = {}
    for key in sorted(expected_profiles(), reverse=True):
        print(key, file=sys.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            profiles[key] = run(Path(tmp), args, key, inputs)
    check(len({tuple(p['outputs'].values()) for p in profiles.values()}) == 1, 'output drift')
    print(json.dumps(dict(profiles=profiles, simulator=digest(args.simulator.read_bytes()),
                          inputs={k: digest(v.read_bytes()) for k, v in inputs.items()}),
                     indent=2, sort_keys=True))
