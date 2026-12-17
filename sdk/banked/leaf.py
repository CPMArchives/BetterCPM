#!/usr/bin/env python3
"""Build one-record cpmsim BRSX 4 leaves or provision a new cold disk copy."""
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


def package(name, service, code, fixup, cold=False, major=1, minor=0):
    if not 0 < len(code) <= 52 or not 0 <= fixup <= len(code)-2:
        raise ValueError('payload size or static fixup outside code')
    if int.from_bytes(code[fixup:fixup+2], 'little') >= 180 or not 1 <= major <= 255:
        raise ValueError('relative target outside allocation or invalid version')
    head = struct.pack('<4s4B8s16s16H', b'BRSX', 4, 64, 3 if cold else 1, 0,
                       field(name, 8), b'BCPM-CPMSIM-LF01', 52, 256, 0, 65535, 65535,
                       1, 0, 0, 1, 0, 64, 0, 0, 0, 128, 0)
    body = struct.pack('<H4sBBHH', fixup, field(service, 4), major, minor, 0, 0)
    data = bytearray(head + body + code.ljust(52, b'\0'))
    struct.pack_into('<H', data, 62, crc_hqx(data, 65535))
    return data


def install(image, manifest, module):
    if len(module) != 128 or module != package(module[8:16].decode().rstrip(),
            module[66:70].decode().rstrip(), module[76:], int.from_bytes(module[64:66], 'little'),
            True, module[70], module[71]):
        raise ValueError('invalid cold-only module')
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
    cold = command.add_parser('install')
    cold.add_argument('image', type=Path)
    cold.add_argument('manifest', type=Path)
    cold.add_argument('module', type=Path)
    cold.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.action == 'pack':
        data = package(args.name, args.service, args.binary.read_bytes(), args.fixup,
                       args.cold, args.major, args.minor)
    else:
        data = install(args.image.read_bytes(), json.loads(args.manifest.read_text()), args.module.read_bytes())
    with args.output.open('xb') as out:
        out.write(data)
