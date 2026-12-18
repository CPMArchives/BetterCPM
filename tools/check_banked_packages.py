#!/usr/bin/env python3
"""Qualify multi-record and all-or-nothing RSX requests inside cpmsim."""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_modules as guest
from check_banked_calls import assemble, check, digest

test = guest.test


def fixtures(work, args):
    sdk = work/'sdk'
    shutil.copytree(guest.SDK, sdk)

    def run(*cmd, reject=False):
        result = subprocess.run(cmd, cwd=sdk, capture_output=True)
        check(bool(result.returncode) == reject, f'{cmd}: {result.stderr[-240:]}')

    def pack(name, service, src, *options, fix=1, reject=False):
        run(sys.executable, '-B', 'leaf.py', 'pack', name, service, src+'.bin', name+'.RSX',
            '--fixup', str(fix), *options, reject=reject)

    def group(name, *members, reject=False):
        run(sys.executable, '-B', 'leaf.py', 'group', name+'.RSG',
            *(key+'.RSX' for key in members), reject=reject)

    for src, out in [('counter', 'tick.bin'), ('crc', 'crc.bin'), ('client', 'COUNT.COM'),
                     ('crc-client', 'CRC.COM')]:
        run(args.assembler, '-fb', '-o'+out, src+'.mac')
    pack('COUNTER', 'TICK', 'tick')
    pack('CHECK', 'HASH', 'crc', '--large')
    pack('LINKED', 'HASH', 'crc', '--large', '--require', 'TICK=1.0')
    pack('COLD', 'COLD', 'crc', '--large', '--cold', reject=True)
    pack('SMALL', 'SMAL', 'crc', reject=True)
    pack('SECOND', 'STEP', 'tick')
    group('BOTH', 'COUNTER', 'SECOND')
    group('PAIR', 'COUNTER', 'LINKED')
    group('BACK', 'LINKED', 'COUNTER')
    group('DUP', 'CHECK', 'LINKED', reject=True)
    # A fixup in the last record points to the last legal byte of state.
    # Execute all the way through the padding, including the record boundaries.
    (sdk/'edge.mac').write_text((sdk/'counter.mac').read_text().replace(
        'LD HL,52', 'DS 426,0\n        LD HL,563'))
    run(args.assembler, '-fb', '-oedge.bin', 'edge.mac')
    pack('EDGE', 'TICK', 'edge', '--large', fix=427)
    others = ('AA', 'AB', 'AC', 'AD', 'AE', 'AF')
    for key in others:
        pack(key, key, 'crc', '--large')
    group('FULL', *others, 'EDGE')
    group('OVER', *others, 'EDGE', 'CHECK', reject=True)
    files = {p.name: p.read_bytes() for p in sdk.iterdir() if p.suffix in ('.RSX', '.COM', '.RSG')}
    edge, pair = files['EDGE.RSX'], files['PAIR.RSG']
    check(len(edge) == 512 and len(files['FULL.RSG']) == 29*128, 'fixture length')
    files['SHORT.RSX'] = edge[:-128]
    files['LONG.RSX'] = edge+bytes(128)
    files['RANGE.RSX'] = guest.reseal(edge, 503, 52)
    files['BADFIX.RSX'] = guest.reseal(edge, 64, 179)
    files['BADCRC.RSX'] = edge[:-1]+bytes([edge[-1]^1])
    files['TRUNC.RSG'] = pair[:-128]
    files['EXTRA.RSG'] = files['FULL.RSG']+bytes(128)
    files['HEADER.RSG'] = pair[:9]+b'!'+pair[10:]
    files['CRC.RSG'] = pair[:6]+bytes([pair[6]^1])+pair[7:]

    def wrapped(data):
        return pair[:6]+crc_hqx(data, 65535).to_bytes(2, 'little')+pair[8:128]+data

    files['FAIL.RSG'] = wrapped(pair[128:-1]+b'!')
    # Alter the tail but keep even the original CRC word. This makes the
    # first three records identical and tests the actual byte comparison.
    member = bytearray(pair[256:])
    saved = int.from_bytes(member[62:64], 'little')
    member[62:64] = bytes(2)
    member[509] ^= 1
    seed = crc_hqx(member[:-2], 65535)
    member[-2:] = next(i.to_bytes(2, 'little') for i in range(65536)
                       if crc_hqx(i.to_bytes(2, 'little'), seed) == saved)
    member[62:64] = saved.to_bytes(2, 'little')
    changed = wrapped(pair[128:256]+member)
    check(changed[:-3] == pair[:-3] and changed != pair, 'weak identity fixture')
    files['CHANGE.RSG'] = changed
    code = (test.FIXTURES/'banked-rollback.mac').read_text().replace('LD B,2', 'LD B,10')
    binary, _ = assemble(work, args.assembler, 'retry', code, 256)
    files['RETRY.COM'] = binary+bytes([len(changed)//128])+changed
    source = (test.FIXTURES/'banked-overlap.mac').read_text()
    binary, labels = assemble(work, args.assembler, 'overlap', source, 256)
    both = files['BOTH.RSG']
    check(labels['IMAGE'] == len(binary)+256 and len(both) == 3*128, 'overlap group placement')
    files['OVERLAP.COM'] = binary + bytes([len(both)//128]) + both
    return files


class Session:
    def __init__(self, mode, ansi):
        self.mode, self.ansi = mode, ansi
        self.history = []

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()

        def line(cmd, *messages):
            result = x(cmd.encode()+b'\r', prompt)
            for msg in messages:
                check(row(msg.encode()) in result, f'{cmd} missing {msg}: {result[-350:]!r}')
            self.history.append([cmd, *messages])

        ok, no = 'RSX updated', 'RSX rejected'
        absent = 'Service unavailable'
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        if self.mode == 'large':
            for key in ('SHORT', 'LONG', 'RANGE', 'BADFIX', 'BADCRC', 'LINKED'):
                line('RSX '+key+'.RSX', no)
            line('RSX CHECK.RSX', ok)
            line('CRC 123456789', 'F4 CRC-8')
            line('RSX EDGE.RSX', ok)
            line('COUNT', '01 counter')
            line('RSX EDGE.RSX R', ok)
            line('COUNT', '02 counter')
            line('RSX /U HASH', ok)
            line('CRC 123', absent)
            line('RSX /U', ok)
        elif self.mode == 'group':
            for key in ('TRUNC', 'HEADER', 'CRC', 'BACK', 'FAIL'):
                line('RSX '+key+'.RSG', no)
            line('COUNT', absent)
            line('CRC 123', absent)
            line('RSX PAIR.RSG', ok)
            line('RSX /L', 'TICK 1.0', 'HASH 1.0')
            line('RETRY', 'Old grant and state intact')
            line('RSX CHANGE.RSG R', no)
            line('RSX PAIR.RSG R', ok)
            line('COUNT', '03 counter')
            line('CRC 123456789', 'F4 CRC-8')
            line('RSX /U TICK', no)
            line('RSX /U HASH', ok)
            line('RSX /U TICK', ok)
        elif self.mode == 'overlap':
            line('RSX BOTH.RSG', ok)
            line('OVERLAP', 'Held STEP retained both grants')
            line('BIG', '62 KiB COM passed')
            line('RSX BOTH.RSG R', no)
            line('OVERLAP FINISH', 'Resumed STEP and replaced both')
            line('COUNT', '04 counter')
            line('RSX /U STEP', ok)
            line('RSX /U TICK', ok)
        else:
            line('RSX EXTRA.RSG', no)
            line('RSX FAIL.RSG', no)
            line('RSX FULL.RSG', ok)
            line('RSX /L', 'AA  ', 'AF  ', 'TICK 1.0')
            line('COUNT', '01 counter')
            line('RSX CHECK.RSX', no)
            line('RSX /U TICK', ok)
            line('COUNT', absent)
        line('DIR C0:')
        line('BIG', '62 KiB COM passed')
        x(b'exit\r', b'System halted', b'System halted')


def trial(work, image, files, mode, args):
    report = json.loads((image/'map.json').read_text())
    shutil.copytree(image, work/'disks')
    boot = work/'disks/drivea.dsk'
    before = digest(boot.read_bytes())
    check(before == report['boot_sha256'], 'input changed')
    guest.add(work, args, report, files)
    session = Session(mode, report['recovery']['variant'] == 'ansi')
    steps, trace, _, _ = test.console.run_console(work, args, report['split'], mode, scenario=session)
    check(digest(boot.read_bytes()) == before, 'boot disk changed')
    return dict(boot=before, trace=trace, steps=len(steps), checks=session.history)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'simulator', 'images'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for name, value in vars(args).items():
        setattr(args, name, value.resolve())
    with tempfile.TemporaryDirectory() as tmp:
        files = fixtures(Path(tmp), args)
    results = {}
    for key in sorted(guest.expected_profiles(), reverse=True):
        print('Testing '+key, file=sys.stderr)
        results[key] = {}
        for case in ('large', 'group', 'capacity', 'overlap'):
            with tempfile.TemporaryDirectory() as tmp:
                results[key][case] = trial(Path(tmp), args.images/key, files, case, args)
    print(json.dumps(dict(profiles=results, files={k: digest(v) for k, v in files.items()}),
                     indent=2, sort_keys=True))
