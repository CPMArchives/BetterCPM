#!/usr/bin/env python3
"""Compare borrowed names and copy-out NDR on the split banking worksheet."""
import argparse
import binascii
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import check_banked_calls as calls
import check_banked_common as common
from check_banked_calls import ORIGIN, ROOT, assemble, check, digest

DATA = ROOT / 'docs/engineering/evidence/2.0-banked-ndr'
SOURCE = ROOT / 'src'
FILES = ('rsx/ndr.mac', 'system/rsxresol.mac', 'ccp/ndr.inc', 'utilities/common/ndr-client.inc')


def src(name):
    return (SOURCE / name).read_text()


# Word offsets measured in the checked NDR layout. A second assembly
# independently checks every relocated byte at the far end of the arena.
FIXUPS = (2, 9, 25, 31, 47, 125)


def provider_image(work, args, base):
    # Rebase the provider at assembly time with no edits to the service body.
    ndr = src('rsx/ndr.mac').replace('08000H', f'0{base:04X}H', 1)
    ndr = ndr.replace('        CSEG', '        ASEG').replace(
        '        .PHASE  RSXBASE', '        ORG RSXBASE').replace('        .DEPHASE', '')
    code, nr = assemble(work, args.assembler, 'provider', ndr, base)
    check(nr['NR_TABLE'] + 320 == base+len(code) <= 0x6000, 'unexpected provider layout')
    return code, nr


def relocate(code, start, end):
    data = bytearray(code)
    for offset in FIXUPS:
        target = struct.unpack_from('<H', data, offset)[0] - start
        check(0 <= target < len(data), 'foreign static target')
        struct.pack_into('<H', data, offset, target+end)
    return bytes(data)


def integrity(work, args):
    low, high = 0x3000, 0x5e00
    code, symbols = provider_image(work, args, low)
    reference, other = provider_image(work, args, high)
    prefix = symbols['NR_TABLE'] - low
    check(prefix == 158 and max(FIXUPS)+2 <= prefix, 'NDR mutable boundary')
    moved = relocate(code, low, high)
    check(moved == reference, 'relocation differs from independent assembly')
    canonical = relocate(code, low, 0)[:prefix]
    crc = binascii.crc_hqx(canonical, 0xffff)

    def valid(data, base):
        if len(data) != len(code):
            return False
        try:
            normalized = relocate(data, base, 0)
        except ValueError:
            return False
        return binascii.crc_hqx(normalized[:prefix], 0xffff) == crc

    cases = 0
    for base, payload in ((low, code), (high, moved)):
        check(valid(payload, base), 'pristine image rejected')
        for index in range(prefix):
            for bit in range(8):
                damaged = bytearray(payload)
                damaged[index] ^= 1 << bit
                check(not valid(damaged, base), 'undetected immutable mutation')
                cases += 1
        changed = payload[:prefix] + bytes([0xa5])*320
        check(valid(changed, base), 'mutable bytes incorrectly covered')
        check(not valid(payload, high if base == low else low), 'wrong origin accepted')
    results = dict(immutable_bytes=prefix, mutable_bytes=320, fixups=FIXUPS,
                   canonical_crc16=f'{crc:04X}', canonical_sha256=digest(canonical),
                   single_bit_rejections=cases, wrong_base_rejections=2)
    return {low: (code, symbols), high: (moved, other)}, results


