#!/usr/bin/env python3
"""Exercise cold installation choices without rebuilding or modifying a source disk."""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import check_banked_reference as reference
from check_banked_calls import check, digest
import install_banked as installer

BANNER = (b'BetterCP/M Banked 1.0   cpmsim random I/O\r\n'
          b'Try RANDOM, BIG, STAT MEM or EXIT.\r\n')
INFO = (b'Minimal B disk. Use EXIT to halt cpmsim.\r\n'
        b'RANDOM, BIG and STAT MEM require the demo B disk.\r\n')
COMMANDS = {'submit': None, 'direct': 'B0:INFO', 'disabled': ''}


class Session:
    def __init__(self, case):
        self.case = case

    def exercise(self, exchange):
        prompt = reference.console.prompt()
        message = {'submit': b'\r\nB31> B0:INFO\r\n' + INFO, 'direct': INFO, 'disabled': b''}
        exchange(b'', BANNER + message[self.case] + prompt)
        reply = exchange(b'info\r', prompt)
        check(reply.count(INFO) == 1 and BANNER not in reply and b'B0:INFO' not in reply,
              'startup repeated across warm return')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


class Limits:
    case = 'limits'

    def exercise(self, exchange):
        prompt = reference.console.prompt()
        exchange(b'', BANNER + prompt)
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
        exchange(b'b0:xl\r', b' \r\n\r\nFILE WILL NOT FIT\r\n' + prompt)
        exchange(b'big\r', b' \r\n62 KiB COM passed\r\n' + prompt)
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def faults(boot, parts):
    # Only the CRC case should fail on checksum alone. Make all other
    # malformed selections internally consistent to test admission.
    for name, index, value in [('crc', 126, None), ('signature', 0, 0), ('version', 4, 2),
                               ('mapper', 5, 2), ('ndr-abi', 6, 3), ('raw', 7, 0),
                               ('unit', 7, 4), ('map', 8, None), ('padding', 125, 1)]:
        raw = bytearray(boot)
        start = installer.OFFSET
        raw[start+index] = raw[start+index] ^ 1 if value is None else value
        if name != 'crc':
            struct.pack_into('<H', raw, start+126, crc_hqx(raw[start:start+126], 0xffff))
        yield name, bytes(raw), b'I]'
    raw = bytearray(boot)
    ndr = parts['ndr']
    raw[ndr['offset']:ndr['offset']+ndr['size']] = bytes(ndr['size'])
    yield 'missing-ndr', bytes(raw), b'!]'


def check_installer(source, work, original):
    """Host-side failures must leave no partial output or changes to the source."""
    dest = work / 'rejected'
    for unit, command in [(0, None), (4, None), (1, 'A' * 127), (2, 'A\rB')]:
        try:
            installer.install(source, dest, unit, command)
        except ValueError:
            check(not dest.exists(), 'rejected installation was published')
        else:
            raise AssertionError('invalid installation accepted')
    try:
        installer.install(source, source, 2, '')
    except FileExistsError:
        pass
    else:
        raise AssertionError('existing directory accepted')
    for key in ('reader', 'mapper', 'ccp', 'ndr', 'install'):
        report = json.loads((source / 'map.json').read_text())
        del report['components'][key]
        try:
            installer.select(original, report)
        except ValueError:
            continue
        raise AssertionError('accepted missing dependency ' + key)


