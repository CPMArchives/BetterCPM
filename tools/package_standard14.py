"""Build the eight Standard 1.4 core candidates from qualified media and frozen sources."""
import argparse
import io
import json
from pathlib import Path
import tarfile
from zipfile import ZipFile

import build_standard14_documentation as documentation
from build_qualified_cpmsim import offline_inputs, source_archive, verified_sources
from package_release_candidates import (ROOT, checked_name, encoded, git, package_license_files,
                                        sha, write_package)
from qualify_standard14_utilities import PUBLISHED, file_hash
from release_source import forbidden_digests, verify_members
from verify_standard14 import check, read
from verify_standard14_platforms import PLATFORMS, media, trs_checks

STATUS = 'CANDIDATE; NOT ACCEPTED'
INDEX = 'BetterCPM-1.4-CANDIDATE.json'
SOURCE = 'BetterCPM-1.4-Source-candidate'
LABELS = dict(cpmsim='cpmsim', trs80gp='Model4', trs80m2='Model2')
EVIDENCE = ROOT/'docs/releases/evidence'
TEMPLATES = ROOT/'packaging/1.4'


def qualification():
    phase = read(EVIDENCE/'1.4-phase6/platforms.json')
    utilities = read(EVIDENCE/'1.4-utilities/result.json')
    check(phase['pending'], [], 'desktop qualification')
    check(set(phase['platforms']), set(PLATFORMS), 'emulator targets')
    for target, row in phase['platforms'].items():
        check(row['status'], 'PASS', target)
    check(utilities['source'], phase['source'], 'Utilities revision')
    for target in LABELS:
        check(utilities['platforms'][target]['system_sha256'],
              phase['platforms'][target]['system_sha256'], target+' Utilities pairing')
    return phase, utilities


def read_utilities(directory, evidence):
    # The large native companions are identical in both input ZIPs. Read them once.
    images, companions = {}, {}
    for group in ('common', 'model2'):
        path = directory/group/'BetterCPM-Utilities-package.zip'
        with path.open('rb') as stream:
            check(file_hash(stream), evidence['archives'][group], group+' engineering archive')
        with ZipFile(path) as archive:
            for target, row in evidence['platforms'].items():
                if (target == 'trs80m2') != (group == 'model2'):
                    continue
                pair = {}
                for role in ('primary', 'companion'):
                    item = row[role]
                    name = checked_name(item['image'])
                    data = archive.read(name)
                    check(sha(data), item['image_sha256'], name)
                    pair[name] = data
                images[target] = pair
            if group == 'common':
                for name in archive.namelist():
                    if name != 'Utilities-SHA256SUMS.txt' and not name.endswith(
                            ('.dmk', '.dsk', '.dmk.json', '.dsk.json')):
                        companions[checked_name(name)] = archive.read(name)
    check(len(companions), evidence['shared_companions'], 'native companions')
    return images, companions


def frozen_source(companions, revision):
    # The checked native DASM snapshot contains the release-selected repository.
    # Using it also keeps later qualification tools out of the original build inputs.
    tracked = {}
    with tarfile.open(fileobj=io.BytesIO(companions['BetterCPM-DASM-SOURCE.tar.gz']),
                      mode='r|gz') as archive:
        for member in archive:
            name = checked_name(member.name.removeprefix('BetterCPM-source/'))
            if not member.isfile() or name == member.name or name in tracked:
                raise ValueError('unexpected source member '+member.name)
            tracked[name] = archive.extractfile(member).read()
    manifest = json.loads(tracked.pop('DASM-SOURCE-MANIFEST.json'))
    check(manifest['repository_commit'], revision, 'source revision')
    if manifest['files'] != {n:sha(b) for n,b in tracked.items()}:
        raise ValueError('frozen source inventory differs')
    return tracked, manifest['files']


