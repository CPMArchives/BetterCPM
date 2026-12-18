"""Compare a fixed Standard image with the pinned Banked random I/O results."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

CHECKER = '6962320bc7f537cd079bb99cd2a403f94a41e664db7af399a03c0e4d46e45ada'
RESULTS = '059a30bd572d3a9219db0af5516b4af16b0c18688e4296fb4ccb452f0f1041fc'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ('banked', 'image', 'simulator', 'output'):
        ap.add_argument('--'+arg, type=Path, required=True)
    ap.add_argument('--assembler', type=Path, default=Path.home()/'bin/z80asm')
    args = ap.parse_args()
    banked = args.banked.resolve()
    results = banked/'docs/engineering/evidence/2.0-console-random/results.json'
    checker = banked/'tools/check_banked_console_random.py'
    for path, expected in ((checker, CHECKER), (results, RESULTS)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            ap.error('expected Banked 3b981afe comparison inputs at '+str(path))
    proof = json.loads(results.read_text())
    # Keep Banked imports separate from the Standard test process.
    sys.path.insert(0, str(banked/'tools'))
    import check_banked_console_random as random_io
    from build_z80pack_image import DEFAULT_FORMAT
    from fdf_format import select_fdf
    args.fmt = select_fdf(banked/'metadata/DISK.FDF', DEFAULT_FORMAT)
    out = args.output.resolve()
    for backward in (False, True):
        work = out/('seed'+str(int(backward)))
        (work/'disks').mkdir(parents=True)
        (work/'initial.dsk').write_bytes(random_io.comparison(work, args, backward))
    script = Path(__file__).with_name('test_grouped_close.py')
    subprocess.run([sys.executable, '-B', script, '--image', args.image,
                    '--simulator', args.simulator, '--seeds', out,
                    '--output', out/'standard'], check=True)
    observed = json.loads((out/'standard/result.json').read_text())
    for abi in ('abi1', 'abi2'):
        for split in ('8000', 'C000'):
            for case in ('normal', 'backward'):
                trial = observed[case]
                expected = proof[abi]['cases'][split][case]
                # Compare at RWRITE. Banked after_sha256 includes the later
                # RANDOM and RALIAS commands, beyond this fixture's scope.
                if (trial['verified_records'] != 257 or
                        trial['initial_sha256'] != expected['before_sha256'] or
                        trial['written_sha256'] != expected['written_sha256']):
                    raise AssertionError((abi, split, case))
                print('PASS', abi, split, case, trial['written_sha256'])


if __name__ == '__main__':
    main()
