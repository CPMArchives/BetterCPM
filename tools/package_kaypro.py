#!/usr/bin/env python3
"""Build raw-sector Kaypro releases and optional VirtualKaypro test media."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

from kaypro_media import image
from release_source import source_files, forbidden_digests, verify_members

ROOT = Path(__file__).resolve().parents[1]
sha = lambda data: hashlib.sha256(data).hexdigest()
encoded = lambda obj: (json.dumps(obj, indent=2, sort_keys=True)+'\n').encode()


def archive(path, files):
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as bundle:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            bundle.writestr(entry, data)
    with zipfile.ZipFile(path) as bundle:
        if bundle.testzip() is not None or set(bundle.namelist()) != set(files):
            raise ValueError('archive structural check failed: '+path.name)
        for name, data in files.items():
            if bundle.read(name) != data:
                raise ValueError('archive readback differs: '+name)
    return {'name': path.name, 'bytes': path.stat().st_size,
            'sha256': sha(path.read_bytes()),
            'members': {name: {'bytes': len(data), 'sha256': sha(data)}
                        for name, data in sorted(files.items())}}


def read_json(path):
    return json.loads(Path(path).read_text())


def verify_disk(work, disk, files):
    verify_disk_image(work, (work/'disks'/disk).read_bytes(), files, disk)


def verify_disk_image(work, data, files, label):
    path = work/f'.kaypro-verify-{label}.img'
    path.write_bytes(data)
    subprocess.run(['fsck.cpm', '-T', 'raw', '-f', 'bettercpm-kaypro',
                    '-n', str(path)], cwd=work, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    extracted = work/'readback.tmp'
    try:
        for name, row in files.items():
            subprocess.run(['cpmcp', '-T', 'raw', '-f', 'bettercpm-kaypro',
                            str(path), '0:'+name, str(extracted)], cwd=work,
                           check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
            if sha(extracted.read_bytes()) != row['cpm_sha256']:
                raise ValueError(f'{label}: independent file readback differs: {name}')
            extracted.unlink()
    finally:
        path.unlink(missing_ok=True)
        extracted.unlink(missing_ok=True)


def raw_kaypro_image(data, model, sides):
    footer = f'5m512z10p{sides}s40t1d2i1l0h\n'.encode().ljust(128, b'\0')
    if len(data) < 128 or data[-128:] != footer:
        raise ValueError(f'{model}: missing or unexpected VirtualKaypro footer')
    raw = data[:-128]
    expected = 40*sides*10*512
    if len(raw) != expected:
        raise ValueError(f'{model}: expected {expected} raw sector bytes; got {len(raw)}')
    return raw


def flashfloppy_img_cfg():
    return b'''# Kaypro II and Kaypro IV (4/83), 40-track MFM DD sector images.
# Copy this file to the root or FF/ directory of a FlashFloppy USB drive.

[ssdd40]
cyls = 40
heads = 1
file-layout = interleaved
interleave = 3
mode = mfm
rpm = 300
secs = 10
bps = 512
tracks = 0-39.0
id = 0

[dsdd40]
cyls = 40
heads = 2
file-layout = interleaved
interleave = 3
mode = mfm
rpm = 300
secs = 10
bps = 512
tracks = 0-39.0
id = 0
tracks = 0-39.1
id = 10
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-ii', type=Path, required=True)
    p.add_argument('--image-iv', type=Path, required=True)
    p.add_argument('--acceptance-ii', type=Path, required=True)
    p.add_argument('--acceptance-iv', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                     text=True).strip()
    if subprocess.check_output(['git', 'diff', 'HEAD', '--name-only'], cwd=ROOT):
        p.error('commit tracked source changes before packaging')

    source = source_files(ROOT)
    source = {name: data for name, data in source.items()
              if not name.startswith('docs/') or
              (not name.startswith(('docs/engineering/evidence/',
                                    'docs/releases/evidence/')) and
               Path(name).suffix.lower() in
               ('.md', '.txt', '.json', '.tsv', '.py', '.mac', '.inc', '.patch',
                '.fdf', '.html', '.css'))}
    verify_members(source, forbidden_digests(ROOT))
    source_manifest = {name: sha(data) for name, data in sorted(source.items())}
    source_identity = {'source_commit': commit, 'target': 'kaypro',
                       'version': '1.3',
                       'status': 'release candidate; hardware-target raw images',
                       'selected_sources_sha256': sha(encoded(source_manifest))}
    source['SOURCE-FILES.json'] = encoded(source_manifest)
    source['SOURCE-IDENTITY.json'] = encoded(source_identity)
    source['KAYPRO-INSTALLATION.md'] = (ROOT/'docs/platform/KAYPRO-INSTALLATION.md').read_bytes()
    source_record = archive(out/'BetterCPM-1.3-Kaypro-Source.zip',
                            {'BetterCPM-Kaypro-source/'+n: data
                             for n, data in source.items()})

    packages = []
    virtualkaypro_media = {}
    for model, sides, image_arg, accept_arg in (
            ('II', 1, a.image_ii.resolve(), a.acceptance_ii.resolve()),
            ('IV', 2, a.image_iv.resolve(), a.acceptance_iv.resolve())):
        candidate = read_json(image_arg/'candidate.json')
        if (candidate.get('target') != 'kaypro' or candidate.get('model') != model or
                candidate.get('status') != 'release identity; guest checks pending'):
            p.error(f'{model}: build is not an assigned release-identity candidate')
        if candidate['contract']['source_revision'] != commit:
            p.error(f'{model}: build source revision differs from HEAD')
        checks = {}
        for name in ('startup', 'core', 'admin', 'utilities', 'ansi', 'display', 'disks-v2'):
            result = read_json(accept_arg/name/'result.json')
            if result.get('status') != 'PASS' or result.get('model', model).upper() != model:
                p.error(f'{model}: failed or mismatched acceptance gate {name}')
            if result.get('compatibility_id') not in (None, candidate['contract']['compatibility_id']):
                p.error(f'{model}: {name} result belongs to another system identity')
            checks[name] = result

        utility_manifest = read_json(image_arg/'utilities-manifest.json')
        diskdefs = (image_arg/'diskdefs').read_bytes()
        emulator_media = {
            'System.logdisk': (image_arg/'disks/drivea.logdisk').read_bytes(),
            'Work-Blank.logdisk': image(sides, bytes(160*128), []),
            'diskdefs': diskdefs,
        }
        hardware_media = {}
        system_files = candidate['files']
        volumes = []
        system_raw = raw_kaypro_image(emulator_media['System.logdisk'], model, sides)
        system_name = 'System.ssdd40.img' if sides == 1 else 'System.dsdd40.img'
        verify_disk_image(image_arg, system_raw, system_files, f'{model}-system')
        hardware_media[system_name] = system_raw
        volumes.append({'name': system_name, 'sha256': sha(system_raw),
                        'bytes': len(system_raw), 'files': system_files})
        for index, row in enumerate(utility_manifest['disks'], start=1):
            logdisk_name = f'Utilities-{index:02d}.logdisk'
            name = f'Utilities-{index:02d}.ssdd40.img' if sides == 1 else f'Utilities-{index:02d}.dsdd40.img'
            data = (image_arg/'disks'/row['disk']).read_bytes()
            emulator_media[logdisk_name] = data
            raw = raw_kaypro_image(data, model, sides)
            verify_disk_image(image_arg, raw, row['files'], f'{model}-utilities-{index:02d}')
            hardware_media[name] = raw
            verify_disk(image_arg, row['disk'], row['files'])
            volumes.append({'name': name, 'sha256': sha(raw),
                            'bytes': len(raw), 'files': row['files']})
        work_raw = raw_kaypro_image(emulator_media['Work-Blank.logdisk'], model, sides)
        work_name = 'Work-Blank.ssdd40.img' if sides == 1 else 'Work-Blank.dsdd40.img'
        verify_disk_image(image_arg, work_raw, {}, f'{model}-work-blank')
        hardware_media[work_name] = work_raw
        geometry = {'cylinders': 40, 'heads': sides,
                    'sectors_per_track_per_head': 10, 'bytes_per_sector': 512,
                    'recording': 'MFM DD, 300 RPM',
                    'sector_ids': {'side_0': '0-9',
                                   'side_1': '10-19' if sides == 2 else None},
                    'physical_interleave': 3,
                    'physical_interleave_evidence': (
                        'FlashFloppy Kaypro DS/DD profile' if sides == 2 else
                        'inferred from FlashFloppy Kaypro DS/DD profile; not independently established for SS'),
                    'image_layout': 'interleaved cylinder/head, ascending sector ID'}
        hardware_media['DISK-IMAGES.json'] = encoded({
            'format': 'headerless raw Kaypro MFM sector image',
            'model': model, 'geometry': geometry,
            'image_bytes': 40*sides*10*512,
            'container_footer_bytes_removed': 128,
            'geometry_reference': 'https://github.com/keirf/FlashFloppy/blob/master/examples/IMG.CFG#L713-L733',
            'images': [row['name'] for row in volumes]+[work_name],
        })
        hardware_media['IMG.CFG'] = flashfloppy_img_cfg()
        hardware_media['diskdefs'] = diskdefs
        hardware_media['KAYPRO-DISK-IMAGE-FORMAT.md'] = (
            ROOT/'docs/platform/KAYPRO-DISK-IMAGE-FORMAT.md').read_bytes()
        hardware_media['collection.json'] = encoded({
            'target': f'kaypro-{model.lower()}', 'version': '1.3', 'model': model,
            'geometry': geometry,
            'compatibility_id': candidate['contract']['compatibility_id'],
            'system_sha256': sha(system_raw), 'volumes': volumes,
            'work_template_sha256': sha(work_raw)})
        hardware_media['INSTALLATION.md'] = (ROOT/'docs/platform/KAYPRO-INSTALLATION.md').read_bytes()
        hardware_media['SOURCE-IDENTITY.json'] = encoded(source_identity)
        hardware_media['SOURCE-OFFER.txt'] = (
            b'Complete corresponding source is provided in '
            b'BetterCPM-1.3-Kaypro-Source.zip at the same release location.\n'
            b'This release does not include an emulator, ROMs, or original disks.\n')
        for name in ('LICENSE', 'COPYING', 'NOTICE', 'LICENSES/CC-BY-4.0.txt',
                     'docs/LICENSING.md', 'packaging/1.3/third-party-notices.json'):
            hardware_media['licenses/'+name] = (ROOT/name).read_bytes()
        for gate, result in checks.items():
            hardware_media[f'Evidence/{gate}.json'] = encoded(result)
        model_dir = f'Kaypro-{model}'
        for name, data in emulator_media.items():
            if name.endswith('.logdisk'):
                virtualkaypro_media[f'{model_dir}/{name}'] = data
        virtualkaypro_media[f'{model_dir}/diskdefs'] = diskdefs
        virtualkaypro_media[f'{model_dir}/MEDIA-IDENTITY.json'] = encoded({
            'format': 'VirtualKaypro SectorFloppyImage .logdisk container',
            'model': model, 'sides': sides, 'tracks': 40,
            'sectors_per_side_per_track': 10, 'sector_bytes': 512,
            'footer_bytes': 128,
            'role': 'optional emulator test media; not the hardware release format'})
        virtualkaypro_media[f'{model_dir}/INSTALLATION.md'] = (
            b'Optional VirtualKaypro media for testing only. The Kaypro release targets hardware; '
            b'these emulator-container files are supplied separately. Stock VirtualKaypro has '
            b'a documented WD1793 write-DRQ status defect. See docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md.\n')
        archive_name = f'BetterCPM-1.3-Kaypro-{model}.zip'
        record = archive(out/archive_name,
                         {archive_name[:-4]+'/'+name: data
                          for name, data in hardware_media.items()})
        packages.append({'model': model, 'candidate': candidate['contract'],
                         'collection': json.loads(hardware_media['collection.json']),
                         'acceptance': checks, 'archive': record})

    virtual_name = 'BetterCPM-1.3-Kaypro-VirtualKaypro-Test-Media.zip'
    virtualkaypro_media['README.txt'] = (
        b'Optional VirtualKaypro test media for the BetterCP/M Kaypro II/IV release.\n'
        b'These .logdisk files use VirtualKaypro\'s image container and are not the hardware release images.\n'
        b'The stock emulator is known to mishandle WD1793 write-DRQ status. See docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md.\n')
    virtualkaypro_media['docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md'] = (
        ROOT/'docs/platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md').read_bytes()
    virtualkaypro_media['docs/platform/patches/virtualkaypro-wd1793-drq-status.patch'] = (
        ROOT/'docs/platform/patches/virtualkaypro-wd1793-drq-status.patch').read_bytes()
    virtualkaypro_media['tools/kaypro/FdcDrqCheck.java'] = (
        ROOT/'tools/kaypro/FdcDrqCheck.java').read_bytes()
    virtual_record = archive(out/virtual_name,
                             {virtual_name[:-4]+'/'+name: data
                              for name, data in virtualkaypro_media.items()})

    ledger = {'status': 'CANDIDATE; NOT FOR PUBLICATION', 'version': '1.3',
              'target': 'kaypro-ii-iv', 'source': source_identity,
              'models': packages, 'virtualkaypro_test_media': virtual_record,
              'source_archive': source_record,
              'emulator': {'bundled': False,
                           'stock_virtualkaypro_writes': 'known failure',
                           'release_blocker': False,
                           'role': 'optional test tool; not a product dependency'},
              'physical_hardware': 'not directly tested; hardware images are raw Kaypro sector payloads',
              'existing_1_3_assets': 'unchanged; additive candidate only'}
    (out/'KAYPRO-RELEASE.json').write_bytes(encoded(ledger))
    rows = [item['archive'] for item in packages]+[virtual_record, source_record]
    sums = ''.join(row['sha256']+'  '+row['name']+'\n' for row in rows)
    sums += sha((out/'KAYPRO-RELEASE.json').read_bytes())+'  KAYPRO-RELEASE.json\n'
    (out/'SHA256SUMS-Kaypro-1.3.txt').write_text(sums)
    print(out, flush=True)


if __name__ == '__main__':
    main()
