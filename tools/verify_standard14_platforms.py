#!/usr/bin/env python3
"""Verify Standard 1.4 qualification against a second, clean media build."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

from verify_standard14 import check, production, read, sha, SUITE

S100 = {'altair': 7, 'cromemco': 8, 'imsai': 15}
KAYPRO = ('kaypro-ii', 'kaypro-iv')
TRS = ('trs80gp', 'trs80m2')
PLATFORMS = ('cpmsim', *TRS, *S100, 'romwbw', *KAYPRO)


def media(folder, target):
    """Return the input revision, System image, and every companion volume."""
    if target == 'cpmsim' or target in TRS:
        if target == 'cpmsim':
            root, = (folder/'out').glob('release-*/z80pack')
        else:
            root = folder/'systems'/target
        report = read(root/'report.json')
        path = root/report['image']
        check(sha(path), report['sha256'], target+' disk')
        if target == 'trs80gp':
            index, = [i for i, item in enumerate(report['included']) if item['name']=='SYSTEM.SYS']
            package = report['included'][index]['sha256']
            check(sha(root/f'artifact-{index}'), package, target+' package')
        else:
            package = report['package_sha256']
            check(sha(root/'SYSTEM.SYS'), package, target+' package')
        return report['source'], path, {'SYSTEM.SYS': package}
    platform = 'kaypro' if target in KAYPRO else target
    root, = (folder/'profiles').glob('*/'+platform)
    identity = read(root/'profile-state.json')['source']
    binary = root/'build'/platform
    other = {}
    if target in KAYPRO:
        path = binary/'disks/drivea.logdisk'
        for row in read(binary/'utilities-manifest.json')['disks']:
            name = row['disk']
            check(sha(binary/'disks'/name), row['sha256'], name)
            other[name] = row['sha256']
    elif target == 'romwbw':
        path = binary/'system.img'
        report = read(binary/'release.json')
        check(report['version'], '1.4', target)
        check(sha(path), report['system_sha256'], target)
    else:
        report = read(binary/'release/collection.json')
        check(report['version'], '1.4', target)
        check(len(report['volumes']), 4, target)
        for item in report['volumes']:
            file = binary/'release'/item['image']
            check(sha(file), item['sha256'], str(file))
            if item['volume'] == 'System':
                path = file
            else:
                other[file.name] = item['sha256']
        check(len(other), 3, target+' companion volumes')
    return identity, path, other


def read_pass(path, disk):
    record = read(path)
    check(record['status'], 'PASS', str(path))
    check(record['system_sha256'], disk, str(path))
    return record


def platform_checks(folder, target, disk):
    root = folder/'qualified'
    result = read_pass(root/'result.json', disk)
    gates = result['gates']
    check(len(gates), S100.get(target, 13), target+' gate count')
    for name, row in gates.items():
        detail = read(root/name/'result.json')
        check(detail['status'], 'PASS', target+' '+name+' detail')
        if 'system_sha256' in detail:
            check(detail['system_sha256'], disk, target+' '+name+' media')
        if 'status' in row:
            check(row['status'], 'PASS', target+' '+name)
        if 'exit_code' in row or 'status' not in row:
            check(row['exit_code'], 0, target+' '+name)
    suite = read_pass(root/'compatibility/result.json', disk)
    check(suite['suite_revision'], SUITE, target+' suite')
    groups = suite['groups']
    check(len(groups), 11, target+' independent groups')
    for group, data in groups.items():
        check(data['status'], 'PASS', group)
    check(suite.get('qualified_passes',suite.get('passes')), 269, target+' assertions')
    required = {'loader', 'collection-install'} if target == 'imsai' else {'install'}
    check(required.issubset(gates), True, target+' installation coverage')
    return dict(status='PASS', gates=sorted(gates), automatic_assertions=269, com_bytes=57344,
                **({'rom_sha256': result['rom_sha256']} if target=='romwbw' else {}),
                simulator_sha256=result.get('simulator_sha256') or result['emulator_sha256'],
                receipt_sha256=sha(root/'result.json'))


def kaypro_checks(folder, target, disk):
    model = target.split('-')[1].upper()
    binary = folder/'profiles'/target/'kaypro/build/kaypro'
    candidate = read(binary/'candidate.json')
    identity = candidate['contract']['compatibility_id']
    phases = ['disks-'+p for p in ('init','copy','check','protected-check','refusals','guards')]
    jobs = ('startup','system','admin','admin_refusals','utilities','display','ansi',
            'guards','display_guards',*phases)
    reports = {}
    for job in jobs:
        item = reports[job] = read(folder/job/'result.json')
        check(item['status'], 'PASS', target+' '+job)
        check(item['model'], model, target+' '+job)
        if job not in ('startup','admin_refusals','guards','display_guards'):
            check(item['compatibility_id'], identity, target+' '+job)
    check(reports['startup']['system_image_sha256'], disk, target+' boot')
    emulator = reports['startup']['emulator']
    check(emulator['write_drq_status_fix'], True, target+' DRQ')
    provenance = [read(folder/'admin/provenance.json')]
    provenance.extend(item['provenance'] for item in reports.values() if 'provenance' in item)
    for record in provenance:
        for field in ('jar_sha256', 'harness_sha256', 'wd1793_source_sha256'):
            check(record[field], emulator[field], target+' '+field)
    check(reports['system']['unloaded_com_bytes'], 57344, target+' capacity')
    check(sha(folder/'admin/cold-and-install/driveb.logdisk'),
          reports['admin']['installed_image_sha256'], target+' installed media')
    check(reports['admin']['installed_cold_boot'], True, target+' install')
    check(sorted(reports['admin']['installed_files']), sorted(candidate['files']), target+' installed files')
    refusals = reports['admin_refusals']['cases']
    check(sorted(item['case'] for item in refusals),
          ['missing-media','reserved-corruption','source-target-refusal'], target+' refusals')
    for row in refusals:
        check((row['status'],row['media_unchanged']), ('PASS',True), row['case'])
    names = [name[:-4] for volume in read(binary/'utilities-manifest.json')['disks']
             for name in volume['files'] if name.endswith('.COM')]
    check(sorted(reports['utilities']['utility_versions']), sorted(names), target+' utility versions')
    check([item['personality'] for item in reports['display']['checks']], ['ADM3A','VT52'], target+' display')
    cases = [case for job in phases for case in reports[job]['cases']]
    check(len(cases), 17, target+' DUP operations')
    checked = {item['case']: item for item in cases}
    check(checked['interrupted-copy']['boot_invalid'], True, target+' aborted clone')
    check(checked['wrong-current-drive']['media_unchanged'], True, target+' drive guard')
    check(checked['protected-media-check-with-ANSI']['target_unchanged'], True, target+' protected scan')
    check(len({row['case'] for row in cases}), 17, target+' distinct DUP operations')
    clone, = reports['disks-copy']['cases']
    check((clone['byte_identical'], clone['cold_boot']), (True, True), target+' clone')
    check(sha(folder/'disks-copy/copy/driveb.logdisk'), clone['sha256'], target+' clone bytes')
    for job, count in [('ansi',22),('guards',3),('display_guards',3)]:
        check(len(reports[job]['cases']), count, target+' '+job)
        cases.extend(reports[job]['cases'])
    for row in cases + reports['display']['checks']:
        check(row['status'], 'PASS', target+' '+str(row))
    return dict(status='PASS', gates=list(jobs), compatibility_id=identity,
                ansi_cases=22, dup_cases=17, installed_files=len(candidate['files']),
                refusal_checks=[row['case'] for row in refusals],
                com_bytes=57344, utility_queries=len(names),
                emulator={key:emulator[key] for key in ('jar_sha256','harness_sha256',
                          'wd1793_original_sha256','wd1793_source_sha256')},
                clone_sha256=clone['sha256'],
                installed_image_sha256=reports['admin']['installed_image_sha256'],
                receipts={name:sha(folder/name/'result.json') for name in jobs})


def trs_checks(folder, target, disk, desktop_folder=None):
    from platform_release import VERSION
    from run_model2_qualification import EMU_SHA
    desktop_folder = desktop_folder or folder
    result = read_pass(folder/'z80/result.json', disk)
    check(result['com_bytes'], 54272 if target=='trs80gp' else 57344, target+' COM')
    check(result['target'], target, 'Z80 target')
    check(result['checks'], ['SYSGEN', 'installed cold boot', 'VER', 'STAT MEM',
                             'CONFIG F', 'NDR/PATH', 'RSX unload', 'HELP VAR'], target+' checks')
    check(result['filesystem_unchanged'], True, target+' filesystem')
    for job in ('install','cold'):
        check(sha(folder/'z80'/(job+'.bin')),result[job]['transcript_sha256'],target+' '+job)
    desktop = {}
    for job in ('smoke','install'):
        path = desktop_folder/('desktop-'+job)/'result.json'
        if not path.exists():
            desktop[job] = 'NOT_RUN'
            continue
        record = read(path)
        check(record['system_sha256'], disk, str(path))
        check(record['target'], target, str(path))
        if 'BOOTSTRAP_NOT_PRIVILEGED' in record.get('error',''):
            desktop[job] = 'BLOCKED_LAUNCHSERVICES_1100'
            continue
        check(record['status'], 'PASS_FOCUSED_SYSTEM_SMOKE' if job=='smoke' else 'PASS_FOCUSED_INSTALL', str(path))
        check(record.get('emulator_sha256'), EMU_SHA, target+' '+job+' trs80gp')
        if job == 'install':
            check(record.get('cold_boot_identity_and_ordinary_com'), 'PASS', target+' native cold boot')
            check(record['filesystem_unchanged'], True, target+' native install')
            check(record['source_master_unchanged'], True, target+' native source')
            check(record['maximum_com'], result['com_bytes'], target+' native COM')
            check(record['installed_protected_sha256'], result['installed_protected_sha256'],
                  target+' installed system match')
        else:
            check(record['source_image_unchanged'], True, target+' native smoke')
            required = {VERSION, 'candidate', 'Active H/M/V bytes: 192 0 0', 'WORK',
                        'Enable variables', 'STAT 1.0', str(result['com_bytes'])+' bytes'}
            check(required.issubset(record['observed']), True, target+' full smoke')
        desktop[job] = 'PASS'
    return dict(status='PASS' if set(desktop.values())=={'PASS'} else 'DESKTOP_PENDING',
                z80=result, trs80gp=desktop,
                desktop_receipts={job:sha(desktop_folder/('desktop-'+job)/'result.json')
                                  for job in desktop if desktop[job]!='NOT_RUN'})


def verify(work, rebuild, source_root, desktop_work=None):
    if work.resolve() == rebuild.resolve():
        raise ValueError('provide a second build directory')
    platforms = {}
    source = None
    for target in PLATFORMS:
        folder = work/target
        original, image, companions = media(folder, target)
        second, other_image, other_companions = media(rebuild/target, target)
        if source is None:
            source = original['revision']
            inputs = original['inputs']
            assembler = original['assembler_sha256']
        for build in (original, second):
            check(build['revision'], source, target+' source revision')
            check(build['assembler_sha256'], assembler, target+' assembler')
            if build['inputs'] != inputs:
                raise ValueError(target+' build inputs differ from cpmsim')
        check(original.get('profile'), second.get('profile'), target+' profile')
        if image.samefile(other_image):
            raise ValueError(f'{target} requires distinct media')
        disk = sha(image)
        check(sha(other_image), disk, target+' second build')
        check(other_companions, companions, target+' companion rebuild')
        if target == 'cpmsim':
            summary, _ = production(image.parent, folder/'xsub', source_root)
            result = dict(status='PASS', acceptance=summary['validation']['acceptance'],
                          xsub=summary['xsub'], compatibility_id=summary['compatibility_id'])
        elif target in TRS:
            result = trs_checks(folder, target, disk, (desktop_work or work)/target)
        elif target in KAYPRO:
            result = kaypro_checks(folder, target, disk)
        else:
            result = platform_checks(folder, target, disk)
        platforms[target] = dict(system_sha256=disk, companions=companions, **result)
        print(target, result['status'], flush=True)
    pending = [k for k,r in platforms.items() if r['status']!='PASS']
    return dict(scope='Standard 1.4 Phase 6, emulator media only', source=source,
                suite=SUITE, assembler_sha256=assembler, source_files=len(inputs),
                inputs_sha256=sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest(),
                test_updates={p:sha(Path(__file__).with_name(p))
                              for p in ('test_kaypro_admin_refusals.py','test_kaypro_disks.py')},
                reproducible_systems=len(platforms), pending=pending, platforms=platforms)


def resume_desktop(work, evidence):
    """Retry only absent or host-blocked jobs on verified, unchanged media."""
    from trs80gp_launch import require_launch_services
    if not evidence['pending']:
        return
    if sys.platform != 'darwin':
        raise SystemExit('The pinned trs80gp tests need a macOS desktop.')
    require_launch_services()
    for target in evidence['pending']:
        folder = work/target
        for job, script in [('smoke','smoke_release_13.py'), ('install','test_release_13_install.py')]:
            state = evidence['platforms'][target]['trs80gp'][job]
            if state == 'PASS':
                continue
            output = folder/('desktop-'+job)
            if state == 'BLOCKED_LAUNCHSERVICES_1100':
                archive = Path(tempfile.mkdtemp(prefix='previous-', dir=folder))
                output.rename(archive/output.name)
            subprocess.run([sys.executable,'-B',str(Path(__file__).with_name(script)),
                            '--system',str(folder/'systems'/target),'--output',str(output)],check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('work','rebuild','output'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[1],
                        help='unmodified checkout used to build the media')
    desktop = parser.add_mutually_exclusive_group()
    desktop.add_argument('--desktop-work', type=Path,
                         help='read fresh desktop receipts from the standalone TRS-80 run')
    desktop.add_argument('--resume-desktop', action='store_true',
                        help='run missing or host-blocked trs80gp tests on the verified media')
    args = parser.parse_args()
    evidence = verify(args.work, args.rebuild, args.source_root, args.desktop_work)
    if args.resume_desktop and evidence['pending']:
        resume_desktop(args.work, evidence)
        evidence = verify(args.work, args.rebuild, args.source_root)
    args.output.write_text(json.dumps(evidence,indent=2)+'\n')
    if evidence['pending']:
        raise SystemExit('Phase 6 still requires desktop receipts for '+', '.join(evidence['pending']))