def trial(work, args, layout, abi, split, base, provider):
    s = layout.sym
    view = 256 if abi == 1 else 0
    ceiling = s['NDRVIEW'] + view
    check(ceiling < 65536, 'NDR projection overlaps guard')
    code, nr = provider
    resolver = src('system/rsxresol.mac').replace('        INCLUDE layout.inc',
        'LY_SYS EQU 03800H\nLY_BDOS EQU 5\nLY_RSX EQU 03000H')
    resolver = resolver.replace('        CSEG', '        ASEG').replace(
        '        .PHASE  RRBASE', '        ORG RRBASE').replace('        .DEPHASE', '')
    rr, symbols = assemble(work, args.assembler, 'resolve', resolver, 0x3000)
    check(len(rr) <= 0x800, 'resolver overlaps registry')
    params = dict(ABI=abi, SPLIT=split, BDOS=5, NR_BASE=base, NR_SIZE=len(code),
                  NR_TABLE=nr['NR_TABLE'], NR_SERVICE=nr['NR_SERVICE'], CEILING=ceiling,
                  REALGET=s['GET'], PROVSIZE=len(layout.rsx), RR_ENTRY=symbols['RR_ENTRY'])
    for name in 'GATE STATE PUT LEAF DOLEAF PROVBASE S0 VECTOR WINDOW NDRVIEW OSDISP'.split():
        params[name] = s[name]
    prefix = ''.join(f'{k} EQU {v}\n' for k, v in params.items())
    client = src('utilities/common/ndr-client.inc')
    prompt = src('ccp/ndr.inc')
    prompt = prompt[prompt.index('CN_PROMPT:'):]
    if abi == 2:
        check(client.count("'NDR ',1,0") == prompt.count('        LD A,1\n') == 1,
              'client interface changed')
        client = client.replace("'NDR ',1,0", "'NDR ',2,0")
        prompt = prompt.replace('        LD A,1\n', '        LD HL,PROMPTBUF\n        LD A,1\n')
        prompt += '\nPROMPTBUF: DS 8\n'
    fixture = (DATA / 'probe.mac').read_text()
    for label, body in [('client.inc', client), ('prompt.inc', prompt),
                        ('adapter.mac', (DATA/'adapter.mac').read_text()),
                        ('leaf.mac', (DATA/'leaf.mac').read_text())]:
        fixture = fixture.replace('        INCLUDE '+label, body)
    harness, m = assemble(work, args.assembler, 'fixture', prefix+fixture, 0)
    check(m['USEREND'] <= 0x1000 and m['WORKEND'] <= 0x2C00 and len(harness) <= 0xC800,
          'fixture collision')
    image = bytearray(harness.ljust(65536, b'\0'))
    dataset = b''.join(f'DIR{i:05d}'.encode() + bytes([1, i]) for i in range(32))
    image[m['DATASET']:m['USEREND']] = dataset
    image[0x3000:0x3000+len(rr)] = rr
    image[0xE000:0xE000+len(code)] = code
    image[ORIGIN:s['NDRVIEW']] = layout.common
    layout.install(image)
    check(len(image) == 65536, 'image resized')
    file = work / 'ndr.bin'
    file.write_bytes(b'\xff\x00\x00' + image)
    run = subprocess.run([args.simulator, '-z', '-m', '00', '-d', 'disks', '-x', file.name],
                         cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=10)
    marker = b' [DIR00000] [XIR00000]K'
    check(run.returncode == 0 and run.stdout.count(marker) == 1,
          f'{abi=} {split:04X}: {run.stdout[-360:]!r}')
    return dict(abi=abi, base=f'{base:04X}', split=f'{split:04X}', image_sha256=digest(file.read_bytes()),
                provider_sha256=digest(code), provider_bytes=len(code),
                adapter_bank0=m['ADEND']-m['NDRCALL'], adapter_bank2=m['LEAFEND']-m['NDRLEAF'],
                stage_bank2=m['WORKEND']-m['STAGE'], common_names=view,
                common_total=ceiling-ORIGIN, remaining_at_62k=65536-ceiling,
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
    baseline = common.DATA / 'results.json'
    reference = json.loads(baseline.read_text())
    check(digest(args.simulator.read_bytes()) == reference['simulator_sha256'], 'wrong cpmsim')
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / 'disks').mkdir()
        layout = common.Layout(work, args, False)
        check(digest(layout.common) == reference['runs'][0]['sha256'], 'common image changed')
        providers, checks = integrity(work, args)
        runs = [trial(work, args, layout, abi, split, base, provider)
                for abi in (1, 2) for split in (0xC000, 0x8000)
                for base, provider in providers.items()]
    inputs = [Path(__file__).resolve(), Path(calls.__file__), Path(common.__file__),
              common.DATA / 'gates.mac', baseline, *sorted(DATA.glob('*.mac'))]
    inputs.extend(SOURCE/f for f in FILES)
    print(json.dumps(dict(scope='Isolated polling NDR study, synthetic registry and OS',
                          assembler_sha256=digest(args.assembler.read_bytes()),
                          simulator_sha256=digest(args.simulator.read_bytes()),
                          sources={str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
                          integrity=checks, runs=runs), indent=2))


if __name__ == '__main__':
    main()
