"""Rebuild and check just the two frozen Standard 1.4 TRS-80 disks on a Mac."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from verify_standard14_platforms import TRS, media, read, check, sha, trs_checks, resume_desktop
from trs80gp_launch import LaunchServicesUnavailable

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / 'docs/releases/evidence/1.4-phase6/platforms.json'
# PR 781 preserved the build inputs but GitHub assigned a different commit ID.
PUBLISHED = 'afdd289f677d04e5661e2b4ca944e653c8872b2a'


def export_source(destination, original):
    for revision in (PUBLISHED, original):
        if subprocess.run(['git', 'cat-file', '-e', revision+'^{commit}'],
                          cwd=ROOT, stderr=subprocess.DEVNULL).returncode == 0:
            break
    else:
        raise SystemExit('The frozen Phase 6 source is missing. Fetch the full 1.x history.')
    archive = destination.parent/'source.tar'
    subprocess.run(['git', 'archive', '--output', str(archive), revision], cwd=ROOT, check=True)
    destination.mkdir()
    subprocess.run(['tar', '-xf', str(archive), '-C', str(destination)], check=True)
    archive.unlink()
    (destination/'SOURCE-IDENTITY.json').write_text(json.dumps({'source_commit': revision}))
    return revision


def prepare(work, baseline):
    with tempfile.TemporaryDirectory(prefix='standard14-') as temp:
        source = Path(temp)/'source'
        revision = export_source(source, baseline['source'])
        print('Building from', revision, flush=True)
        # The shared build driver requires SIM only for cpmsim execution.
        env = dict(os.environ, OUT=str(work), SIM=os.devnull, PYTHONOPTIMIZE='')
        for target in TRS:
            for action in ('build', 'test'):
                subprocess.run(['sh', str(source/'tools/qualify_standard14_platforms.sh'),
                                action, target], cwd=source, env=env, check=True)


def inspect(work, baseline):
    platforms = {}
    for target in TRS:
        folder = work/target
        reference = baseline['platforms'][target]
        identity, image, packages = media(folder, target)
        if identity['revision'] not in (baseline['source'], PUBLISHED):
            raise ValueError(target+' is not a Phase 6 build')
        check(identity['assembler_sha256'], baseline['assembler_sha256'], target+' assembler')
        inputs = sha256(json.dumps(identity['inputs'], sort_keys=True).encode()).hexdigest()
        check(inputs, baseline['inputs_sha256'], target+' build inputs')
        disk = sha(image)
        check(disk, reference['system_sha256'], target+' System disk')
        check(packages, reference['companions'], target+' SYSTEM.SYS')
        result = trs_checks(folder, target, disk)
        check(result['z80'], reference['z80'], target+' Z80 installation and cold boot')
        platforms[target] = dict(source=identity['revision'], system_sha256=disk,
                                 companions=packages, **result)
        print(target, result['status'], result['trs80gp'], flush=True)
    pending = [name for name in TRS if platforms[name]['status'] != 'PASS']
    return dict(scope='Standard 1.4 TRS-80 only', platforms=platforms, pending=pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=ROOT/'build/standard14-trs80')
    parser.add_argument('--prepare-only', action='store_true', help='verify both disks without a GUI')
    args = parser.parse_args()
    if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        raise SystemExit('Run with Python assertions enabled.')
    baseline = read(RECORD)
    work = args.work.resolve()
    print('Qualification directory', work, flush=True)
    if not work.exists() or not any(work.iterdir()):
        work.mkdir(parents=True, exist_ok=True)
        prepare(work, baseline)
    summary = work/'trs80-results.json'
    evidence = inspect(work, baseline)
    summary.write_text(json.dumps(evidence, indent=2)+'\n')
    if args.prepare_only:
        return
    if evidence['pending']:
        from run_model2_qualification import EMU, EMU_SHA
        from run_trs80_command import DEFAULT_EMULATOR
        for emulator in (DEFAULT_EMULATOR, EMU):
            check(sha(emulator), EMU_SHA, str(emulator))
        try:
            resume_desktop(work, evidence)
        except LaunchServicesUnavailable as error:
            raise SystemExit(str(error)) from None
        evidence = inspect(work, baseline)
        summary.write_text(json.dumps(evidence, indent=2)+'\n')
    if evidence['pending']:
        raise SystemExit('Incomplete TRS-80 desktop checks')
    print('Both TRS-80 desktop smoke and install checks passed.', summary)


if __name__ == '__main__':
    main()