def qualify(work, args, key, label, pins):
    source = args.images / key / label
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    original = before['drivea.dsk']
    check_installer(source, work, original)
    report = json.loads(before['map.json'])
    check(report['abi'] == int(key[-1]) and report['split'] == int(label, 16), 'wrong profile')
    check(report['bound'] == 0xfeB0 and report['common'] == 0xf900, 'common allocation changed')
    check(report['data_sha256'] == pins['data_sha256'], 'wrong reference data')
    transcripts = {}
    for unit in installer.UNITS:
        data = f'drive{"abcd"[unit]}.dsk'
        for case, command in COMMANDS.items():
            folder = work / f'{unit}-{case}'
            disks = folder / 'disks'
            installer.install(source, disks, unit, command)
            selected = (disks / 'drivea.dsk').read_bytes()
            check(selected[:installer.OFFSET] == original[:installer.OFFSET], 'fixed image changed')
            if command is None:
                check(selected[-256:] == original[-256:], 'unit change touched startup')
            if unit == 1:
                check(selected[:-256] == original[:-256], 'startup change touched unit')
            changed = json.loads((disks / 'map.json').read_text())
            check(installer.select(selected, changed) == selected, 'settings do not round-trip')
            check(changed['storage']['drives']['B']['unit'] == unit, 'wrong unit in map')
            _, trace, _, _ = reference.console.run_console(
                folder, args, int(label, 16), case, scenario=Session(case))
            check(transcripts.setdefault(case, trace) == trace, 'unit-dependent command output')
            check((disks / 'drivea.dsk').read_bytes() == selected, 'raw boot changed')
            target = pins['minimal']['after_sha256'] if case == 'submit' else pins['data_sha256']
            check(digest((disks / data).read_bytes()) == target, 'unexpected data writes')

    # Replace only the disposable data disk with the existing larger demo.
    folder = work / 'limits'
    disks = folder / 'disks'
    installer.install(source, disks, 3, '')
    raw = (disks / 'drivea.dsk').read_bytes()
    demo = (args.demo / key / label / 'driveb.dsk').read_bytes()
    (disks / 'drived.dsk').write_bytes(demo)
    _, trace, _, _ = reference.console.run_console(
        folder, args, int(label, 16), 'limits', scenario=Limits())
    check((disks / 'drivea.dsk').read_bytes() == raw and
          (disks / 'drived.dsk').read_bytes() == demo, 'limit trial wrote media')
    transcripts['limits'] = trace

    failures = {}
    for name, damaged, expected in faults(original, report['components']):
        folder = work / name
        disks = folder / 'disks'
        disks.mkdir(parents=True)
        (disks / 'drivea.dsk').write_bytes(damaged)
        (disks / 'driveb.dsk').write_bytes(before['driveb.dsk'])
        proc = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks'], cwd=folder,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=10)
        check(proc.returncode == 0 and expected + b'\r\nSystem halted' in proc.stdout
              and BANNER not in proc.stdout, f'{name} failed to stop: {proc.stdout[-220:]!r}')
        check((disks / 'drivea.dsk').read_bytes() == damaged and
              (disks / 'driveb.dsk').read_bytes() == before['driveb.dsk'], 'failed boot wrote media')
        failures[name] = expected.decode()
    check(before == {p.name: p.read_bytes() for p in source.iterdir()}, 'template changed')
    return dict(fixed_sha256=digest(original[:installer.OFFSET]), map_id=report['map_id'],
                loader_bytes=report['components']['install']['size'], failures=failures,
                transcripts=transcripts, starts=len(COMMANDS)*len(installer.UNITS)+1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True, help='fresh --installable builds, unit 1')
    parser.add_argument('--demo', type=Path, required=True, help='reference checker export')
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    control = reference.receipt('reference-build')
    check(digest(args.simulator.read_bytes()) == control['simulator_sha256'], 'simulator drift')
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        for key in ('abi1', 'abi2'):
            for label in ('8000', 'C000'):
                results[f'{key}/{label}'] = qualify(Path(folder) / key / label, args, key, label,
                                                   control['reference'][key]['profiles'][label])
    sources = {name: digest((reference.ROOT / name).read_bytes()) for name in
               ('src/banked/install.mac', 'tools/build_banked.py', 'tools/install_banked.py',
                'tools/check_banked_installation.py')}
    print(json.dumps(dict(sources=sources, profiles=results), indent=2))


if __name__ == '__main__':
    main()
