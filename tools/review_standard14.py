"""Freeze a reproducible Standard 1.4 review bundle without tagging or publishing."""
import argparse
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from build_source_disk import extract_files
from package_release_candidates import encoded, sha
from test_pds_memory_boundary import check as boundary
from verify_standard14 import check, read
from verify_standard14_archives import SOURCE, digest, exercise, validate_index


def native(root, sources):
    """Compare every archived source with its host bytes after CP/M text conversion."""
    diskdir = root/'build/trs80'
    images = sorted(diskdir.glob('BetterCPM-Sources-*-80T-DS-800K.img'))
    files, notes = set(), 0
    for number, image in enumerate(images, 1):
        volume = extract_files(image.read_bytes())
        rows = volume.pop((0, 'SOURCES.DOC')).rstrip(b'\x1a').decode('ascii').splitlines()[4:]
        volume.pop((0, 'README.DOC'))
        for row in rows:
            disk, name, path = row.split(maxsplit=2)
            if int(disk) != number:
                continue
            if path in files or not path.startswith('src/') or '..' in Path(path).parts:
                raise ValueError('invalid source map entry '+path)
            files.add(path)
            raw = (sources/path).read_bytes()
            notes += int(not raw.isascii())
            expected = raw.replace(b'\r\n', b'\n').replace(b'\r', b'\n').replace(b'\n', b'\r\n')+b'\x1a'
            delivered = volume.pop((0, name.removeprefix('0:')))
            if delivered != expected.ljust((len(expected)+127)//128*128, b'\x1a'):
                raise ValueError('source content differs for '+path)
        if volume:
            raise ValueError('unmapped native files')
    expected = {n for n in read(sources/'SOURCE-FILES.json') if n.startswith('src/')}
    check(files, expected, 'native source coverage')
    return dict(files=len(files), volumes=len(images), utf8_files=notes,
                logical_images={p.name:digest(p) for p in sorted(diskdir.glob('BetterCPM-*.img'))})


def runtime(offline):
    kits = [offline/'runtime', offline/'compact']
    first, second = [read(path/'environment.json') for path in kits]
    for key in ('source_archive_sha256', 'builder_sha256', 'upstream', 'patched_input_sha256',
                'executables', 'guest_utilities'):
        if first[key] != second[key]:
            raise ValueError('standalone and Source builds differ for '+key)
    for key in ('executables','guest_utilities'):
        for name, value in first[key].items():
            for kit in kits:
                check(digest(kit/'z80pack'/name), value, name)
    return {k:first[k] for k in ('executables','guest_utilities','source_archive_sha256')}


def proposed_downloads(index):
    # Only a filename mapping. The wrapper, receipts and tag have no release URL.
    assets = []
    for row in index['assets']:
        stem = row['filename'].removesuffix('-candidate.zip')
        assets.append(dict(filename=stem+'.zip', reviewed_filename=row['filename'],
                           sha256=row['sha256'], size_bytes=row['size_bytes']))
    return dict(schema=1, version='1.4', release_title='BetterCP/M (Standard) 1.4',
                status='candidate', accepted_commit=None, tag=None, assets=assets,
                source_commit=index['source_commit'], packaging_commit=index['packaging_commit'])


def bundle(archives, evidence, destination):
    files = {'Candidates/'+p.name:p for p in archives.iterdir()}
    files.update({'Evidence/'+p.name:p for p in evidence.iterdir() if p.is_file()})
    sums = ''.join(digest(p)+'  '+n+'\n' for n,p in sorted(files.items())).encode()
    with ZipFile(destination, 'x') as archive:
        for name,path in sorted(files.items()):
            archive.writestr(ZipInfo(destination.stem+'/'+name), path.read_bytes())
        archive.writestr(ZipInfo(destination.stem+'/REVIEW-SHA256SUMS.txt'), sums)
    with ZipFile(destination) as archive:
        check(len(archive.namelist()), len(files)+1, 'wrapper membership')
        check(archive.read(destination.stem+'/REVIEW-SHA256SUMS.txt'), sums, 'wrapper ledger')
        for name,path in files.items():
            check(sha(archive.read(destination.stem+'/'+name)), digest(path), name)
    return dict(filename=destination.name, size_bytes=destination.stat().st_size,
                sha256=digest(destination))


def review(archives, repeat, offline, work, z80pack):
    index = validate_index(archives)
    check(validate_index(repeat), index, 'independent assembly')
    for p in archives.iterdir():
        other = repeat/p.name
        if p.samefile(other) or digest(p) != digest(other):
            raise ValueError('need separate, matching archive sets')
    work.mkdir(parents=True, exist_ok=False)
    evidence = work/'Evidence'
    evidence.mkdir()
    results = exercise(archives, offline, work/'checks', z80pack)
    media = offline/'media'
    roots = dict(z80pack=media/'cpmsim/work/profiles/cpmsim-fullram/z80pack',
                 model4=media/'trs80gp/work/trs80gp',
                 trs80m2=media/'trs80m2/work/profiles/model2-fullram/trs80m2')
    results['reader_boundaries'] = {name:boundary(root,name) for name,root in roots.items()}
    results['offline_runtime'] = runtime(offline)
    source = offline/SOURCE/'source/BetterCPM'
    results['native_source'] = native(roots['model4'], source)
    root = Path(__file__).resolve().parents[1]
    inventory = work/'inventory.json'
    subprocess.run([sys.executable, '-B', root/'tools/test_utilities_inventory.py',
                    '--artifacts', source, '--images', media/'common', '--model2-artifacts', source,
                    '--model2-images', media/'model2', '--output', inventory], check=True)
    expected = root/'docs/releases/evidence/1.4-utilities/inventory.json'
    check(digest(inventory), digest(expected), 'independent Utilities readback')
    results['utilities_inventory_sha256'] = digest(inventory)
    if 'RESPACK matches resident.bin' not in (offline/'native.log').read_text():
        raise ValueError('missing native build test')
    results['native_build_work_respack'] = 'PASS'
    results['repeat_assembly'] = 'PASS'
    results['status'] = 'PASS_STANDARD_14_CANDIDATE_CHECKS'
    (evidence/'summary.json').write_bytes(encoded(results))
    (evidence/'release-assets-1.4.json').write_bytes(encoded(proposed_downloads(index)))
    for target in results['platforms']:
        record = read(work/'checks'/target/'install/result.json')
        (evidence/(target+'-install.json')).write_bytes(encoded(record))
    name = 'BetterCPM-1.4-review-'+index['packaging_commit'][:8]+'.zip'
    receipt = bundle(archives, evidence, work/name)
    (evidence/'review-bundle.json').write_bytes(encoded(receipt))
    print(receipt)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archives','repeat','offline','work'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--z80pack', type=Path, default=Path.home()/'projects/git/z80pack')
    if not __debug__:
        parser.error('enable Python assertions')
    review(**{k:v.resolve() for k,v in vars(parser.parse_args()).items()})
