#!/usr/bin/env python3
"""Select cold settings on a fresh Stage 5B cpmsim disk pair without relinking."""
import argparse
from binascii import crc_hqx
from hashlib import sha256
import json
from pathlib import Path
import struct
import tempfile

import startup_record

SIZE = 77 * 26 * 128
OFFSET = SIZE - startup_record.RECORD_SIZE - 128
BASE = 0x1800
UNITS = (1, 2, 3)
FORMAT = 'California Computer Systems (40T, DS, DD, 332K)'
MAPPER_RECORD = 336
MAPPER_BASE = 0x800
MAPPER_LENGTH = 8 * 128


def record(tag, abi, unit):
    """BCBI v1 for the fixed CCS mapper and installed NDR ABI."""
    if len(tag) != 16 or type(abi) is not int or abi not in (1, 2):
        raise ValueError('invalid reference profile')
    if type(unit) is not int or unit not in UNITS:
        raise ValueError('logical B: requires physical unit 1, 2 or 3')
    body = (b'BCBI' + bytes((1, 1, abi, unit)) + tag).ljust(126, b'\0')
    return body + struct.pack('<H', crc_hqx(body, 0xffff))


def digest(data):
    return sha256(data).hexdigest()


def select(boot, report, unit=None, startup=None):
    """Validate the source before replacing either of its two settings."""
    if len(boot) != SIZE or digest(boot) != report['boot_sha256']:
        raise ValueError('boot disk differs from installation map')
    parts = report['components']
    required = ('boot', 'system', 'bios', 'reader', 'mapper', 'ndr', 'ccp',
                'install', 'installation', 'startup', 'map-id')
    if 'recovery' in report or 'recovery' in parts:
        variant = report.get('recovery', {}).get('variant')
        if variant not in ('basic', 'ansi') or (variant == 'ansi') != ('ansi' in parts):
            raise ValueError('invalid recovery profile')
        required += ('recovery', 'recovery-return', 'recovery-warm', 'loader-shadow', 'skip-command')
        if variant == 'ansi':
            required += ('ansi', 'monitor-init', 'skip-monitor')
    separate = report.get('recovery', {}).get('separate_mapper', False)
    if 'mapper' not in parts:
        raise ValueError('missing installation dependency: mapper')
    if separate or 'mapper-space' in parts or parts['mapper']['offset'] != MAPPER_BASE-128:
        if separate is not True or 'mapper-space' not in parts:
            raise ValueError('incomplete separate mapper profile')
        required += ('mapper-space',)
        for name, start in [('mapper', MAPPER_RECORD*128), ('mapper-space', MAPPER_BASE-128)]:
            part = parts[name]
            if (part['offset'], part['size'], part['address']) != (start, MAPPER_LENGTH, MAPPER_BASE):
                raise ValueError('invalid mapper slot')
        if any(boot[MAPPER_BASE-128:MAPPER_BASE-128+MAPPER_LENGTH]):
            raise ValueError('occupied mapper destination')
    for name in required:
        if name not in parts:
            raise ValueError('missing installation dependency: ' + name)
        part = parts[name]
        start, size = part['offset'], part['size']
        if not (0 <= start < start + size <= SIZE) or digest(boot[start:start+size]) != part['sha256']:
            raise ValueError('invalid installation component: ' + name)
        if name not in ('installation', 'startup') and start + size > OFFSET:
            raise ValueError('installation overlaps ' + name)
    tag = bytes.fromhex(report['map_id'])
    pos = parts['map-id']['offset']
    if boot[pos:pos+16] != tag:
        raise ValueError('installed map identifier mismatch')
    storage = report['storage']
    route = storage['drives']['B']
    if (storage['raw_boot'] != dict(driver='reader', unit=0) or set(storage['drives']) != {'B'} or
            route['driver'] != 'mapper' or route['format'] != FORMAT or
            boot[OFFSET:OFFSET+128] != record(tag, report['abi'], route['unit'])):
        raise ValueError('invalid installation record or dependency')
    old = boot[OFFSET+128:]
    history, mcl, variables = startup_record.choices(old, system_base=BASE)
    new = old if startup is None else startup_record.build(
        startup, system_base=BASE, history=history, mcl=mcl, variables=variables, version=old[4])
    selected = route['unit'] if unit is None else unit
    return boot[:OFFSET] + record(tag, report['abi'], selected) + new


def install(source, output, unit=None, startup=None):
    """Publish a complete new pair. Never overwrite an existing disk or directory."""
    if output.exists():
        raise FileExistsError(output)
    report = json.loads((source / 'map.json').read_text())
    boot = select((source / 'drivea.dsk').read_bytes(), report, unit, startup)
    route = report['storage']['drives']['B']
    data = (source / f'drive{"abcd"[route["unit"]]}.dsk').read_bytes()
    if digest(data) != report['data_sha256']:
        raise ValueError('data disk differs from installation map')
    route['unit'] = boot[OFFSET+7]
    report['boot_sha256'] = digest(boot)
    for name, offset, size in (('installation', OFFSET, 128), ('startup', OFFSET+128, 256)):
        part = report['components'][name]
        if (part['offset'], part['size']) != (offset, size):
            raise ValueError('invalid installation slot: ' + name)
        part['sha256'] = digest(boot[offset:offset+size])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / 'images'
        stage.mkdir()
        (stage / 'drivea.dsk').write_bytes(boot)
        (stage / f'drive{"abcd"[route["unit"]]}.dsk').write_bytes(data)
        (stage / 'map.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='one pristine --installable profile with map.json')
    parser.add_argument('--output', type=Path, required=True, help='new directory for this installation')
    parser.add_argument('--data-unit', type=int, choices=UNITS, help='cpmsim unit for logical B:')
    parser.add_argument('--startup', help='cold command, empty string disables it')
    args = parser.parse_args()
    try:
        install(args.source, args.output, args.data_unit, args.startup)
    except (KeyError, ValueError, OSError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