def host_kit(tracked, upstream, runtime, identity):
    pin = json.loads(tracked['third_party/z80pack/upstream.json'])
    expected = offline_inputs(pin['commit'])
    payload = source_archive(upstream, pin['commit'], expected)
    verified_sources(payload, expected)
    receipt = read(runtime/'environment.json')
    check(receipt['status'], 'BUILT', 'runtime')
    check(receipt['profile'], 'runtime', 'emulator profile')
    check(receipt['upstream'], pin, 'upstream pin')
    check(receipt['builder_sha256'], sha(tracked['tools/build_qualified_cpmsim.py']), 'builder')
    check(receipt['source_archive_sha256'], sha(payload), 'offline emulator input')
    dep = 'dependencies/z80pack-cpmsim-'+pin['commit']+'.tar'
    names = {n for n in tracked if n.startswith('third_party/z80pack/')}
    names.update(('tools/build_qualified_cpmsim.py', 'tools/cpmsim_terminal.py',
                  'metadata/component-registry.json', 'metadata/component-inputs.json',
                  'metadata/component-baselines.json', 'LICENSE', 'COPYING', 'NOTICE',
                  'LICENSES/CC-BY-4.0.txt', 'docs/LICENSING.md'))
    plans = json.loads(tracked['metadata/component-inputs.json'])['components']
    for owner in ('utility:R', 'utility:W', 'utility:MOUNT'):
        names.update(plans[owner]['files'])
    host = {'host/BetterCPM/'+n:tracked[n] for n in names}
    host['host/BetterCPM/'+dep] = payload
    host['host/BetterCPM/SOURCE-IDENTITY.json'] = identity
    for name in ('r', 'w', 'mount'):
        path = 'cpmtools/'+name+'.com'
        data = (runtime/'z80pack'/path).read_bytes()
        check(sha(data), receipt['guest_utilities'][path], path)
        host['host/guest-tools/'+name.upper()+'.COM'] = data
    return host, {'source/'+dep:payload}


def system_files(folder, target, phase):
    identity, image, packages = media(folder, target)
    reference = phase['platforms'][target]
    if identity['revision'] not in (phase['source'], PUBLISHED):
        raise ValueError('unexpected System revision')
    check(sha(json.dumps(identity['inputs'], sort_keys=True).encode()), phase['inputs_sha256'], target)
    check(identity['assembler_sha256'], phase['assembler_sha256'], target+' assembler')
    check(packages, reference['companions'], target+' SYSTEM.SYS')
    data = image.read_bytes()
    check(sha(data), reference['system_sha256'], target+' System')
    files = {'images/'+image.name:data}
    if target != 'cpmsim':
        checks = trs_checks(folder, target, sha(data), EVIDENCE/'1.4-phase6'/target)
        check(checks['status'], 'PASS', target+' desktop')
        check(checks['desktop_receipts'], reference['desktop_receipts'], target+' receipts')
    if target != 'trs80m2':
        files['images/diskdefs'] = (image.parent/'diskdefs').read_bytes()
        if target == 'cpmsim':
            files['images/BetterCPM-Work-332K.dsk'] = b'\xe5'*len(data)
        else:
            work = (image.parent/'work-image').read_bytes()
            check(sha(work), read(image.parent/'report.json')['work_image_sha256'], 'Model 4 work')
            files['images/BetterCPM-Work-800K.dmk'] = work
    return image.name, files


