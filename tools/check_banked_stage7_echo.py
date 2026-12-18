#!/usr/bin/env python3
"""Compare burst and echo-paced BASCOM input under stock and Banked CP/M."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_banked_stage7_compiler as compiler
from check_banked_calls import digest
from test_z80pack_sysgen_install import session


def compare(args, root):
    key = 'basic/abi2/8000'
    inputs = {name: args.compiler/name for name in ('BASCOM.COM', 'L80.COM', 'OBSLIB.REL')}
    build = compiler.run(root, args, key, inputs)
    control = root/'stock'
    control.mkdir()
    shutil.copyfile(args.stock, control/'drivea.dsk')
    disk = control/'driveb.dsk'
    subprocess.run(['mkfs.cpm', '-f', 'ibm-3740', disk], cwd=control, check=True)
    subprocess.run(['cpmcp', '-T', 'raw', '-f', 'ibm-3740', disk, root/'BOOK.COM', '0:BOOK.COM'],
                   cwd=control, check=True)
    observations = {}
    for name, disks in [('stock', control), (key, root/'disks')]:
        stock = name == 'stock'
        output = observations[name] = {}
        saved = (disks/'driveb.dsk').read_bytes()
        for burst in (True, False):
            (disks/'driveb.dsk').write_bytes(saved)
            steps = [(b'B:\r', b'B>', 5)] if stock else [(b'\r', compiler.test.commands.prompt(), 5)]
            steps.append((b'BOOK\r', b'MODE? ', 5))
            steps.append((b'W\r' if burst else b'W', b'W', 3))
            if burst:
                # Verify a quiet interval after echo before retrying Return.
                steps.append((b'', None, 0.25))
            steps.append((b'\r', b'LEDGER OK', 5))
            trace = session(args.simulator, disks, steps,
                            initial_prompt=b'A>' if stock else compiler.test.recovery.HINT)
            output['burst_then_retry' if burst else 'paced'] = trace.split(b'MODE? ')[-1].split(
                b'LEDGER OK')[0].decode('ascii')+'LEDGER OK'
    return dict(stock=digest(args.stock.read_bytes()), banked=build['boot'],
                simulator=digest(args.simulator.read_bytes()), book=build['outputs']['BOOK.COM'],
                burst_quiet_ms=250, observations=observations)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('images', 'stock', 'simulator', 'compiler'):
        parser.add_argument('--'+option, type=Path, required=True)
    args = parser.parse_args()
    for k, v in vars(args).items():
        setattr(args, k, v.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(compare(args, Path(tmp)), indent=2, sort_keys=True))
