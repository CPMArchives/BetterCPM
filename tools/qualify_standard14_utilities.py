#!/usr/bin/env python3
"""Check two builds of the six Standard Utilities disks and run each three-disk set."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from build_montezuma_extended_790k import LOGICAL_SECTOR_ORDER
from build_z80pack_image import DEFAULT_FORMAT, disk_definition
from convert_fdf_image import dmk_to_raw
from fdf_format import select_fdf
from qualify_trs80_z80 import Machine, add_file, decoded, extract_raw
from test_model2_release_media import DISKDEFS
from test_z80pack_submit_xsub import input_probe
from test_z80pack_sysgen_install import session
from verify_standard14 import check, read, sha
from verify_standard14_platforms import media

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT/'docs/releases/evidence/1.4-phase6/platforms.json'
TARGETS = {'z80pack': 'cpmsim', 'trs80gp': 'trs80gp', 'trs80m2': 'trs80m2'}
PUBLISHED = 'afdd289f677d04e5661e2b4ca944e653c8872b2a'
BATCH = b'B0:XSUB B0:\r\nINPUT\r\nBATCHFULL\r\nRSX UNLOAD BATCHIO\r\nRSX LIST\r\n\x1a'


def build_sets(root, phase, rebuild):
    """Use real checkouts so source companions use each frozen Git inventory."""
    root.mkdir(parents=True)
    for label, systems in (('one', phase), ('two', rebuild)):
        dest = root/label
        source = dest/'source'
        identity, _, _ = media(systems/'trs80m2', 'trs80m2')
        revision = identity['revision']
        if revision not in (PUBLISHED, read(BASE)['source']):
            raise ValueError('expected the frozen Standard 1.4 media revision')
        subprocess.run(['git', 'clone', '-q', '--shared', '--no-checkout', ROOT, source], check=True)
        subprocess.run(['git', 'checkout', '-q', '--detach', revision], cwd=source, check=True)
        for group, options in [('common', ['--build']),
                               ('model2', ['--model2-system', systems/'trs80m2/systems/trs80m2'])]:
            with (dest/(group+'.log')).open('wb') as log:
                subprocess.run([sys.executable, '-B', 'tools/build_utilities_disk.py', *options,
                                '--output', dest/group], cwd=source, stdout=log,
                               stderr=subprocess.STDOUT, check=True)


def commands(target, extended=False):
    capacity = 54272 if target == 'trs80gp' else 57344
    steps = [
        (b'B0:XSUB /VER\r', b'XSUB 1.0'),
        (b'SUBMIT PAIR\r', b'No RSXs loaded'),
        (b'STAT MEM\r', f'Maximum loadable COM: {capacity} bytes'.encode()),
        (b'C0:COMPARE /VER\r', b'COMPARE 1.0'),
        (b'C0:NOAH /ADD A:PAIR.ARK A:INPUT.COM\r', b'NOAH: ARC update verified and published.'),
        (b'C0:NOAH /TEST A:PAIR.ARK\r', b'INPUT.COM: CRC OK'),
    ]
    if extended:
        steps.extend([
            (b'B0:TED /VER\r', b'TED 1.0'),
            (b'B0:DASM /VER\r', b'DASM 1.0'),
            (b'B0:SEARCH "BATCHFULL" A0:PAIR.SUB /NOHEX\r', b'Total matches: 1'),
            (b'B0:MD5SUM A0:INPUT.COM /LOCAL=TEST.MD5\r', b'1 list written.'),
            (b'B0:MD5SUM /CHECK=TEST.MD5 A0:INPUT.COM\r', b'1 verified.'),
            (b'B0:CRCKSUM A0:INPUT.COM /LOCAL=TEST.CRC\r', b'1 list written.'),
            (b'B0:CRCKSUM /CHECK=TEST.CRC A0:INPUT.COM\r', b'MATCH (all 8 checksums)'),
            (b'C0:PATCH A0:FIX.PAT\r', b'full verification passed.'),
            (b'C:COMPARE A:INPUT.COM A:CHECK.DAT /SUMMARY\r', b'BYTE MISMATCHES: 1'),
        ])
    return steps


def probes(work, extended):
    program = input_probe(work)
    files = [('INPUT.COM', program), ('PAIR.SUB', BATCH)]
    if extended:
        patch = (f'INPUT A0:INPUT.COM\r\nOUTPUT A0:CHECK.DAT\r\n'
                 f'00: {program[0]:02X} -> {program[0]^255:02X}\r\n\x1a')
        files.append(('FIX.PAT', patch.encode()))
    return files


def insert_probes(work, raw, model2=False, extended=False):
    # The flat cpmtools view of BCM2SS needs the short FM track padded.
    (work/'diskdefs').write_text(DISKDEFS if model2 else
                                 disk_definition(select_fdf(ROOT/'metadata/DISK.FDF', DEFAULT_FORMAT)))
    disk = work/'a.raw'
    disk.write_bytes(raw[:3328]+bytes(4864)+raw[3328:] if model2 else raw)
    for name, data in probes(work, extended):
        (work/name).write_bytes(data)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'bcm2ss' if model2 else 'bettercpm-default',
                        disk, work/name, '0:'+name], cwd=work, check=True)
    result = disk.read_bytes()
    return result[:3328]+result[8192:] if model2 else result


def cpmsim(work, images, simulator, extended=False):
    disks = work/'disks'
    disks.mkdir()
    (disks/'drivea.dsk').write_bytes(insert_probes(work, images[0], extended=extended))
    for drive, data in zip('bc', images[1:]):
        (disks/f'drive{drive}.dsk').write_bytes(data)
    (disks/'drived.dsk').write_bytes(b'\xe5'*len(images[0]))
    steps = []
    for cmd, marker in commands('cpmsim', extended):
        steps.extend([(cmd, marker, 45), (b'', b'\rA0>  \rA0> ', 30)])
    steps += [(b'HELP VAR\r', b'Enable variables', 45), (b'Q', b'\rA0>  \rA0> ', 30)]
    log = session(simulator, disks, steps, work/'session.bin')
    for drive, data in zip('bc', images[1:]):
        check((disks/f'drive{drive}.dsk').read_bytes() == data, True, drive+' unchanged')
    return log


def model4_data(image):
    # The DATA DMK and SYSTEM DMK use different physical ID layouts.
    # The Z80 harness indexes each track in logical sector order.
    fmt = select_fdf(ROOT/'metadata/DISK.FDF', 'Montezuma Micro 80T DS DATA (80T, DS, DD, 800K)')
    raw = dmk_to_raw(image, fmt)
    size = fmt.sector_bytes
    check(tuple(fmt.sector_ids), tuple(i+1 for i in LOGICAL_SECTOR_ORDER), 'DATA sector order')
    return b''.join(raw[at+i*size:at+(i+1)*size] for at in range(0,len(raw),fmt.raw_track_bytes)
                    for i in LOGICAL_SECTOR_ORDER)


def trs80(work, images, target, system, z80pack, extended=False):
    model2 = target == 'trs80m2'
    if model2:
        raw = [decoded(blob)[2] for blob in images]
        raw[0] = insert_probes(work, raw[0], model2=True, extended=extended)
    else:
        raw = [extract_raw(images[0]), *map(model4_data, images[1:])]
        for name, data in probes(work, extended):
            add_file(raw[0], name, data)
    staged = system/'work'/('profiles/model2-fullram/trs80m2' if model2 else 'trs80gp')
    disks = [bytearray(d) for d in raw]
    with tempfile.TemporaryDirectory() as temp:
        guest = Machine(Path(temp), z80pack, staged, model2, disks, work/'session.bin')
        guest.command(b'', b'A0>')
        if not model2:
            guest.command(b'RSX UNLOAD ADM3A\r', b'A0>')
        for cmd, marker in commands(target, extended):
            guest.command(cmd, marker)
    check(disks[1:] == raw[1:], True, target+' Utilities unchanged')
    return bytes(guest.output)


def run_guest(work, target, images, system, simulator, z80pack, extended=False):
    work.mkdir()
    if target == 'cpmsim':
        log = cpmsim(work, images, simulator, extended)
    else:
        log = trs80(work, images, target, system, z80pack, extended)
    check(log.count(b'INPUT OK'), 1, target+' submitted line')
    for error in (b'INPUT FAILED', b'Xsub Load Error'):
        check(error in log, False, target+' '+error.decode())
    return dict(execution='cpmsim' if target=='cpmsim' else 'Z80 with simulated sector and console I/O',
                transcript_sha256=sha(work/'session.bin'), submitted_input='PASS',
                recovered_com_bytes=54272 if target=='trs80gp' else 57344,
                noah_create_and_crc='PASS', compare_version='PASS', utilities_unchanged=True,
                **({'help_var_from_companion':'PASS'} if target=='cpmsim' else {}))


def file_hash(stream):
    digest = sha256()
    for chunk in iter(lambda: stream.read(1024*1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


def archive_check(folder):
    """Read every archived member and its loose copy against the packaged ledger."""
    path = folder/'BetterCPM-Utilities-package.zip'
    manifest = 'Utilities-SHA256SUMS.txt'
    with ZipFile(path) as archive:
        ledger = archive.read(manifest)
        check(ledger == (folder/manifest).read_bytes(), True, 'external checksum list')
        expected = {}
        for line in ledger.decode().splitlines():
            digest, name = line.split('  ', 1)
            if not name or Path(name).name != name or name in expected or name == manifest:
                raise ValueError('invalid or duplicate archive entry '+name)
            expected[name] = digest
        check(sorted(archive.namelist()), sorted([*expected, manifest]), 'archive members')
        for name, digest in expected.items():
            with archive.open(name) as member, (folder/name).open('rb') as loose:
                check(file_hash(member), digest, name+' ZIP')
                check(file_hash(loose), digest, name+' loose')
    with path.open('rb') as stream:
        return file_hash(stream), expected


def check_build(folder, output, label):
    inventory = output/(label+'-inventory.json')
    subprocess.run([sys.executable, '-B', ROOT/'tools/test_utilities_inventory.py',
                    '--artifacts', folder/'source', '--images', folder/'common',
                    '--model2-artifacts', folder/'source', '--model2-images', folder/'model2',
                    '--output', inventory], check=True)
    inventories = read(inventory)['platforms']
    hashes, members = {}, {}
    for group in ('common', 'model2'):
        hashes[group], members[group] = archive_check(folder/group)
    shared = members['common'].keys() & members['model2'].keys()
    check(len(shared), 24, 'shared source and notice count')
    for name in shared:
        check(members['common'][name], members['model2'][name], name+' shared companion')
    for target, row in inventories.items():
        group = 'model2' if target == 'trs80m2' else 'common'
        for item in (row, row['noah_companion']):
            name = item['image']
            check(members[group][name], item['image_sha256'], name+' inventory')
            check(members[group][name+'.json'], sha(folder/group/(name+'.json')), name+' report')
    return dict(inventory_sha256=sha(inventory), archives=hashes,
                shared_companions=len(shared)), inventories


def verify_set(root, phase, output, simulator, z80pack):
    if not __debug__:
        raise ValueError('Python assertions must be enabled')
    baseline = read(BASE)
    system, second = root/'one', root/'two'
    for group in ('common', 'model2'):
        path = Path(group)/'BetterCPM-Utilities-package.zip'
        if (system/path).samefile(second/path):
            raise ValueError('supply independent builds')
    first, inventory = check_build(system, output, 'first')
    other, _ = check_build(second, output, 'second')
    check(other, first, 'repeated inventory and ZIP hashes')
    subprocess.run([sys.executable, '-B', ROOT/'tools/test_utilities_inventory_guards.py',
                    '--artifacts', system/'source', '--image',
                    system/'common'/inventory['z80pack']['image']], check=True)
    results = {}
    revision = None
    for name, target in TARGETS.items():
        folder = phase/target
        identity, disk, _ = media(folder, target)
        if revision is None:
            revision = identity['revision']
            if revision not in (PUBLISHED, baseline['source']):
                raise ValueError('expected the frozen Standard 1.4 media revision')
        check(identity['revision'], revision, target+' media revision')
        inputs = sha256(json.dumps(identity['inputs'], sort_keys=True).encode()).hexdigest()
        check(inputs, baseline['inputs_sha256'], target+' build inputs')
        reference = baseline['platforms'][target]
        check(sha(disk), reference['system_sha256'], target+' frozen System')
        if target == 'cpmsim':
            check(sha(simulator), read(disk.parent/'report.json')['simulator_sha256'], 'cpmsim')
        utilities = system/('model2' if name=='trs80m2' else 'common')
        images, summary = [disk.read_bytes()], {}
        primary = inventory[name]
        for key, row in [('primary', primary), ('companion', primary['noah_companion'])]:
            path = utilities/row['image']
            report = read(path.with_suffix(path.suffix+'.json'))
            check(report['target'], name, key+' platform')
            check(report['image'], path.name, key+' image name')
            check(len(report['included']), row['files'], key+' file count')
            check(report['source']['revision'], identity['revision'], key+' revision')
            check(report['sha256'], row['image_sha256'], key+' report')
            check({r['name']:r['sha256'] for r in report['included']},
                  row['files_sha256'], key+' member hashes')
            if name=='trs80m2' or (name=='z80pack' and key=='primary'):
                check(report['compatibility_id'], read(disk.parent/'report.json')['compatibility_id'],
                      key+' System binding')
                check(report['source']['inputs'] == identity['inputs'], True, key+' source inputs')
            if name=='trs80m2':
                check(report['paired_system_sha256'], reference['system_sha256'], key+' System')
            images.append(path.read_bytes())
            check(sha256(images[-1]).hexdigest(), row['image_sha256'], key+' guest input')
            summary[key] = {k:row[k] for k in ('image', 'image_sha256', 'files', 'free_blocks')}
        result = run_guest(output/target, target, images, folder, simulator, z80pack)
        results[target] = dict(system_sha256=reference['system_sha256'], **summary, **result)
        print(target, 'PASS', flush=True)
    return dict(scope='Standard 1.4 engineering Utilities archives and focused guest checks',
                source=revision, cpmsim_sha256=sha(simulator), **first, platforms=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('builds', 'phase6', 'simulator', 'output'):
        parser.add_argument('--'+key, required=True, type=Path)
    parser.add_argument('--z80pack', type=Path, default=Path.home()/'projects/git/z80pack')
    parser.add_argument('--build-from-second-phase6', type=Path, metavar='REBUILD',
                        help='first create two fresh Utilities builds using both Phase 6 directories')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Python assertions must be enabled')
    if args.build_from_second_phase6:
        rebuild = args.build_from_second_phase6.resolve()
        if rebuild == args.phase6.resolve():
            parser.error('expected a second Phase 6 directory')
        build_sets(args.builds.resolve(), args.phase6.resolve(), rebuild)
    out = args.output.resolve()
    out.mkdir(parents=True)
    result = verify_set(args.builds.resolve(), args.phase6.resolve(), out,
                        args.simulator.resolve(), args.z80pack.resolve())
    (out/'result.json').write_text(json.dumps(result, indent=2)+'\n')
