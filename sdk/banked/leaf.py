#!/usr/bin/env python3
"""Build cpmsim BRSX 4 leaves, group on-demand services or provision a cold disk copy."""
import argparse
from binascii import crc_hqx
from hashlib import sha256
import json
from pathlib import Path
import re
import struct


def field(name, width):
    if not re.fullmatch('[A-Z]{1,%d}' % width, name) or name == 'NDR':
        raise ValueError('use a non-reserved uppercase alphabetic identifier')
    return name.ljust(width).encode('ascii')


def requirement(spec):
    match = re.fullmatch(r'([A-Z]{1,4})=([0-9]+)\.([0-9]+)(?:/(0[xX][0-9A-Fa-f]+|[0-9]+))?', spec)
    if not match:
        raise argparse.ArgumentTypeError('expected ID=major.minor[/mask]')
    key, major, minor, mask = match.groups()
    return key, int(major), int(minor), int(mask or '0', 16 if mask and mask.lower().startswith('0x') else 10)


def package(name, service, code, fixup, cold=False, major=1, minor=0, caps=0, imports=(), large=False):
    if large and cold:
        raise ValueError('cold slot holds one record')
    length, allocation, binding = ((512, 768, b'BCPM-CPMSIM-LF02') if large else
                                   (128, 256, b'BCPM-CPMSIM-LF01'))
    size = length - 76 - 8*len(imports)
    if len(imports) > 5 or not 0 < len(code) <= size or not 0 <= fixup <= len(code)-2:
        raise ValueError('payload size or static fixup outside code')
    if int.from_bytes(code[fixup:fixup+2], 'little') >= size + 128:
        raise ValueError('relative target outside allocation or invalid version')
    seen = {service}
    requirements = bytearray()
    for key, level, minimum, bits in imports:
        if key in seen:
            raise ValueError('duplicate or self import')
        if cold and key != 'NDR':
            raise ValueError('only NDR is available at cold admission')
        seen.add(key)
        if not 1 <= level <= 255 or not 0 <= minimum <= 255 or not 0 <= bits <= 65535:
            raise ValueError('import version or mask out of range')
        ident = b'NDR ' if key == 'NDR' else field(key, 4)
        requirements.extend(struct.pack('<4sBBH', ident, level, minimum, bits))
    if not 1 <= major <= 255 or not 0 <= minor <= 255 or not 0 <= caps <= 65535:
        raise ValueError('export version or mask out of range')
    head = struct.pack('<4s4B8s16s16H', b'BRSX', 4, 64, 3 if cold else 1, 0,
                       field(name, 8), binding, size, allocation, 0, 65535, 65535,
                       1, 0, 0, 1, len(imports), 64, 0, 0, 0, length, 0)
    body = struct.pack('<H4sBBHH', fixup, field(service, 4), major, minor, 0, caps)
    data = bytearray(head + body + requirements + code.ljust(size, b'\0'))
    struct.pack_into('<H', data, 62, crc_hqx(data, 65535))
    return data


def validate(module, cold):
    if len(module) not in (128, 512) or module[50] > 5:
        raise ValueError('invalid carrier length or import count')
    start = 76 + module[50]*8
    imports = [(key.decode().rstrip(), level, minimum, mask)
               for key, level, minimum, mask in struct.iter_unpack('<4sBBH', module[76:start])]
    if module != package(module[8:16].decode().rstrip(), module[66:70].decode().rstrip(),
                         module[start:], int.from_bytes(module[64:66], 'little'), cold,
                         module[70], module[71], int.from_bytes(module[74:76], 'little'), imports, len(module) == 512):
        raise ValueError('invalid carrier')
    return imports


def group(modules):
    if not 2 <= len(modules) <= 7:
        raise ValueError('expected two to seven on-demand carriers')
    names, services = set(), set()
    for module in modules:
        validate(module, False)
        name, service = module[8:16], module[66:70]
        if name in names or service in services:
            raise ValueError('duplicate module or service in group')
        names.add(name)
        services.add(service)
    data = b''.join(modules)
    return struct.pack('<4sBBH120x', b'BRSG', 1, 1+len(data)//128, crc_hqx(data, 65535)) + data


def install(image, manifest, module):
    imports = validate(module, True)
    if imports and imports[0][1:] != (manifest['abi'], 0, 0):
        raise ValueError('cold import incompatible with NDR')
    if (len(image) != 256256 or sha256(image).hexdigest() != manifest['boot_sha256']
            or manifest['rsx']['cold_record'] != 349 or any(image[349*128:350*128])):
        raise ValueError('expected an original Stage 6 boot image with an empty module slot')
    return image[:349*128] + module + image[350*128:]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest='action', required=True)
    build = command.add_parser('pack')
    build.add_argument('name')
    build.add_argument('service')
    build.add_argument('binary', type=Path)
    build.add_argument('output', type=Path)
    build.add_argument('--fixup', required=True, type=int)
    build.add_argument('--cold', action='store_true')
    build.add_argument('--major', type=int, default=1)
    build.add_argument('--minor', type=int, default=0)
    build.add_argument('--caps', type=lambda value: int(value, 0), default=0)
    build.add_argument('--require', type=requirement, action='append', default=[], metavar='ID=M.m[/mask]')
    build.add_argument('--large', action='store_true', help='four-record on-demand carrier')
    batch = command.add_parser('group', help='order providers before consumers')
    batch.add_argument('output', type=Path)
    batch.add_argument('modules', type=Path, nargs='+')
    cold = command.add_parser('install')
    cold.add_argument('image', type=Path)
    cold.add_argument('manifest', type=Path)
    cold.add_argument('module', type=Path)
    cold.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.action == 'pack':
        data = package(args.name, args.service, args.binary.read_bytes(), args.fixup,
                       args.cold, args.major, args.minor, args.caps, args.require, args.large)
    elif args.action == 'group':
        data = group([path.read_bytes() for path in args.modules])
    else:
        data = install(args.image.read_bytes(), json.loads(args.manifest.read_text()), args.module.read_bytes())
    with args.output.open('xb') as out:
        out.write(data)
