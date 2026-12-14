#!/usr/bin/env python3
"""Size Stage 2 gates and check isolated calls with cpmsim, without a disk."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs/engineering/evidence/2.0-bank-calls'
ORIGIN = 0xF900
REGIONS = ('GATE', 'TABLES', 'ADAPTERS', 'OUTER', 'ECHO', 'MAPPER', 'PRINT',
           'REJECT', 'GET', 'COLD', 'DATA0', 'XSTACK', 'WINDOW', 'BOUND')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def assemble(work, assembler, name, text, origin):
    source = work / (name + '.mac')
    source.write_text(text, encoding='ascii')
    binary, listing = source.with_suffix('.bin'), source.with_suffix('.lst')
    subprocess.run([assembler, '-fb', '-o' + binary.name, '-l' + listing.name, source.name],
                   cwd=work, check=True, stdout=subprocess.DEVNULL)
    data = binary.read_bytes()
    if origin and data[:origin] == bytes(origin):
        data = data[origin:]
    symbols = {m[2]: int(m[1], 16) for m in re.finditer(
        r'^([0-9a-fA-F]{4}) .{27}(\w+)(?::|\s+EQU\s)', listing.read_text(), re.M)}
    return data, symbols


def provider(work, assembler, name, entry, address, table):
    # Assemble the existing provider body at a private address. Only replace
    # the layout declarations and link origin. No carrier loader is involved.
    original = (ROOT / 'src/rsx' / (name + '.mac')).read_text()
    text = original.split('.PHASE  RSXBASE', 1)[1].split('.DEPHASE', 1)[0]
    base = address - 8
    prefix = (f'LY_TAB EQU {table}\nLY_TPA EQU {ORIGIN}\nLY_BDOS EQU 5\n'
              f'BDOS EQU 5\nRSXBASE EQU {base}\n        ASEG\n        ORG {base}\n')
    code, symbols = assemble(work, assembler, name, prefix + text + '        END\n', base)
    check(symbols[entry] == address, 'changed RSX dispatch offset')
    return code


def probe(work, args, gates, symbols, providers, split, *, layout=None):
    names = ('BOUND', 'GATE', 'BIOS', 'VECTOR', 'STATE', 'TABLES', 'WINDOW',
             'ECHO', 'PRINT', 'MAPPER', 'GET', 'PUT', 'ABORT', 'OSDISP', 'DOPRINT',
             'DOCOLD', 'DOWARM', 'BOOTSP', 'DOECHO')
    prefix = ''.join(f'{name} EQU {symbols[name]}\n' for name in names)
    prefix += f'SPLIT EQU {split}\n'
    body = prefix + (DATA / 'probe.mac').read_text()
    if layout:
        body = layout.prepare(body, services=False)
    code, labels = assemble(work, args.assembler, f'check{split:04x}', body, 0)
    check(len(code) < 0xC800 and labels['USEREND'] - labels['USER'] <= 0x800,
          'probe staging collision')
    image = bytearray(65536)
    image[:len(code)] = code
    image[ORIGIN:ORIGIN + len(gates)] = gates
    image[0xD000:0xD800] = providers
    # Two skew slots. Mixed 128/512, alternating surfaces, continuous IDs.
    table = symbols['TABLES']
    binding = table + 16
    image[table+10:table+12] = (binding+1).to_bytes(2, 'little')
    image[binding+1] = 5
    image[binding+16:binding+22] = bytes([80, 2, 0, 0x4C, 1, 2])
    image[binding+52:binding+54] = bytes([1, 8])
    if layout:
        layout.install(image)
    file = work / 'case.bin'
    file.write_bytes(b'\xff\x00\x00' + image)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=10)
    output = run.stdout.replace(b'\r', b'')
    marker = b'>\nHello from ECHO.RSX\nEFVCAW'
    check(run.returncode == 0 and output.count(marker) == 1,
          f'{split:04X} probe failed ({run.returncode}): {output[-600:]!r}')
    return dict(split=f'{split:04X}', image_sha256=digest(file.read_bytes()),
                observed=marker.decode(), status='PASS')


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
        gates, sym = assemble(work, args.assembler, 'gates', (DATA / 'gates.mac').read_text(), ORIGIN)
        check(sym['GATE'] == ORIGIN and sym['ADAPTERS'] == ORIGIN + 895,
              'reconcile entry and data sizes with the placement audit')
        check(sym['BOUND'] == ORIGIN + len(gates) < 65536, 'worksheet overflow or no guard')
        sizes = {a: sym[b] - sym[a] for a, b in zip(REGIONS, REGIONS[1:])}
        check(min(sizes.values()) > 0, 'overlapping worksheet sections')
        echo = provider(work, args.assembler, 'echo', 'ER_DISPATCH', sym['DOECHO'], sym['TABLES'])
        fdf = provider(work, args.assembler, 'fdf', 'FD_DISPATCH', sym['DOMAP'], sym['TABLES'])
        offset = sym['DOMAP'] - sym['DOECHO']
        check(len(echo) <= offset and offset + len(fdf) <= 2048, 'provider overlap')
        providers = (echo.ljust(offset, b'\0') + fdf).ljust(2048, b'\0')
        results = [probe(work, args, gates, sym, providers, split) for split in (0xC000, 0x8000)]
        inputs = [DATA / 'gates.mac', DATA / 'probe.mac', ROOT / 'src/rsx/echo.mac',
                  ROOT / 'src/rsx/fdf.mac', Path(__file__).resolve()]
        print(json.dumps(dict(
            scope='Isolated gate worksheet and RSX dispatch bodies with OS stand-ins',
            assembler_sha256=digest(args.assembler.read_bytes()),
            simulator_sha256=digest(args.simulator.read_bytes()),
            sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
            worksheet_sha256=digest(gates), sizes=sizes, total=len(gates),
            switching_bytes=len(gates)-895, remaining_at_62k=65536-sym['BOUND'],
            probes=results), indent=2))


if __name__ == '__main__':
    main()
