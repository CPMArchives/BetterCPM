#!/usr/bin/env python3
"""Measure isolated monitor and Function 182 gates on the pinned cpmsim model."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from check_banked_calls import ROOT, ORIGIN, assemble, check, digest, provider

DATA = ROOT / 'docs/engineering/evidence/2.0-bank-services'
REGIONS = ('GATE', 'TABLES', 'ADAPTERS', 'OUTER', 'ECHO', 'LEAF', 'PRINT', 'REJECT',
           'GET', 'COLD', 'DATA0', 'FACTS', 'XSTACK', 'WINDOW', 'BOUND')
FILES = ('rsx/echo.mac', 'rsx/fdf.mac', 'rsx/testsvc.mac', 'rsx/compact/ansi.mac',
         'rsx/compact/ansi-host.inc', 'system/rsxresol.mac', 'utilities/common/tcap2.inc')


def source(name):
    return (ROOT / 'src' / name).read_text()


def build(work, args, timer, *, layout=None):
    def asm(name, text, base):
        return assemble(work, args.assembler, name, text, base)

    if layout:
        gates, sym, regions = layout.common, layout.sym, layout.regions
    else:
        gates, sym, regions = service_gates(asm, timer)
    return exercise(work, args, timer, asm, gates, sym, regions, layout)


def service_gates(asm, timer):
    text = (DATA / 'gates.mac').read_text()
    if timer:
        # Test-only waits at the deepest exchange push, immediately
        # after a bank change and with the foreign buffer selected.
        for before in ('PUSH HL\n        LD HL,(TRIAL)', 'OUT (MMU),A\n        POP AF',
                       'OUT (MMU),A\n        LDIR'):
            check(before in text, 'interrupt site changed')
            text = text.replace(before, before.replace('\n', '\n        HALT\n'), 1)
    gates, sym = asm('gates', text, ORIGIN)
    return gates, sym, REGIONS


def exercise(work, args, timer, asm, gates, sym, regions, layout):
    check(sym['GATE'] == ORIGIN and sym['ADAPTERS'] == ORIGIN + 895, 'audit drift')
    check(sym['BOUND'] == ORIGIN + len(gates) < 65536, 'overflow or no guard')
    check([sym[f'S{i}'] for i in range(8)] == [sym['S0'] + 7*i for i in range(8)],
          'slot stride changed')
    check(sym['WINDOW'] - sym['XSTACK'] == 8, 'exchange stack changed')
    sizes = {a: sym[b] - sym[a] for a, b in zip(regions, regions[1:])}
    echo = provider(work, args.assembler, 'echo', 'ER_DISPATCH', sym['DOECHO'], sym['TABLES'])
    fdf = provider(work, args.assembler, 'fdf', 'FD_DISPATCH', 0x2100, sym['TABLES'])
    check(len(echo) <= 256 and len(fdf) <= sym['DOLEAF'] - 0x20F8, 'RSX overlap')
    pair = echo.ljust(256, b'\0') + fdf
    ansi = source('rsx/compact/ansi.mac').replace('BASE EQU 08000H', 'BASE EQU 03000H')
    ansi = ansi.replace('        INCLUDE display-renderer.inc', source('rsx/compact/ansi-host.inc'))
    monitor, display = asm('monitor', 'M2BANK EQU 0\nHOSTTERM EQU 1\n' + ansi, 0x3000)
    check(len(monitor) <= 0xC00, 'display overlaps TEST')
    facts = display['D_DESC'] - 0x3000
    check(monitor[facts:facts+4] == b'TC\x02\x08', 'TCAP header')
    test = source('rsx/testsvc.mac').split('.PHASE  RSXBASE')[1].split('.DEPHASE')[0]
    testcode, testsyms = asm('testsvc', 'BDOS EQU 5\n        ASEG\n        ORG 03C00H\n'
                             + test + '        END\n', 0x3C00)
    check(len(testcode) <= 0x400, 'TEST exceeds private staging')
    resolver = source('system/rsxresol.mac').replace('        INCLUDE layout.inc',
        'LY_SYS EQU 03800H\nLY_BDOS EQU 5\nLY_RSX EQU 03000H')
    resolver = resolver.replace('        CSEG', '        ASEG').replace(
        '        .PHASE  RRBASE', '        ORG RRBASE').replace('        .DEPHASE', '')
    rr, registry = asm('resolver', resolver, 0x3000)
    check(len(rr) <= 0x800, 'resolver overlaps registry head')
    extra = dict(TIMER=int(timer), HEAD=0x3884, FACTCOPY=0x3F00, DOMAP=0x2100,
                 TR_SERVICE=testsyms['TR_SERVICE'], RR_ENTRY=registry['RR_ENTRY'])
    extra.update({k: display[k] for k in ('D_DESC', 'D_ENTRY', 'D_TCAP')})
    names = ('OSDISP DOPRINT DOECHO DOLEAF GATE BIOS STATE KIND PARENT VECTOR '
             'S0 S1 S6 S7 LEAF ECHO PRINT GET PUT TABLES WINDOW BOUND XSTACK FACTS PENDING')
    extra.update({k: sym[k] for k in names.split()})
    fixture = (DATA / 'probe.mac').read_text().replace(
        '        INCLUDE tcap2.inc', source('utilities/common/tcap2.inc'))
    if layout:
        fixture = layout.prepare(fixture, services=True)
    prefix = ''.join(f'{k} EQU {v}\n' for k, v in extra.items())
    records = []
    for split in (0xC000, 0x8000):
        harness, marks = asm(f'case{split:04X}', prefix + f'SPLIT EQU {split}\n' + fixture, 0)
        check(len(harness) < 0xC800 and marks['USEREND'] <= 0x700 and marks['ISRFIN'] <= 0x800,
              'harness overlaps staged images')
        image = bytearray(harness.ljust(65536, b'\0'))
        image[0x3000:0x3000+len(rr)] = rr
        image[0x3F00:0x3F08] = monitor[facts:facts+8]
        image[0xD000:0xD000+len(pair)] = pair
        image[0xE000:0xE000+len(monitor)] = monitor
        image[0xEC00:0xEC00+len(testcode)] = testcode
        image[ORIGIN:ORIGIN+len(gates)] = gates
        binding = sym['TABLES'] + 16
        image[binding+16:binding+22] = bytes([80, 2, 0, 0x4C, 1, 2])
        image[binding+52:binding+54] = bytes([1, 8])
        if layout:
            layout.install(image)
        file = work / 'input.bin'
        file.write_bytes(b'\xff\x00\x00' + image)
        run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                             cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=15)
        output = run.stdout.replace(b'\r', b'')
        # The host renderer positions the cursor after each visible byte.
        expected = bytearray(b'\x1b[1;1H\x1b[2;1H')
        for col, char in enumerate(b'Hello from ECHO.RSX', 2):
            expected.append(char)
            expected.extend(f'\x1b[2;{col}H'.encode())
        expected.extend(b'\x1b[2;1H\x1b[3;1HEFSRK')
        check(run.returncode == 0 and output.count(expected) == 1, f'{timer=} {split:04X} failed: {output[-450:]!r}')
        records.append(dict(split=f'{split:04X}', image_sha256=digest(file.read_bytes()),
                            status='PASS'))
    return dict(timer=timer, total=len(gates), sha256=digest(gates),
                sizes=sizes, probes=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    parser.add_argument('--simulator', type=Path, required=True)
    args = parser.parse_args()
    if not args.assembler:
        parser.error('specify --assembler or put z80asm on PATH')
    args.assembler = args.assembler.resolve()
    args.simulator = args.simulator.resolve()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / 'disks').mkdir()
        normal, stress = [build(work, args, mode) for mode in (False, True)]
    check(stress['total'] == normal['total'] + 9, 'unexpected wait site count')
    paths = [DATA / 'gates.mac', DATA / 'probe.mac', ROOT / 'tools/check_banked_calls.py',
             Path(__file__).resolve()] + [ROOT / 'src' / f for f in FILES]
    print(json.dumps(dict(
        scope='Isolated service routes and timer checks with private OS fixtures',
        assembler_sha256=digest(args.assembler.read_bytes()),
        simulator_sha256=digest(args.simulator.read_bytes()),
        sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in paths},
        normal=normal, instrumented=stress, remaining_at_62k=0x700-normal['total']), indent=2))


if __name__ == '__main__':
    main()
