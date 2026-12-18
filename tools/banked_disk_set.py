#!/usr/bin/env python3
"""Offline snapshots of a stopped cpmsim installation. Always copy to a fresh directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile

NAMES = ['map.json'] + [f'drive{letter}.dsk' for letter in 'abcdefghijklmnop']


def inventory(source):
    if {p.name for p in source.glob('drive*.dsk')} != set(NAMES[1:]):
        raise ValueError('expected exactly sixteen disk images')
    result = {}
    for name in NAMES:
        path = source/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing or indirect file: '+name)
        result[name] = sha256(path.read_bytes()).hexdigest()
    return result


def verify(source, expected):
    if set(expected) != set(NAMES):
        raise ValueError('incomplete disk set receipt')
    actual = inventory(source)
    for name in NAMES:
        if actual[name] != expected[name]:
            raise ValueError('disk set mismatch: '+name)


def install(source, expected, target):
    verify(source, expected)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.banked-') as tmp:
        stage = Path(tmp)/'pending'
        stage.mkdir()
        for name in NAMES:
            shutil.copyfile(source/name, stage/name)
        verify(stage, expected)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        stage.rename(target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('receipt', type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--snapshot', action='store_true', help='record the current stopped set')
    action.add_argument('--copy', type=Path, help='publish a verified copy in a new directory')
    args = parser.parse_args()
    if args.snapshot:
        data = inventory(args.source)
        with args.receipt.open('x') as out:
            print(json.dumps(data, indent=2, sort_keys=True), file=out)
    else:
        expected = json.loads(args.receipt.read_text())
        if args.copy:
            install(args.source, expected, args.copy)
        else:
            verify(args.source, expected)
