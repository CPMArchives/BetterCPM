#!/usr/bin/env python3
"""Qualify BRSX imports with separately packaged services and disposable media."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_modules as guest
from check_banked_calls import check, digest

test = guest.test


def fixtures(work, args):
    sdk = work/'sdk'
    shutil.copytree(guest.SDK, sdk)

    def run(*cmd, reject=False):
        result = subprocess.run(cmd, cwd=sdk, capture_output=True)
        check(bool(result.returncode) == reject, f'{cmd}: {result.stderr[-180:]}')

    def pack(name, service, needs=(), options=(), reject=False):
        size = 52 - 8*len(needs)
        if service == 'STEP' and len(needs) == 1:
            source = (sdk/'dependent.mac').read_text()
        else:
            source = (sdk/'counter.mac').read_text().replace('LD HL,52', f'LD HL,{size}')
        (sdk/'leaf.mac').write_text(source)
        run(args.assembler, '-fb', '-oleaf.bin', 'leaf.mac')
        required = [item for spec in needs for item in ('--require', spec)]
        run(sys.executable, '-B', 'leaf.py', 'pack', name, service, 'leaf.bin', name+'.RSX',
            '--fixup', '1', *required, *options, reject=reject)

    client = (sdk/'client.mac').read_text()
    for name, key in [('COUNT', 'TICK'), ('DOUBLE', 'STEP'), ('TOP', 'LAST'), ('BOOT', 'BOOT')]:
        code = client.replace('TICK', key)
        if name == 'COUNT':
            code = code.replace("'TICK',1,0", "'TICK',1,2,1,128").replace('DS 10,0', 'DS 8,0')
        (sdk/'use.mac').write_text(code)
        run(args.assembler, '-fb', '-o'+name+'.COM', 'use.mac')
    pack('COUNTER', 'TICK', options=('--minor', '3', '--caps', '0x8003'))
    pack('DOUBLE', 'STEP', ['TICK=1.2/0x8001'])
    for key in ('AA', 'BB', 'CC'):
        pack(key, key)
    pack('TOP', 'LAST', ['TICK=1.3/3', 'AA=1.0', 'STEP=1.0', 'CC=1.0', 'BB=1.0'])
    for abi in (1, 2):
        pack('BOOT'+('A' if abi == 1 else 'B'), 'BOOT', [f'NDR={abi}.0'], ['--cold'])
    pack('DUP', 'DUP', ['TICK=1.2', 'TICK=1.3'], reject=True)
    pack('LOOP', 'SELF', ['SELF=1.0'], reject=True)
    pack('EARLY', 'EARL', ['TICK=1.0'], ['--cold'], reject=True)
    pack('TOOMANY', 'MANY', [key+'=1.0' for key in 'ABCDEF'], reject=True)
    files = {p.name: p.read_bytes() for p in sdk.iterdir() if p.suffix in ('.RSX', '.COM')}
    # Re-seal malformed guest inputs independently of SDK admission checks.
    for name, offset, value in [('MAJOR', 80, 2), ('MINOR', 81, 4), ('HIGH', 83, 64),
                                ('LOW', 82, 4), ('SIZE', 32, 52), ('NUM', 50, 6),
                                ('FIX', 64, 43), ('SPAN', 85, 172)]:
        files[name+'.RSX'] = guest.reseal(files['DOUBLE.RSX'], offset, value)
    for name, offset, value in [('DUP', 108, b'AA  '), ('MISS', 108, b'NOPE')]:
        data = bytearray(files['TOP.RSX'])
        data[offset:offset+4] = value
        files[name+'.RSX'] = guest.reseal(data, 50, 5)
    return files


class Session:
    def __init__(self, mode, ansi):
        self.mode, self.ansi = mode, ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()

        def line(cmd, message):
            reply = x(cmd.encode()+b'\r', prompt)
            check(row(message.encode()) in reply, f'{cmd} expected {message}: {reply[-260:]!r}')

        ok, no, absent = 'RSX updated', 'RSX rejected', 'Service unavailable'
        x(b'', test.recovery.HINT)
        start = x(b'\r', prompt)
        if self.mode == 'chain':
            line('RSX DOUBLE.RSX', no)
            line('RSX COUNTER.RSX', ok)
            line('COUNT', '01 counter')
            for name in ('MAJOR', 'MINOR', 'HIGH', 'LOW', 'SIZE', 'NUM', 'FIX', 'SPAN'):
                line('RSX '+name+'.RSX', no)
            line('DOUBLE', absent)
            line('RSX DOUBLE.RSX', ok)
            line('DOUBLE', '02 counter')
            line('RSX /U TICK', no)
            for key in ('AA', 'BB', 'CC'):
                line('RSX '+key+'.RSX', ok)
            line('RSX DUP.RSX', no)
            line('RSX MISS.RSX', no)
            line('RSX TOP.RSX', ok)
            line('TOP', '01 counter')
            for key in ('TICK', 'AA', 'STEP', 'CC', 'BB'):
                line('RSX /U '+key, no)
            line('RSX COUNTER.RSX R', ok)
            line('COUNT', '02 counter')
            line('DOUBLE', '04 counter')
            line('TOP', '02 counter')
            line('RSX /U TICK', no)
            line('RSX /U LAST', ok)
            line('RSX /U TICK', no)
            line('RSX /U STEP', ok)
            line('RSX /U TICK', ok)
            line('COUNT', absent)
        else:
            valid = self.mode == 'cold'
            check((no.encode() in start) == (not valid), 'cold import admission')
            line('BOOT', '01 counter' if valid else absent)
            line('RSX /L', 'NDR ')
        line('BIG', '62 KiB COM passed')
        x(b'exit\r', b'System halted', b'System halted')


def trial(work, image, files, mode, args):
    report = json.loads((image/'map.json').read_text())
    shutil.copytree(image, work/'disks')
    boot = work/'disks/drivea.dsk'
    check(digest(boot.read_bytes()) == report['boot_sha256'], 'input changed')
    if mode != 'chain':
        use_first = (report['abi'] == 1) == (mode == 'cold')
        module = 'BOOTA.RSX' if use_first else 'BOOTB.RSX'
        (work/module).write_bytes(files[module])
        new = work/'new.dsk'
        result = subprocess.run([sys.executable, '-B', guest.SDK/'leaf.py', 'install', boot,
                                 image/'map.json', work/module, new], capture_output=True)
        if mode == 'cold':
            check(result.returncode == 0, result.stderr)
            shutil.copyfile(new, boot)
        else:
            check(result.returncode != 0 and not new.exists(), 'SDK accepted wrong NDR ABI')
            with boot.open('r+b') as stream:
                stream.seek(report['rsx']['cold_record']*128)
                stream.write(files[module])
    before = digest(boot.read_bytes())
    guest.add(work, args, report, files)
    session = Session(mode, report['recovery']['variant'] == 'ansi')
    steps, trace, _, _ = test.console.run_console(work, args, report['split'], mode, scenario=session)
    check(digest(boot.read_bytes()) == before, 'boot disk changed')
    return dict(boot=before, trace=trace, steps=len(steps))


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
        for case in ('chain', 'cold', 'mismatch'):
            with tempfile.TemporaryDirectory() as tmp:
                results[key][case] = trial(Path(tmp), args.images/key, files, case, args)
    print(json.dumps(dict(profiles=results, files={k: digest(v) for k, v in files.items()}),
                     indent=2, sort_keys=True))
