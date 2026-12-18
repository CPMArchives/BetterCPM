#!/usr/bin/env python3
"""Compare disk reset hints on disposable stock and Banked cpmsim images."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from test_z80pack_sysgen_install import session


def decode(reply):
    plain = re.sub(rb'\x1b\[[0-9;]*H', b'', reply)
    match = re.search(rb'RESET13 ([0F]{9})', plain)
    check(match, plain[-300:])
    return match[1].decode()


class Probe:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        self.result = decode(x(b'RESET13\r', prompt))
        batch = x(b'SUBMIT RESETJOB\r', prompt)
        check(decode(batch) == self.result, 'batch result changed')
        resumed = row(b'BATCH RESUMED') if self.ansi else b'\r\nBATCH RESUMED\r\n'
        check(batch.find(resumed) > batch.index(row(b'RESET13 '+self.result.encode())),
              'SUBMIT failed to resume')
        x(b'exit\r', b'System halted', b'System halted')


def run(work, args, key, binary):
    disks = work/'disks'
    boot = disks/'drivea.dsk'
    b = disks/'driveb.dsk'
    stock = key == 'stock'
    if stock:
        disks.mkdir()
        shutil.copyfile(args.stock, boot)
        b.write_bytes(b'\xe5'*256256)
    else:
        shutil.copytree(args.images/key, disks)
        shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
        info = json.loads((disks/'map.json').read_text())
        check(digest(boot.read_bytes()) == info['boot_sha256'], key)
    (work/'probe').write_bytes(binary)
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'ibm-3740' if stock else 'banked',
                    boot if stock else b, 'probe', ('0:' if stock else '31:')+'RESET13.COM'],
                   cwd=work, check=True)
    if stock:
        trace = session(args.simulator, disks, [(b'RESET13\r', b'A>', 10),
                        (b'BYE\r', b'System halted', 10)], initial_prompt=b'A>')
        return decode(trace)
    (work/'job').write_bytes(b'RESET13\r\nECHO BATCH RESUMED\r\n\x1a')
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', b, 'job', '31:RESETJOB.SUB'],
                   cwd=work, check=True)
    probe = Probe(key.startswith('ansi'))
    test.console.run_console(work, args, info['split'], key, scenario=probe)
    check(digest(boot.read_bytes()) == info['boot_sha256'], 'boot changed')
    return dict(codes=probe.result, batch_resumed=True, boot=info['boot_sha256'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ('stock', 'images', 'simulator'):
        p.add_argument('--'+opt, type=Path, required=True)
    args = p.parse_args()
    args.simulator = args.simulator.resolve()
    source = (test.FIXTURES/'banked-reset13.mac').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        binary, _ = assemble(Path(tmp), shutil.which('z80asm'), 'probe', source, 256)
    results = {}
    for key in ['stock']+sorted(expected_profiles()):
        with tempfile.TemporaryDirectory() as tmp:
            results[key] = run(Path(tmp), args, key, binary)
    check(results['stock'] == '000FF00F0', 'stock control drift')
    check(all(results[k]['codes'] == '000000000' for k in expected_profiles()), 'Banked reset drift')
    print(json.dumps(dict(profiles=results, probe=digest(binary), simulator=digest(args.simulator.read_bytes()),
                          stock=digest(args.stock.read_bytes())), indent=2, sort_keys=True))