def build(phase6, utilities, upstream, runtime, output):
    if git('status', '--porcelain', '--untracked-files=no').strip():
        raise ValueError('commit tracked changes before assembling candidates')
    revision = git('rev-parse', 'HEAD').decode().strip()
    phase, results = qualification()
    output.mkdir(parents=True, exist_ok=False)
    doc = documentation.build(output, revision)
    assets = [{k:doc[k] for k in ('filename','sha256','size_bytes')}]
    images, native = read_utilities(utilities, results)
    tracked, manifest = frozen_source(native, phase['source'])
    # Retain the original native companions. Record the host-only correction
    # in the editable Source kit and keep its checksum inventory exact.
    tool = 'tools/build_source_disk.py'
    original = manifest[tool]
    tracked[tool] = git('show', revision+':'+tool)
    manifest[tool] = sha(tracked[tool])
    host_update = {tool:dict(original=original, delivered=manifest[tool], commit=revision)}
    tracked['packaging/1.4/third-party-notices.json'] = (TEMPLATES/'third-party-notices.json').read_bytes()
    identity = encoded(dict(source_commit=phase['source'], published_media_commit=PUBLISHED, status=STATUS))
    host, dependencies = host_kit(tracked, upstream, runtime, identity)
    forbidden = forbidden_digests(ROOT)
    inspected = set()

    def write(package, name, files, readme, evidence, platforms):
        files.update(package_license_files(tracked, package, '1.4'))
        for n, data in tracked.items():
            if n.startswith('third_party/') and any(key in Path(n).name.lower() for key in
                    ('license','permission','provenance','copying','notice')):
                files['licenses/'+n] = data
        files['SOURCE-IDENTITY.json'] = identity
        files['README.txt'] = (readme+'\nVerify SHA256SUMS.txt before use. Keep the licenses and notices.\n'
                               'This candidate has not been accepted for publication.\n').encode()
        if package != 'source':
            files['SOURCE-DOWNLOAD.json'] = encoded(offer)
            files['THIRD-PARTY-NOTICES.txt'] += ('\nMatching source in '+offer['filename']+'\n').encode()
        verify_members(files, forbidden, inspected)
        record = dict(schema=1, package=package, version='1.4', status=STATUS,
                      source_commit=phase['source'], packaging_commit=revision,
                      accepted_commit=None, tag=None, platforms=platforms, evidence=evidence,
                      files={n:sha(data) for n,data in files.items()})
        result = write_package(output/(name+'.zip'), name, files, record)
        assets.append(result)
        print(package, result['sha256'], flush=True)
        return result

    source = {'source/BetterCPM/'+n:tracked[n] for n in manifest}
    source.update(dependencies)
    source.update({'source/native-companions/'+n:data for n,data in native.items()})
    source['source/BetterCPM/SOURCE-IDENTITY.json'] = encoded(
        dict(json.loads(identity), host_updates=host_update))
    source['source/BetterCPM/SOURCE-FILES.json'] = encoded(manifest)
    offer = write('source', SOURCE, source, (TEMPLATES/'README-Source.txt').read_text(),
                  dict(source_files=len(manifest), native_companions=len(native), host_updates=host_update), list(LABELS.values()))
    offer = dict(offer, source_commit=phase['source'])
    for target, label in LABELS.items():
        name, system = system_files(phase6/target, target, phase)
        if target == 'cpmsim':
            root, = (phase6/target/'out').glob('release-*/z80pack')
            members = {x['name']:x['sha256'] for x in read(root/'report.json')['included']}
            for path, data in host.items():
                if path.startswith('host/guest-tools/'):
                    check(sha(data), members[Path(path).name], path+' System copy')
            system.update(host)
        proof = dict(image=name, sha256=phase['platforms'][target]['system_sha256'])
        write('system-'+label.lower(), 'BetterCPM-1.4-System-'+label+'-candidate', system,
              (TEMPLATES/('README-System-'+label+'.txt')).read_text(), proof, [label])
        pair = images[target]
        row = results['platforms'][target]
        info = (TEMPLATES/'README-Utilities.txt').read_text().format(
            platform=label, primary=row['primary']['image'], companion=row['companion']['image'])
        write('utilities-'+label.lower(), 'BetterCPM-Utilities-1.4-'+label+'-candidate',
              {'images/'+label+'/'+n:data for n,data in pair.items()}, info,
              dict(images={n:sha(b) for n,b in pair.items()}, system_sha256=proof['sha256']), [label])
    index = encoded(dict(schema=1, version='1.4', status=STATUS, accepted_commit=None, tag=None,
                         source_commit=phase['source'], packaging_commit=revision, assets=assets))
    (output/INDEX).write_bytes(index)
    sums = ''.join(a['sha256']+'  '+a['filename']+'\n' for a in assets)
    (output/'SHA256SUMS.txt').write_text(sums+sha(index)+'  '+INDEX+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('phase6', 'utilities', 'upstream', 'runtime', 'output'):
        parser.add_argument('--'+key, required=True, type=Path)
    build(**vars(parser.parse_args()))
