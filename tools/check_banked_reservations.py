#!/usr/bin/env python3
"""Run the cooperative reservation trial only on disposable cpmsim media."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_rsx_time as bench
from check_banked_calls import assemble, check, digest

guest, test = bench.guest, bench.test
fixture = test.FIXTURES/'banked-reservation.mac'


class Session:
    def __init__(self, ansi):
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        for cmd, expected in [(b'RSX WAIT.RSX', b'RSX updated'),
                              (b'PROBE', b'Reservation passed'),
                              (b'RSX /U WAIT', b'RSX updated'),
                              (b'BIG', test.commands.BIG), (b'XL', b'FILE WILL NOT FIT'),
                              (b'BIG', test.commands.BIG)]:
            answer = x(cmd+b'\r', prompt)
            check(row(expected) in answer, (cmd, answer[-260:]))
        x(b'exit\r', b'System halted', b'System halted')


def run(work, image, count, args):
    info = json.loads((image/'map.json').read_text())
    check(digest((image/'drivea.dsk').read_bytes()) == info['boot_sha256'], 'boot identity')
    memory = info['memory']
    check(memory['spare_banks'] == list(range(3, count)) and
          memory['ram_bytes'] == 65536+(count-1)*info['split'] and
          memory['tpa_private']+memory['tpa_shared'] == 63488, 'inventory')
    base = info['entry_guard']+32
    window = info['symbols']['gates']['WINDOW']
    state = info['rsx']['kind']-8
    params = dict(COUNT=count, BASE=base, WINDOW=window, STATE=state, EDGE=info['split']-128)
    prefix = ''.join(f'{k} EQU {v}\n' for k, v in params.items())
    code, labels = assemble(work, args.assembler, 'probe', prefix+fixture.read_text(), 256)
    used = labels['LAST']-labels['COMMON']
    check(base+used <= 65536 and len(code)+256 < 0x3f00, 'layout')
    # No public callback API. A test provider posts a request and calls
    # the shared eligibility check while the Bank 2 leaf is still active.
    provider = f"""        ASEG
        ORG 0
        LD HL,52
        LD A,1
        LD ({labels['REQUEST']}),A
        LD A,({state})
        CP 4
        RET NZ
        CALL {labels['POLL']}
        RET Z
        LD A,2
        LD ({labels['REQUEST']}),A
        RET
        END
"""
    assemble(work, args.assembler, 'post', provider, 0)
    subprocess.run([sys.executable, '-B', guest.SDK/'leaf.py', 'pack', 'WAIT', 'WAIT',
                    'post.bin', 'WAIT.RSX', '--fixup', '1'], cwd=work, check=True,
                   stdout=subprocess.DEVNULL)
    shutil.copytree(image, work/'disks')
    guest.add(work, args, info, {'PROBE.COM': code, 'WAIT.RSX': (work/'WAIT.RSX').read_bytes()})
    _, trace, _, _ = test.console.run_console(work, args, info['split'], 'two',
                                              scenario=Session(info['recovery']['variant']=='ansi'))
    events = [tuple(int(t, 16) for t in row.split()) for row in (work/'banks.log').read_text().splitlines()]
    visits = []
    for i, (old, bank, pc, sp, allocated) in enumerate(events):
        if bank < 3:
            continue
        check(old == 1 and bank < allocated == count and pc == base+2, 'foreign entry')
        check(events[i+1] == (bank, 1, base+8, sp, count), 'mapping or SP not restored')
        visits.append(bank)
    check(events[-1][-1] == count, 'physical count')
    expected = {3: [], 4: [3]*6, 5: [3, 3, 4, 4, 4, 3, 3, 3, 3, 4]}
    check(visits == expected[count], ('unexpected copies', visits))
    return dict(common_bytes=used, remaining=65536-base-used, transient_bytes=len(code),
                visits=visits, transcript_sha256=trace, boot_sha256=info['boot_sha256'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('images', 'profile', 'source'):
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = p.parse_args()
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        args.simulator = bench.instrument(Path(tmp), args.source, fixture.with_suffix('.h'))
        for count in (3, 4, 5):
            for key in sorted(guest.expected_profiles()):
                name = f'{count}/{key}'
                print(name, file=sys.stderr, flush=True)
                with tempfile.TemporaryDirectory() as run_dir:
                    results[name] = run(Path(run_dir), args.images/name, count, args)
    print(json.dumps(results, indent=2, sort_keys=True))
