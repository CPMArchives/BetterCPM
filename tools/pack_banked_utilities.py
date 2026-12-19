#!/usr/bin/env python3
"""Build a fresh cpmsim Banked 1.0.1 candidate from verified release downloads."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from banked_disk_set import inventory
from build_banked_utilities import ROOT, build

INPUTS = {
    'BetterCPM-Banked-1.0': 'f592966a8c779b4f34d171804c705bc9a899433a49e6c29b1c3616b49b219e36',
    'BetterCPM-1.4.1-System-cpmsim': '6ab88a95cf6c4afeb9efc3127048eef3ee272df03cdcaf687edf8a5e066cb8ad',
    'BetterCPM-Utilities-1.4.1-cpmsim': '15d3b237c374d3859838599a6696cb33197b8477287a09ee66def654731e7ac5',
    'BetterCPM-1.4.1-Documentation': 'bb39f0472e54a87bc1ca5f0b8fd068f701fcb2e4d8ea3556c810e1f6720b12d1',
}
LAYOUT = {
    'e': 'cr crcksum dasm ddt dlink dsym dump lzh md5sum search sq ted uncr unlzh usq zsm4',
    'f': 'compare help noah patch',
    'g': 'admtst ansitst bye copy cpx dup ed era fdb mount pip r ren time type ver vt52tst w',
}
EXTRAS = {
    'e': 'dasm.txt dasmcopy.txt tedcopy.txt zsm4copy.txt',
    'f': 'help.lbr noah.ovl suppdisk.fdb suppdisk.fdf',
    'g': 'disk.fdb fdbview.ovl',
}
BUILT = set('admtst ansitst copy cpx dup era help help.lbr mount noah noah.ovl pip ren ted time type ver vt52tst'.split())
NATIVE = set('config dir ndr path rsx stat submit xsub'.split())


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True)+'\n')


def populate(tree, kit, standard, work):
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    def cpm(tool, disk, *args):
        subprocess.run([tool,'-T','raw','-f','banked',disk,*args],cwd=work,check=True)

    files = work/'files'
    files.mkdir()
    for disk in sorted(standard.glob('BetterCPM-*cpmsim/images/**/*.dsk')):
        if 'Work-' not in disk.name:
            cpm('cpmcp', disk, '0:*', files)
    shipped = {f.stem for f in files.glob('*.com')}
    routed = {name for names in LAYOUT.values() for name in names.split()}
    if shipped != routed | NATIVE | {'link','sysgen'}:
        raise ValueError('review changed inventory '+str(shipped ^ (routed | NATIVE | {'link','sysgen'})))
    write(kit/'Utility-inventory.json', {f.name:digest(f) for f in files.iterdir()})
    boot = work/'startup.sub'
    boot.write_bytes(b'B0:PATH B0: E0: F0: G0:\r\nB0:INFO\r\n'.ljust(128,b'\x1a'))
    for src in sorted((tree/'factory').glob('*/*/*')):
        key = src.relative_to(tree/'factory')
        dest = kit/'factory'/key
        shutil.copytree(src,dest,dirs_exist_ok=True)
        disk = dest/'driveb.dsk'
        cpm('cpmcp', disk, '31:stat.com', work/'stat.com')
        cpm('cpmrm', disk, '31:startup.sub')
        cpm('cpmcp', disk, boot, '31:')
        cpm('cpmcp', disk, work/'stat.com', files/'link.com', files/'linkcopy.txt','0:')
        for drive, names in LAYOUT.items():
            items = []
            for name in names.split()+EXTRAS[drive].split():
                filename = name if '.' in name else name+'.com'
                items.append(tree/'build/utilities'/filename.upper() if name in BUILT else files/filename)
            cpm('cpmcp',dest/f'drive{drive}.dsk', *items, '0:')
        report = json.loads((dest/'map.json').read_text())
        report['data_sha256'] = digest(disk)
        for drive in 'befg':
            report['storage']['drives'][drive.upper()]['sha256'] = digest(dest/f'drive{drive}.dsk')
        write(dest/'map.json', report)
        write(kit/'manifests'/key.with_suffix('.json'), inventory(dest))


def package(downloads, kit, work):
    if kit.exists():
        raise FileExistsError(kit)
    for name, expected in INPUTS.items():
        path = downloads/(name+'.zip')
        if digest(path) != expected:
            raise ValueError(name+' checksum')
        with ZipFile(path) as z:
            z.extractall(work)
    (work/'BetterCPM-Banked-1.0').rename(kit)
    tree = work/'tree'
    build(tree)
    for variant in ('basic','ansi'):
        subprocess.run([sys.executable,'-B',tree/'tools/build_banked_modules.py',kit/'source/profile',
                        '--demo',kit/'source/demo','--monitor',variant,'--output',tree/'factory'/variant],
                       check=True,cwd=tree)
    populate(tree, kit, work, work)
    for folder in ('src','tools','third_party/ted'):
        shutil.copytree(tree/folder,kit/'source'/folder,dirs_exist_ok=True)
    shutil.copytree(work/'BetterCPM-1.4.1-Documentation',kit/'Documentation/Standard-1.4.1')
    shutil.copytree(ROOT/'third_party/zsm4',kit/'source/third_party/zsm4')
    shutil.copyfile(ROOT/'docs/releases/BANKED-1.0.1.md',kit/'README.md')
    for name in ('BANKED-1.0.1-AUDIT.md','BANKED-ROADMAP.md'):
        shutil.copyfile(ROOT/'docs/engineering'/name, kit/'source/docs/engineering'/name)
    shutil.copyfile(kit/'README.md', kit/'source/docs/releases/BANKED-1.0.1.md')
    evidence = ROOT/'docs/engineering/evidence/banked-1.0.1'
    results = json.loads((evidence/'utilities.json').read_text())
    for row in results:
        path = kit/'manifests'/(row['profile']+'.json')
        actual = sha256(json.dumps(json.loads(path.read_text()),sort_keys=True).encode()).hexdigest()
        if actual != row['manifest']:
            raise ValueError('qualification mismatch for '+row['profile'])
    shutil.copytree(evidence,kit/'source/docs/engineering/evidence/banked-1.0.1')
    meta = json.loads((kit/'RELEASE.json').read_text())
    meta['base_revision'] = meta.pop('revision')
    meta.pop('qualified_guest')
    meta.update(product='BetterCP/M Banked 1.0.1', status='engineering candidate', inputs=INPUTS)
    write(kit/'RELEASE.json', meta)
    (kit/'Start.command').chmod(0o755)
    (kit/'SHA256SUMS').write_text(''.join(f'{digest(f)}  {f.relative_to(kit)}\n'
        for f in sorted(kit.rglob('*')) if f.is_file() and f != kit/'SHA256SUMS'))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        package(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(folder))
