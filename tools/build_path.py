#!/usr/bin/env python3
"""Build the numeric command-search PATH utility for the selected layout."""
import argparse
import csv
import json
from pathlib import Path

from build_ccp import assemble
from component_build import recorded_build

ROOT = Path(__file__).resolve().parents[1]


def path_source():
    source = (ROOT / 'src/utilities/path.mac').read_text(encoding='ascii')
    return source.replace('; @path-tcap@',
        (ROOT / 'src/utilities/common/tcap2.inc').read_text(encoding='ascii'))


@recorded_build('utility:PATH')
def build(assembler, output):
    return assemble(assembler, path_source(), output / 'PATH.COM', output / 'path.lst', 0x100)


def build_rom(assembler, rom):
    """Bind only the cpmsim ROM copy to its WBOOT vector and live PATH."""
    from system_layout import LAYOUT
    boot = json.loads((rom / 'rom-boot.json').read_text())
    ccp = json.loads((rom / 'rom-ccp.json').read_text())
    with (ROOT / 'metadata/rom-profile-ram-z80pack.tsv').open() as stream:
        rows = {row['entry']: row for row in csv.DictReader(stream, delimiter='\t')}
    region = rows['numeric-path']
    path = int(region['ram_start'], 16)
    bios = boot['bios_boot']
    refs = [r for r in ccp['references'] if 'LY_PATH' in r['source']]
    if (int(region['ram_end'], 16) != path + 12 or ccp['links']['LY_LERR'] + 1 != path
            or not refs or any(r['new_target'] != path or r['target_owners'] != ['numeric-path']
                               or r['target_class'] != 'live-ram' for r in refs)
            or int(rows['descriptor-header']['ram_start'], 16) != LAYOUT['PDS_DESCRIPTOR']
            or not boot['base'] <= bios < 0xfffd or ccp['links']['LY_BIOS'] != bios):
        raise ValueError('inconsistent cpmsim ROM PATH layout')
    source = path_source()
    if source.count('LY_BIOS') != 1 or source.count('LY_PATH') != 4:
        raise ValueError('review changed PATH layout operands')
    source = source.replace('LY_BIOS', f'0{bios:04X}H').replace('LY_PATH', f'0{path:04X}H')
    return assemble(assembler, source, rom / 'PATH.COM', rom / 'path.lst', 0x100)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembler', type=Path, default=Path.home() / 'bin/z80asm')
    parser.add_argument('--target', default='z80pack')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/utilities')
    args = parser.parse_args()
    build(args.assembler, args.output, target=args.target)
