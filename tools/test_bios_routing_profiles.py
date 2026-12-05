#!/usr/bin/env python3
"""Execute canonical BIOS input routing for every port flag and every IOBYTE.

Console endpoints are controlled stubs. The production routing instructions,
conditional assembly, parity mask and public entry vectors execute unchanged.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from build_bios import BIOS_LIMIT, validate_bios
from system_layout import LAYOUT as L, expand_layout
from test_bios import Z80

ROOT = Path(__file__).resolve().parents[1]
PORTS = {'model4': None, 'cpmsim': None, 'model2': 'PL_M2',
         'altair': 'PL_ALTAIR', 'cromemco': 'PL_CROM', 'imsai': 'PL_IMSAI',
         'kaypro': 'PL_KP', 'romwbw': 'PL_WBW'}
BINDING = '''PL_CONST: LD A,1
        RET
PL_CONIN: LD HL,06000H
        INC (HL)
        LD A,0C1H
        RET
PL_CONOT: RET
PL_CURSOR: RET
PL_INIT: RET
PL_RELOAD: RET
PL_OVLOAD: RET
PL_RSXLOAD: RET
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--assembler', type=Path, default=Path.home()/'bin/z80asm')
    p.add_argument('--output', type=Path, default=ROOT/'build/bios-routing-profiles')
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    source = ROOT/'src/bios/bios.mac'
    text = source.read_text().replace('        INCLUDE biosplat.inc', BINDING)
    text = expand_layout(text).replace('        CSEG\n        .PHASE  ',
                                      '        ASEG\n        ORG     ')
    text = text.replace('        .DEPHASE\n', '')
    results = []
    for port, flag in PORTS.items():
        variant = text
        if flag:
            variant, count = re.subn(r'^('+flag+r'\s+EQU\s+)0$',
                                     r'\g<1>1', variant, flags=re.M)
            assert count == 1, flag
        folder = a.output/port
        folder.mkdir(exist_ok=True)
        src, binary, listing = (folder/('bios'+x) for x in ('.asm', '.bin', '.lst'))
        src.write_text(variant)
        subprocess.run([str(a.assembler), '-fb', '-o'+str(binary),
                        '-l'+str(listing), str(src)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        data = binary.read_bytes()
        if data[:L['BIOS']] == bytes(L['BIOS']):
            data = data[L['BIOS']:]
            binary.write_bytes(data)
        sy = {name: int(at, 16) for at, name in re.findall(
            r'^([0-9a-f]{4})\s+.*?\b(\w+):', listing.read_text(encoding='latin1'), re.M | re.I)}
        c = Z80(data)
        c.run(sy['MC_BASE'])
        c.run(sy['IO_CAPS'])
        assert c.hl == (0x2012 if port == 'imsai' else 0x2002)
        count = 0
        for byte in range(256):
            c.mem[3] = byte
            console, reader = byte & 3, (byte >> 2) & 3
            con_reads = console == 1 or (port == 'imsai' and console == 2 and reader == 0)
            for index, reads in ((3, con_reads), (7, port == 'imsai' and reader == 0)):
                c.mem[0x6000] = 0
                sp = c.sp
                c.run(L['BIOS']+index*3)
                assert c.a == (0x41 if reads else 0x1a), (port, byte, index, c.a)
                assert c.mem[0x6000] == int(reads), (port, byte, index, 'unexpected input')
                assert c.mem[3] == byte and c.sp == sp
                count += 1
        results.append({'port': port, 'input_cases': count, 'status': 'PASS',
                        'binary_sha256': hashlib.sha256(data).hexdigest()})
    production = (ROOT/'build/bios/bios.bin').read_bytes()
    validate_bios(production)
    try:
        validate_bios(production + bytes(BIOS_LIMIT+1-len(production)))
    except SystemExit as error:
        assert 'exceeds by 1 bytes' in str(error)
    else:
        raise AssertionError('BIOS size guard accepted an overlapping image')
    report = {'status': 'PASS', 'scope': __doc__, 'profiles': results,
              'production_bytes': len(production), 'production_limit': BIOS_LIMIT,
              'oversize_rejected': True,
              'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'assembler_sha256': hashlib.sha256(a.assembler.read_bytes()).hexdigest()}
    (a.output/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    print(f'PASS: {sum(x["input_cases"] for x in results)} routing cases, eight port flags; size guard intact')


if __name__ == '__main__':
    main()
