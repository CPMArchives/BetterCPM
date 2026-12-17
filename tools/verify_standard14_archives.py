"""Read the shipped ZIPs, compare reconstructed media and exercise private copies."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from package_standard14 import INDEX, LABELS, SOURCE, STATUS, qualification
from package_release_candidates import checked_name, encoded, sha
from qualify_standard14_utilities import file_hash, run_guest
from qualify_trs80_z80 import run as install_trs
from release_documentation import check_links
from release_source import forbidden_digests, verify_members
from verify_standard14 import check, read
from verify_standard14_platforms import media, PLATFORMS

ROOT = Path(__file__).resolve().parents[1]
DOC = 'BetterCPM-1.4-Documentation-candidate'
EXPECTED = {SOURCE:'source', DOC:'documentation'}
for label in LABELS.values():
    EXPECTED['BetterCPM-1.4-System-'+label+'-candidate'] = 'system-'+label.lower()
    EXPECTED['BetterCPM-Utilities-1.4-'+label+'-candidate'] = 'utilities-'+label.lower()


def digest(path):
    with path.open('rb') as f:
        return file_hash(f)


def members(path):
    prefix = path.stem+'/'
    files = {}
    with ZipFile(path) as z:
        for entry in z.infolist():
            key = checked_name(entry.filename)
            name = key.removeprefix(prefix)
            if (key == name or not name or Path(name).as_posix() != name or
                    entry.is_dir() or name in files):
                raise ValueError('unexpected or duplicate archive member '+key)
            files[name] = z.read(entry)
    sums = files.pop('SHA256SUMS.txt')
    expected = ''.join(sha(b)+'  '+n+'\n' for n,b in sorted(files.items())).encode()
    if sums != expected:
        raise ValueError(path.name+' inner checksums')
    record = json.loads(files.pop('RELEASE.json'))
    if record['files'] != {n:sha(b) for n,b in files.items()}:
        raise ValueError(path.name+' member manifest')
    return record, files


def validate_index(folder):
    index = read(folder/INDEX)
    check(index['version'], '1.4', 'index version')
    check(index['status'], STATUS, 'index status')
    check((index['accepted_commit'], index['tag']), (None, None), 'unpublished index')
    names = [row['filename'] for row in index['assets']]
    check(sorted(names), sorted(k+'.zip' for k in EXPECTED), 'candidate set')
    check(sorted(p.name for p in folder.iterdir()), sorted(names+[INDEX, 'SHA256SUMS.txt']), 'directory')
    lines = []
    for row in index['assets']:
        path = folder/row['filename']
        check(path.stat().st_size, row['size_bytes'], path.name+' length')
        check(digest(path), row['sha256'], path.name+' SHA-256')
        lines.append(row['sha256']+'  '+path.name)
    lines.append(digest(folder/INDEX)+'  '+INDEX)
    check((folder/'SHA256SUMS.txt').read_bytes(), ('\n'.join(lines)+'\n').encode(), 'outer checksums')
    return index


def audit(folder, offline=None):
    phase, utility = qualification()
    index = validate_index(folder)
    check(index['source_commit'], phase['source'], 'frozen build')
    source = next(r for r in index['assets'] if r['filename']==SOURCE+'.zip')
    images, counts = {}, {}
    forbidden, seen = forbidden_digests(ROOT), set()
    for stem, name in EXPECTED.items():
        record, files = members(folder/(stem+'.zip'))
        check(record['package'], name, stem)
        check((record['version'],record['status'],record['accepted_commit'],record['tag']),
              ('1.4',STATUS,None,None), name+' candidate')
        revision = index['packaging_commit'] if name=='documentation' else index['source_commit']
        check(record['source_commit'], revision, name+' revision')
        if name != 'documentation':
            check(record['packaging_commit'], index['packaging_commit'], name+' packaging')
            check(json.loads(files['SOURCE-IDENTITY.json'])['source_commit'], revision, name+' identity')
        verify_members(files, forbidden, seen)
        counts[name] = len(files)
        if offline and name in ('source', 'system-cpmsim'):
            for key, value in files.items():
                if key.startswith(('source/', 'host/')):
                    check(digest(offline/stem/key), sha(value), 'offline input '+key)
        if name == 'source':
            prefix = 'source/BetterCPM/'
            manifest = json.loads(files[prefix+'SOURCE-FILES.json'])
            actual = {k[len(prefix):]:sha(v) for k,v in files.items() if k.startswith(prefix)}
            for key in ('SOURCE-FILES.json','SOURCE-IDENTITY.json'):
                actual.pop(key)
            if actual != manifest or 'src/ccp/ccp.mac' not in actual:
                raise ValueError('incomplete Source kit')
            check(sum(n.startswith('source/native-companions/') for n in files),
                  utility['shared_companions'], 'source companions')
        elif name == 'documentation':
            check(len(record['evidence']['manuals']), 4, 'manuals')
            check(check_links(files), record['evidence']['local_links_checked'], 'manual links')
            base = 'Supporting-Reference/releases/evidence/'
            check(json.loads(files[base+'1.4-phase6/platforms.json']), phase, 'platform record')
            check(json.loads(files[base+'1.4-utilities/result.json']), utility, 'Utilities record')
            for target in ('trs80gp','trs80m2'):
                for job, value in phase['platforms'][target]['desktop_receipts'].items():
                    check(sha(files[base+f'1.4-phase6/{target}/desktop-{job}/result.json']), value, job)
        else:
            check(json.loads(files['SOURCE-DOWNLOAD.json']), dict(source,source_commit=revision), name+' source')
            label, = record['platforms']
            check(label.lower(), name.split('-')[1], name+' platform')
            target, = [key for key,item in LABELS.items() if item==label]
            evidence = utility['platforms'][target]
            proof = record['evidence']
            delivered = {k:v for k,v in files.items() if k.startswith('images/')}
            if name.startswith('system-'):
                key = 'images/'+proof['image']
                expected = {key}
                if target != 'trs80m2':
                    work = 'BetterCPM-Work-'+('332K.dsk' if target=='cpmsim' else '800K.dmk')
                    expected.update(('images/diskdefs', 'images/'+work))
                check(set(delivered), expected, name+' files')
                check(sha(delivered[key]), evidence['system_sha256'], name+' media')
                check(proof['sha256'], evidence['system_sha256'], name+' manifest')
                images[target] = [delivered[key]]
            else:
                check(proof['system_sha256'], evidence['system_sha256'], name+' pairing')
                expected = {evidence[k]['image']:evidence[k]['image_sha256'] for k in ('primary','companion')}
                prefix = 'images/'+label+'/'
                check({k:sha(v) for k,v in delivered.items()}, {prefix+k:v for k,v in expected.items()}, name)
                check(proof['images'], expected, name+' manifest')
                images[target].extend(delivered[prefix+k] for k in expected)
        del files
    return dict(index_sha256=digest(folder/INDEX), assets=index['assets'], members=counts,
                source_commit=index['source_commit'], packaging_commit=index['packaging_commit'],
                status='PASS_ARCHIVE_AUDIT', release_acceptance='PENDING'), images


def exercise(archives, offline, output, z80pack):
    evidence, images = audit(archives, offline)
    output.mkdir(parents=True, exist_ok=False)
    phase, utilities = qualification()
    builds = offline/'media'
    simulator = offline/'compact/z80pack/cpmsim/cpmsim'
    results, rebuilt = {}, {}
    for target in PLATFORMS:
        root = builds if target in images else offline/'ports'
        _, path, companions = media(root/target, target)
        reference = phase['platforms'][target]
        check(digest(path), reference['system_sha256'], target+' offline System')
        check(companions, reference['companions'], target+' offline companions')
        rebuilt[target] = dict(system_sha256=digest(path), companions=companions)
    for target, disks in images.items():
        folder = builds/target
        _, image, _ = media(folder, target)
        group = builds/('model2' if target=='trs80m2' else 'common')
        row = utilities['platforms'][target]
        paths = [image, group/row['primary']['image'], group/row['companion']['image']]
        for data, path in zip(disks, paths):
            if path.read_bytes() != data:
                raise ValueError('offline reconstruction differs for '+path.name)
        case = output/target
        case.mkdir()
        # Boot the delivered image, using only the rebuilt symbols and geometry.
        report = read(image.parent/'report.json')
        (case/image.name).write_bytes(disks[0])
        if target == 'cpmsim':
            report['build_root'] = str(folder/'work/profiles/cpmsim-fullram/z80pack')
            check(report['validation']['acceptance']['status'], 'PASS', 'cpmsim acceptance')
        (case/'report.json').write_bytes(encoded(report))
        install = case/'install'
        if target == 'cpmsim':
            subprocess.run([sys.executable, '-B', ROOT/'tools/test_release_13_install.py',
                            '--system', case, '--output', install, '--simulator', simulator], check=True)
            check(read(install/'result.json')['status'], 'PASS_FOCUSED_INSTALL', 'cpmsim install')
        else:
            staged = folder/'work'/('trs80gp' if target=='trs80gp' else 'profiles/model2-fullram/trs80m2')
            install_trs(case, staged, install, z80pack)
            check(read(install/'result.json')['installed_protected_sha256'],
                  phase['platforms'][target]['z80']['installed_protected_sha256'], target+' install')
        result = run_guest(case/'guest', target, disks, folder, simulator, z80pack, extended=True)
        install_result = read(install/'result.json')
        check(install_result['filesystem_unchanged'], True, target+' preserved filesystem')
        results[target] = dict(**result, rebuilt_images={p.name:digest(p) for p in paths},
                               installed_protected_sha256=install_result['installed_protected_sha256'],
                               installation_and_cold_boot='PASS', extended_utility_checks='PASS')
        print(target, 'PASS', flush=True)
    evidence.update(status='PASS_RECONSTRUCTION_AND_CORE_GUESTS', platforms=results,
                    reconstructed=rebuilt,
                    additional_checks=['TED and DASM versions', 'SEARCH text match', 'MD5SUM list and check',
                                       'CRCKSUM list and eight checksums', 'PATCH one byte and COMPARE'])
    return evidence


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archives', type=Path)
    p.add_argument('--offline', type=Path, help='completed rebuild_standard14_archives.sh directory')
    p.add_argument('--z80pack', type=Path, default=Path.home()/'projects/git/z80pack')
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error('enable Python assertions')
    if args.offline:
        report = exercise(args.archives, args.offline.resolve(), args.output.resolve(), args.z80pack.resolve())
    else:
        report, _ = audit(args.archives)
        args.output.mkdir(parents=True, exist_ok=False)
    (args.output/'result.json').write_bytes(encoded(report))
    print(report['status'])
