#!/usr/bin/env python3
"""Run the independent CP/M 2.2 suite on disposable mapped cpmsim images."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import build_banked as build
import check_banked_recovery_console as recovery
import check_banked_reference as reference
from check_banked_calls import check, digest

# Minimum coverage of the checked suite version. A missing group is a failure.
PROGRAMS = dict(BDOSTEST=56, BIOSTEST=5, CCPTEST=12, CONSTEST=10, CPUTEST=2,
                DIRTEST=49, DISKTEST=7, ECOTEST=1, ENTRYTST=25, ERRTEST=5,
                FILETEST=28, RANDTEST=39)
PROMPT = b'\r\nB0> \rB0> _ \rB0> '


class Session:
    def __init__(self, program):
        self.program = program
        self.results = {}

    def record(self, transcript):
        rows = re.findall(rb'^([0-9]{4}) +([PFOE-]) +[A-Z] +', transcript, re.M)
        for item, status in rows:
            key = item.decode()
            check(key not in self.results, f'{self.program}: repeated item {key}')
            self.results[key] = status.decode()
        check(rows and b'Summary:' in transcript and b'Failed items:' not in transcript
              and all(status not in (b'F', b'E') for _, status in rows),
              f'{self.program}: {transcript[-750:]!r}')

    def exercise(self, exchange):
        exchange(b'', recovery.HINT)
        exchange(b'R', recovery.MENU)
        exchange(b'M', b'\r\nB31> \rB31> _ \rB31> ')
        exchange(b'b0:\r', PROMPT)
        if self.program == 'CONSTEST':
            # Answer only when both the emitted bytes and the reported
            # expectation agree with the independently specified specimen.
            cases = [b' [A]', b' [$]', b' [F9ADDR]', b' [LEFT]', b' [X]', b' []',
                     b'\r\nA\r\nB'] + [b'\r\nA       B'] * 3
            for number, specimen in enumerate(cases, 52):
                output = exchange(f'constest /{number:04d}\r'.encode(), b'(Y/N; no Enter) ')
                check(b'OBSERVED:' + specimen + b'\r\nEXPECTED:' + specimen in output,
                      f'console {number}: {output[-240:]!r}')
                self.record(exchange(b'Y', PROMPT))
                check(self.results.get(f'{number:04d}') == 'P', 'wrong console item')
        else:
            self.record(exchange(self.program.encode() + b' /safe\r', PROMPT))
        check(list(self.results.values()).count('P') >= PROGRAMS[self.program],
              f'{self.program}: incomplete pass set {self.results}')
        exchange(b'exit\r', b'\r\nSystem halted', b'System halted')


def seed(work, args, program, source, report):
    """Reset all media for each utility, including the write and full-disk probes."""
    disks = work / 'disks'
    disks.mkdir()
    for path in source.glob('drive?.dsk'):
        shutil.copyfile(path, disks / path.name)
    builder = build.Builder(args.workspace, work, args.assembler)
    builder.write_diskdefs()
    payload = args.suite / 'runtime-payload'
    binary = args.suite / 'build' / (program + '.COM')

    def put(letter, file, name):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', disks / f'drive{letter}.dsk',
                        file, name], check=True, cwd=work)

    for file in sorted(payload.glob('BT*.DAT')):
        put('b', file, '0:' + file.name)
    put('b', payload / 'BTUSR.DAT', '1:BTUSR.DAT')
    subprocess.run(['cpmchmod', '-f', 'banked', disks / 'driveb.dsk', '0444', '0:BTRO.DAT'],
                   cwd=work, check=True)
    put('b', binary, '0:' + binary.name)
    if program == 'BDOSTEST':
        for name in ('BDSA.TMP', 'BDSB.TMP'):
            put('b', binary, '0:' + name)
    # Function 13 selects A. The default DMA test needs a real directory match.
    # A is the second CCS slice of unit 15, never the raw boot image.
    size = builder.format.image_bytes
    unit = disks / 'drivep.dsk'
    raw = unit.read_bytes()
    check(len(raw) == 2*size and report['storage']['drives']['A']['first_track'] == 80,
          'unexpected CCS slices')
    (disks / 'slice.dsk').write_bytes(raw[size:])
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/slice.dsk',
                    payload / 'BTONE.DAT', '0:BTONE.DAT'], check=True, cwd=work)
    unit.write_bytes(raw[:size] + (disks / 'slice.dsk').read_bytes())
    (work / 'cross').write_bytes((b'BFILE-000 ' * 13)[:128])
    put('c', 'cross', '0:BTBFILE.DAT')
    # 165 free 2 KiB blocks on a blank CCS volume. Leave no block to
    # extend BTFULL after record 127, while retaining its last marker.
    (work / 'full').write_bytes(bytes(127*128) + b'FULL-127'.ljust(128, b'\0'))
    put('d', 'full', '0:BTFULL.DAT')
    (work / 'fill').write_bytes(bytes(157*2048))
    put('d', 'fill', '0:BTFILL.DAT')
    return digest(binary.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    for name in ('images', 'suite', 'simulator'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key in vars(args):
        setattr(args, key, Path(getattr(args, key)).resolve())
    outputs = {}
    passes = {}
    for split in (0x8000, 0xc000):
        source = args.images / 'basic' / build.LETTERS / 'abi2' / f'{split:04X}'
        report = json.loads((source / 'map.json').read_text())
        check(report['split'] == split and report['abi'] == 2 and
              report['boot_sha256'] == digest((source / 'drivea.dsk').read_bytes()) and
              report['data_sha256'] == digest((source / 'driveb.dsk').read_bytes()), 'image drift')
        results = {}
        passed = set()
        for program in PROGRAMS:
            session = Session(program)
            with tempfile.TemporaryDirectory() as folder:
                work = Path(folder)
                binary = seed(work, args, program, source, report)
                _, trace, _, _ = reference.console.run_console(work, args, split, program, scenario=session)
                check(digest((work / 'disks/drivea.dsk').read_bytes()) == report['boot_sha256'],
                      'raw boot medium changed')
            ids = sorted(k for k, v in session.results.items() if v == 'P')
            check(passed.isdisjoint(ids), 'duplicate ledger credit')
            passed.update(ids)
            check(passes.setdefault(program, ids) == ids, f'{program}: different coverage across splits')
            results[program] = dict(binary=binary, trace=trace, passed=len(ids))
        outputs[f'{split:04X}'] = dict(boot=report['boot_sha256'], count=len(passed), programs=results)
    payload = {p.name: digest(p.read_bytes()) for p in sorted((args.suite / 'runtime-payload').glob('BT*.DAT'))}
    print(json.dumps(dict(simulator=digest(args.simulator.read_bytes()), payload=payload,
                          profiles=outputs, passed=passes),
                     indent=2))


if __name__ == '__main__':
    main()
