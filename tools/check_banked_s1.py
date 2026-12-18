#!/usr/bin/env python3
"""Compare reserved directory byte 13 after Make and dirty Close to stock CP/M."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_integration as test
from check_banked_calls import assemble, check, digest, ROOT
from check_banked_modules import expected_profiles
from test_z80pack_sysgen_install import session


class Probe:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        check(row(b'Files closed') in x(b'PROBE\r', prompt), 'probe failed')
        x(b'exit\r', b'System halted', b'System halted')


def entry(data, user, stem):
    needle = bytes([user])+stem+b'DAT'
    offsets = [i for i in range(0, len(data), 32) if data.startswith(needle, i)]
    check(len(offsets) == 1, stem)
    return offsets[0]


def trial(work, args, key, binary):
    disks = work/'disks'
    if key == 'stock':
        disks.mkdir()
        disk = disks/'drivea.dsk'
        shutil.copyfile(args.stock, disk)
        fmt, user = 'ibm-3740', 0
    else:
        shutil.copytree(args.images/key, disks)
        shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
        disk = disks/'driveb.dsk'
        fmt, user = 'banked', 31
    boot = digest((disks/'drivea.dsk').read_bytes())
    files = [('PROBE.COM', binary), ('PROBEOLD.DAT', b'O'*128)]
    if key != 'stock':
        long_file = b''.join(bytes([i])*128 for i in range(129))
        files.append(('LONGFILE.DAT', long_file))
    for name, data in files:
        (work/'seed').write_bytes(data)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', fmt, disk, 'seed', f'{user}:{name}'],
                       cwd=work, check=True)
    raw = bytearray(disk.read_bytes())
    raw[entry(raw, user, b'PROBEOLD')+13] = 23
    disk.write_bytes(raw)
    if key == 'stock':
        trace = session(args.simulator, disks, [(b'PROBE\r', b'A>', 10),
                        (b'BYE\r', b'System halted', 10)], work/'trace', initial_prompt=b'A>')
        check(b'Files closed' in trace, 'stock probe failed')
    else:
        test.console.run_console(work, args, int(key.split('/')[-1], 16), key,
                                 scenario=Probe(key.startswith('ansi')))
        check(boot == digest((disks/'drivea.dsk').read_bytes()), 'boot disk changed')
    raw = disk.read_bytes()
    result = {}
    for stem in (b'PROBENEW', b'PROBEOLD'):
        at = entry(raw, user, stem)
        check(raw[at+15] == 1 and raw[at+16], 'missing data record')
        result[stem.decode()] = raw[at+13]
    record = dict(boot=boot, s1=result, probe=digest(binary))
    if key != 'stock':
        at = entry(raw, user, b'LONGFILE')
        check(raw[at+12:at+16] == bytes([1, 0, 0, 1]), 'grouped extent metadata')
        subprocess.run(['cpmcp', '-T', 'raw', '-f', fmt, disk, '31:LONGFILE.DAT', 'after'],
                       cwd=work, check=True)
        data = (work/'after').read_bytes()
        check(data == b'Z'*128+long_file[128:], 'backward write truncated later records')
        record['grouped'] = digest(data)
    return record


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('stock', 'simulator', 'images'):
        p.add_argument('--'+key, type=Path, required=True)
    args = p.parse_args()
    args.simulator = args.simulator.resolve()
    ref = json.loads((ROOT/'third_party/dri-ed/provenance.json').read_text())['reference_binary']
    check(digest(args.stock.read_bytes()) == ref['disk_sha256'], 'stock image identity')
    results = {}
    for key in ['stock']+sorted(expected_profiles()):
        with tempfile.TemporaryDirectory() as tmp:
            source = 'GROUPED EQU %d\n' % (key != 'stock') + (test.FIXTURES/'banked-s1.mac').read_text()
            binary, _ = assemble(Path(tmp), shutil.which('z80asm'), 'probe', source, 256)
            results[key] = trial(Path(tmp), args, key, binary)
        print(key, results[key]['s1'], file=sys.stderr)
    print(json.dumps(dict(profiles=results), indent=2, sort_keys=True))
    check(results['stock']['s1'] == {'PROBENEW': 0, 'PROBEOLD': 23}, 'stock result')
    check(all(v['s1'] == results['stock']['s1'] for v in results.values()), 'S1 mismatch')
