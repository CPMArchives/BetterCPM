#!/usr/bin/env python3
"""Run Standard PATCH.COM across grouped extents and a full CCS output disk."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from build_distribution import stage_sources
import check_banked_reference as reference
from check_banked_calls import check, digest

console, recovery, ed = reference.console, reference.recovery, reference.retry.ed
SOURCE = bytes(range(256)) * 160
PATCH = ed.records(b'INPUT IN.DAT\r\nOUTPUT OUT.DAT\r\n'
                   b'3FFF: FF 00 -> AA BB\r\n7FFF: FF 00 -> CC DD\r\n')


class Session:
    def __init__(self, case):
        self.case = case

    def exercise(self, exchange):
        exchange(b'', console.prompt())
        exchange(b'B0:\r', b' \r\n' + console.prompt(0))
        reply = exchange(b'patch fix.pat\r', console.prompt(0))
        message = (b'PATCH: Output create/write/close failure' if self.case == 'full' else
                   b'40960 output bytes; full verification passed.')
        check(message in reply, f'{self.case}: {reply[-160:]!r}')
        exchange(b'exit\r', b'exit \r\n\r\nSystem halted', b'System halted')


def qualify(work, args, watched, split, boot, data, code, limits, gate):
    disk = work / 'disks/driveb.dsk'
    disk.write_bytes(data)

    def put(name, raw):
        (work / 'seed').write_bytes(raw)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'seed', '0:'+name],
                       cwd=work, check=True, timeout=15)

    put('PATCH.COM', code)
    put('IN.DAT', SOURCE)
    put('FIX.PAT', PATCH)
    expected = bytearray(SOURCE)
    expected[0x3fff:0x4001] = b'\xaa\xbb'
    expected[0x7fff:0x8001] = b'\xcc\xdd'
    seed = disk.read_bytes()
    files, free = ed.inventory(seed, args.fmt)
    check(files['0:IN.DAT'] == (SOURCE, 0) and files['0:FIX.PAT'] == (PATCH, 0), 'seed drift')
    check(files['0:PATCH.COM'][0][:len(code)] == code, 'PATCH binary changed')
    output = ({**files, '0:OUT.DAT': (bytes(expected), 0)}, free-40)
    proofs = {}
    for case in ('normal', 'full', 'retry'):
        if case == 'full':
            disk.write_bytes(seed)
            put('PAD.BIN', b'P' * ((free-34)*1024))
            full = ed.inventory(disk.read_bytes(), args.fmt)
            check(full[1] == 34, 'wrong output budget')
        if case == 'retry':
            # Reuse the failed disk. Release the pad only, then boot a fresh simulator.
            subprocess.run(['cpmrm', '-f', 'banked', 'disks/driveb.dsk', '0:PAD.BIN'],
                           cwd=work, check=True, timeout=15)
            check(ed.inventory(disk.read_bytes(), args.fmt) == (files, free), 'source drift after release')
        after, proof = recovery.boot_once(work, args, watched, split, Session(case),
                                          boot, disk.read_bytes(), limits, gate)
        recovery.filesystem(work, 'disks/driveb.dsk')
        check(ed.inventory(after, args.fmt) == (full if case == 'full' else output),
              'PATCH contents, cleanup or free space changed: ' + case)
        proofs[case] = proof
    return proofs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    for name in ('images', 'simulator', 'source'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    args.simulator = args.simulator.resolve()
    args.fmt = console.fs.fdf_format.select_fdf(console.fs.CATALOG, console.fs.boot.CCS)
    baseline = reference.receipt('random-recovery')
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work / 'disks').mkdir()
        (work / 'diskdefs').write_text(console.fs.diskdefs(args.fmt).replace('os 2.2', 'os p2dos'))
        tree = work / 'standard'
        stage_sources(tree)
        subprocess.run([sys.executable, '-B', 'tools/build_patch.py', '--assembler', args.assembler.resolve()],
                       cwd=tree, check=True, stdout=subprocess.DEVNULL)
        code = (tree / 'build/utilities/PATCH.COM').read_bytes()
        observer, provenance = reference.named.stacks.instrument(work, args.source.resolve())
        check(provenance == baseline['observer'], 'observer drift')
        watched = argparse.Namespace(**vars(args))
        watched.simulator = observer
        results = {}
        for abi in (1, 2):
            key = f'abi{abi}'
            results[key] = {}
            for split in console.mem.SPLITS:
                label = f'{split:04X}'
                path = args.images / key / label
                print('PATCH', key, label, file=sys.stderr, flush=True)
                raw = (path / 'drivea.dsk').read_bytes()
                data = (path / 'driveb.dsk').read_bytes()
                report = json.loads((path / 'map.json').read_text())
                pins = baseline[key]['boots'][label]
                boot = ed.cold.variant(raw, 'disabled')
                check(digest(raw) == pins['boot_sha256'] and digest(boot) == pins['comparison_sha256']
                      and digest(data) == report['data_sha256'], 'boot or data drift')
                profile, layout, linked, sizes = reference.layout_from_map(report, raw, abi)
                limits, _ = reference.named.stacks.placement(layout, linked, sizes,
                                                            names=profile.floor-layout.sym['BOUND'])
                trials = qualify(work, args, watched, split, boot, data, code, limits, layout.sym['GATE'])
                check(results[key].setdefault('trials', trials) == trials, 'PATCH split drift')
    print(json.dumps(dict(patch_sha256=digest(code), input_sha256=digest(SOURCE), **results), indent=2))


if __name__ == '__main__':
    main()
