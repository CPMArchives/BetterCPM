#!/usr/bin/env python3
"""Inject controller failures on private E media in a temporary cpmsim build."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace

import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from check_banked_stage7_capacity import Probe
from check_banked_stage7_install import check_startup


def instrument(work, source):
    tree = work/'source'
    for folder in ('z80core', 'iodevices', 'cpmsim/srcsim', 'cpmsim/srctools'):
        shutil.copytree(source/folder, tree/folder)
    io = tree/'cpmsim/srcsim/simio.c'
    original = io.read_text()
    hook = (test.FIXTURES/'banked-bios-retry.h').read_text()
    marker = 'if (lseek(*disks[drive].fd, pos, SEEK_SET)'
    check(original.count(marker) == 1, 'cpmsim controller changed')
    io.write_text(original.replace(marker, hook+'\n\t'+marker))
    plain, _, provenance = test.simulators(work, tree)
    return plain, dict(simio=digest(original.encode()), hook=digest(hook.encode()), cpu=provenance['cpu'])


def trial(work, image, simulator):
    disks = work/'disks'
    shutil.copytree(image, disks)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    report = json.loads((disks/'map.json').read_text())
    split = report['split']
    bios = report['symbols']['gates']['BIOS']
    source = (test.FIXTURES/'banked-bios-retry.mac').read_text()
    binary, _ = assemble(work, shutil.which('z80asm'), 'retry',
                         f'BIOS EQU {bios}\nSPLIT EQU {split}\n'+source, 256)
    (work/'retry.com').write_bytes(binary)
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disks/'driveb.dsk',
                    'retry.com', '31:RETRY.COM'], cwd=work, check=True)
    disk = disks/'drivee.dsk'
    original = disk.read_bytes()
    check(original == b'\xe5'*368640, 'blank E required')
    disk.write_bytes(b'1'*128+b'2'*128+original[256:])
    before = {p.name: digest(p.read_bytes()) for p in disks.glob('*.dsk')}
    check(before['drivea.dsk'] == report['boot_sha256'], 'boot mismatch')
    data = (disks/'driveb.dsk').read_bytes()
    scenario = Probe(report['recovery']['variant'] == 'ansi', b'RETRY\r', b'BIOS retry passed')
    _, trace, _, _ = test.console.run_console(work, SimpleNamespace(simulator=simulator),
                                              split, 'bios-retry', scenario=scenario)
    check_startup(data, (disks/'driveb.dsk').read_bytes())
    steps = [(0, 5), (0, 0)]+[(0, 5), (0, 0), (1, 6), (0, 0), (1, 0), (0, 0)]*3
    log = (work/'physical.log').read_text().splitlines()
    check(len(log) == len(steps), ('controller commands', [r[:7] for r in log]))
    previous = b'2'
    updates = iter([b'A', b'B', b'C'])
    for line, step in zip(log, steps):
        command, error, data = line.split()
        check((int(command), int(error)) == step, 'command sequence')
        check(bytes.fromhex(data) == b'1'*128+previous*128, 'intermediate sector damage')
        if step == (1, 0):
            previous = next(updates)
    check(disk.read_bytes() == b'1'*128+b'C'*128+original[256:], 'unexpected E write')
    for name, value in before.items():
        if name not in ('driveb.dsk', 'drivee.dsk'):
            check(digest((disks/name).read_bytes()) == value, name+' changed')
    return dict(boot=before['drivea.dsk'], probe=digest(binary), trace=trace,
                controller=digest((work/'physical.log').read_bytes()), media=digest(disk.read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--images', required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        simulator, inputs = instrument(root, args.source)
        results = {key: trial(root/key, args.images/key, simulator) for key in sorted(expected_profiles())}
    print(json.dumps(dict(inputs=inputs, profiles=results), indent=2, sort_keys=True))
