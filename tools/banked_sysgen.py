#!/usr/bin/env python3
"""Offline Banked system installation and export. Stop cpmsim first."""
import argparse
import json
from pathlib import Path
import tempfile

from banked_disk_set import install, inventory, verify


def export(source, target):
    source = source.resolve(strict=True)
    if target.exists() or target.is_symlink() or source in target.resolve().parents:
        raise ValueError('choose a new destination outside the source set')
    expected = inventory(source)
    with tempfile.TemporaryDirectory(dir=target.parent) as root:
        stage = Path(root)/'system'
        stage.mkdir()
        install(source, expected, stage/'disks')
        (stage/'manifest.json').write_text(json.dumps(expected, sort_keys=True, indent=2)+'\n')
        verify(source, expected)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        stage.rename(target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['export','install'])
    parser.add_argument('source',type=Path)
    parser.add_argument('target',type=Path)
    args = parser.parse_args()
    if args.action == 'export':
        export(args.source,args.target)
    else:
        expected = json.loads((args.source/'manifest.json').read_text())
        install(args.source/'disks',expected,args.target)
