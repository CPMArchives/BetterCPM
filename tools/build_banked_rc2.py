#!/usr/bin/env python3
"""Pack the cpmsim evaluation candidate from qualified inputs in a clean checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import banked_disk_set as disks


def git(*args):
    return subprocess.check_output(['git', *args]).decode().strip()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True)+'\n').encode()


def package(args):
    if git('status', '--porcelain', '--untracked-files=no'):
        raise ValueError('commit project changes before creating a candidate')
    host = json.loads((args.host/'environment.json').read_text())
    pin = json.loads(Path('third_party/z80pack/upstream.json').read_text())
    if host['profile'] != 'runtime' or host['upstream'] != pin:
        raise ValueError('expected pinned runtime build')
    version = '1.0' if args.stage_1_0 else 'RC2'
    archive_root = 'BetterCPM-Banked-1.0' + ('' if args.stage_1_0 else '-RC2')
    files = {'Start.command': Path('tools/banked-rc2.command').read_bytes(),
             'README.md': Path(f'docs/releases/BANKED-{version}.md').read_bytes()}
    identity = (dict(product='BetterCP/M Banked 1.0', qualified_guest='51aade7b')
                if args.stage_1_0 else dict(candidate='BetterCP/M Banked 1.0 RC2',
                                            status='internal evaluation, release held'))
    files['RELEASE.json' if args.stage_1_0 else 'RC2.json'] = encode(dict(
        **identity, revision=git('rev-parse', 'HEAD'),
        platform='cpmsim', default='basic/abi2/8000', upstream=pin,
        patch_set_sha256=host['patch_set_sha256']))
    for name, sha in host['patched_input_sha256'].items():
        if name.startswith(('z80core/', 'iodevices/', 'cpmsim/srcsim/')) or name == 'LICENSE':
            data = (args.host/'z80pack'/name).read_bytes()
            if digest(data) != sha:
                raise ValueError(name)
            files['runtime/'+name] = data
    files['licenses/third_party/z80pack/LICENSE'] = files['runtime/LICENSE']
    for name in ('LICENSE', 'COPYING', 'NOTICE', 'LICENSES/CC-BY-4.0.txt'):
        files['licenses/BetterCPM/'+Path(name).name] = Path(name).read_bytes()
    for name in git('ls-files', 'src', 'metadata', 'sdk', 'tools', 'LICENSE', 'COPYING',
                    'NOTICE', 'LICENSES', 'docs/LICENSING*', 'docs/releases/BANKED*',
                    'docs/engineering/2.0-*.md', 'docs/engineering/evidence/2.0-stage7',
                    'third_party/z80pack/patches', 'third_party/z80pack/*.json').splitlines():
        files['source/'+name] = Path(name).read_bytes()
    for pattern in ('carriers-results.json', 'rsx/*.RSX', 'pds/mcl-runtime.json',
                    'pds/mcl-fixups.inc', 'profile/layout.inc', 'utilities/SUBMIT.COM'):
        for path in (args.profile/'build').glob(pattern):
            files['source/profile/'+path.relative_to(args.profile).as_posix()] = path.read_bytes()
    evidence = Path('docs/engineering/evidence/2.0-stage7/rc2/install.json')
    qualified = json.loads(evidence.read_text())['profiles']
    for abi in ('abi1', 'abi2'):
        for split in ('8000', 'C000'):
            tail = abi+'/'+split
            files['source/demo/'+tail+'/driveb.dsk'] = (args.demo/tail/'driveb.dsk').read_bytes()
            for monitor in ('basic', 'ansi'):
                key = monitor+'/'+tail
                folder = args.images/key
                receipt = disks.inventory(folder)
                if receipt != qualified[key]['files']:
                    raise ValueError('disk set differs from RC2 qualification: '+key)
                disks.verify(args.repeat/key, receipt)
                files['manifests/'+key+'.json'] = encode(receipt)
                for name in receipt:
                    files['factory/'+key+'/'+name] = (folder/name).read_bytes()
    files['SHA256SUMS'] = ''.join(digest(files[k])+'  '+k+'\n' for k in sorted(files)).encode()
    with ZipFile(args.output, 'x') as archive:
        for name in sorted(files):
            entry = ZipInfo(archive_root+'/'+name, (2026, 12, 19, 0, 0, 0))
            entry.external_attr = (0o100755 if name == 'Start.command' else 0o100644) << 16
            archive.writestr(entry, files[name], compress_type=ZIP_DEFLATED, compresslevel=9)
    print(digest(args.output.read_bytes()), args.output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('images', 'repeat', 'profile', 'demo', 'host', 'output'):
        parser.add_argument('--'+arg, required=True, type=Path)
    parser.add_argument('--stage-1-0', action='store_true', help='stage the 1.0 archive for review')
    package(parser.parse_args())
