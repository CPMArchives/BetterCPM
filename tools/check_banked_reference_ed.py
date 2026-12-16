#!/usr/bin/env python3
"""Inject ED faults on disposable copies and recover on unmodified Stage 5B boots."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile
from unittest.mock import patch

import check_banked_reference as reference
from check_banked_calls import assemble, check, digest
from check_banked_files import equates

console, recovery, retry = reference.console, reference.recovery, reference.retry
HOOK = 0x4e80  # above the console, below the line buffer at 4EFFh


def diagnostic(work, args, image, report, case, user):
    # The old 48A0h injection site now lies inside the file adapter.
    ub = report['symbols']['bdos']
    number, target, ext, failures = recovery.CASES[case]
    params = equates(FCB=ub['FCB'], UB_USERNO=ub['UB_USERNO'], AREA=user, FAILURES=failures,
                     UB_BAD=ub['UB_BAD'], REALCALL=ub[target])
    source = reference.named.change((recovery.DATA / 'fault.mac').read_text(), '@EXT@', ext)
    source = reference.named.change(source, 'ORG 048A0H', f'ORG {HOOK}')
    hook, labels = assemble(work, args.assembler, 'edfault', params+source, HOOK)
    part = report['components']['console']
    check(part['address']+part['size'] <= HOOK and HOOK+len(hook) <= 0x4eff, 'ED hook overlap')
    disk = bytearray(image)
    offset = ub['UB_TABLE']+2*number-128
    check(struct.unpack_from('<H', disk, offset)[0] == ub[target], 'BDOS vector drift')
    struct.pack_into('<H', disk, offset, labels['HOOK'])
    console.commands.put(disk, HOOK, hook, 0x4eff)
    core = disk[128:128+console.commands.CORELEN]
    first, _ = console.fs.boot.build(work, args, 'first.mac', 0, CORELEN=len(core),
                                     CORECRC=reference.build.crc(core))
    check(len(first) == report['components']['boot']['size'], 'boot sector drift')
    disk[:len(first)] = first
    return bytes(disk)


def qualify(work, args, watched, abi):
    key = f'abi{abi}'
    baseline = reference.receipt('random-recovery')[key]
    results = {}
    for split in console.mem.SPLITS:
        label = f'{split:04X}'
        print('ED', key, label, file=sys.stderr, flush=True)
        path = args.images / key / label
        image = (path / 'drivea.dsk').read_bytes()
        report = json.loads((path / 'map.json').read_text())
        demo = (args.demo / key / label / 'driveb.dsk').read_bytes()
        pins = baseline['boots'][label]
        check(digest(image) == pins['boot_sha256'] and
              digest(demo) == pins['regressions']['demo_disk_sha256'], 'ED input drift')
        profile, layout, linked, sizes = reference.layout_from_map(report, image, abi)
        limits, _ = reference.named.stacks.placement(layout, linked, sizes,
                                                    names=profile.floor-layout.sym['BOUND'])
        before = recovery.media(work, args, demo)
        for area in (31, 2):
            for case in recovery.CASES:
                name = f'B{area}-{case}'
                diag = diagnostic(work, args, image, report, case, 31 if case == 'backup' else area)
                proof = recovery.verify(work, args, watched, split, case, area, image, diag,
                                        before, limits, layout.sym['GATE'])
                check(results.setdefault(name, proof) == proof, 'ED split drift ' + name)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    for name in ('images', 'demo', 'simulator', 'source'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    args.workspace = args.workspace.resolve()
    args.fmt = console.fs.fdf_format.select_fdf(console.fs.CATALOG, console.fs.boot.CCS)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / 'disks').mkdir()
        (work / 'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
        console.apps.standard(work, args)
        observer, provenance = reference.named.stacks.instrument(work, args.source.resolve())
        check(provenance == reference.receipt('random-recovery')['observer'], 'observer drift')
        watched = argparse.Namespace(**vars(args))
        watched.simulator = observer
        # The ED session expects the earlier XSUB banner. Only the two greeting lines changed.
        with patch.multiple(recovery.xsub, TITLE=retry.random_io.TITLE, HINT=retry.random_io.HINT):
            results = {f'abi{abi}': qualify(work, args, watched, abi) for abi in (1, 2)}
    for name, stages in results['abi1'].items():
        for stage, proof in stages.items():
            other = results['abi2'][name][stage]
            check(all(proof[k] == other[k] for k in proof if k not in ('trace_sha256', 'after_sha256',
                                                                      'candidate_sha256')),
                  'ED ABI drift ' + name)
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
