#!/usr/bin/env python3
"""Exercise separately built providers against already-built Stage 6 disks."""
import argparse
from binascii import crc_hqx
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import build_banked as base
import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest

SDK = ROOT/'sdk/banked'


def independent(work, image, assembler):
    # Seal the input first. Choose an ID derived from the completed OS,
    # then invoke only the standalone SDK, interpreter and Z80 assembler.
    raw = (image/'drivea.dsk').read_bytes()
    report = json.loads((image/'map.json').read_text())
    check(digest(raw) == report['boot_sha256'], 'input identity')
    work.mkdir()
    for name in ('leaf.py', 'counter.mac', 'client.mac'):
        shutil.copyfile(SDK/name, work/name)
    for offset in range(28):
        service = ''.join(chr(65+x%26) for x in bytes.fromhex(digest(raw))[offset:offset+4])
        name = 'ADD'+service
        if (name not in report['rsx']['catalogue'] and service not in report['rsx']['exports']
                and service.encode() not in raw and name.encode() not in raw):
            break
    else:
        raise ValueError('choose another ID')
    client = work/'client.mac'
    client.write_text(client.read_text().replace('TICK', service))

    def run(*cmd):
        subprocess.run(cmd, cwd=work, check=True, stdout=subprocess.DEVNULL)
    for source, target in [('counter', 'leaf.bin'), ('client', 'count.com')]:
        run(assembler, '-fb', '-o'+target, source+'.mac')
    for mode in ('cold', 'hot'):
        run(sys.executable, '-B', 'leaf.py', 'pack', name, service, 'leaf.bin', mode+'.rsx',
            '--fixup', '1', *(['--cold'] if mode == 'cold' else []))
    run(sys.executable, '-B', 'leaf.py', 'install', image/'drivea.dsk', image/'map.json', 'cold.rsx', 'cold.dsk')
    return name, service


def add(work, args, report, files):
    builder = base.Builder(args.profile, work, args.assembler)
    fmt = base.fdf_format.select_fdf(ROOT/'metadata/DISK.FDF', report['saved_map']['formats']['B'])
    builder.write_diskdefs(fmt)
    for name, data in files.items():
        (work/'payload').write_bytes(data)
        subprocess.run(['cpmcp', '-T', 'raw', '-f', 'banked', 'disks/driveb.dsk', 'payload', '31:'+name],
                       cwd=work, check=True)


def reseal(data, offset, value):
    buf = bytearray(data)
    buf[offset] = value
    buf[62:64] = bytes(2)
    buf[62:64] = crc_hqx(buf, 65535).to_bytes(2, 'little')
    return bytes(buf)


class Scenario:
    def __init__(self, mode, ansi, name, service):
        self.mode, self.ansi, self.filename = mode, ansi, name.encode()+b'.RSX'
        self.history = []
        self.service = service.encode().ljust(4)+b" 1.0"

    def exercise(self, exchange):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()

        def line(cmd, result):
            reply = exchange(cmd+b'\r', prompt)
            check(row(result) in reply, f'{cmd!r} missing {result!r}: {reply[-230:]!r}')
            self.history.append([cmd.decode(), result.decode()])
            return reply

        exchange(b'', test.recovery.HINT)
        start = exchange(b'\r', prompt)
        reject, ok = b'RSX rejected', b'RSX updated'
        count, miss = b'COUNT', b'Service unavailable'
        load = b'RSX '+self.filename
        if self.mode == 'badcold':
            check(reject in start, 'no cold rejection message')
            line(count, miss)
        elif self.mode == 'cold':
            line(b'RSX /L', self.service)
            line(count, b'01 counter')
            line(b'RSX /U', reject)
            line(count, b'02 counter')
            line(load+b' R', reject)
            line(count, b'03 counter')
        else:
            line(count, miss)
            line(b'RSX BAD.RSX', reject)
            line(b'RSX WRONG.RSX', reject)
            line(b'RSX COLD.RSX', reject)
            line(load, ok)
            line(b'RSX /L', self.service)
            line(count, b'01 counter')
            line(b'RSX BAD.RSX R', reject)
            line(count, b'02 counter')
            line(load+b' R', ok)
            line(count, b'03 counter')
            line(b'RETIRE', b'Reference, callback, DMA and stale gate passed')
            line(count, miss)
            check(self.service not in line(b'RSX /L', b'NDR '), 'retired service still listed')
        line(b'NDR WORK C7:', b'Named directories updated')
        for cmd, result in [(b'BIG', test.commands.BIG),(b'XL', b'FILE WILL NOT FIT'),(b'BIG', test.commands.BIG)]:
            line(cmd, result)
        exchange(b'exit\r', b'System halted', b'System halted')


def test_files(work, args, sdk, name, service):
    hot = (sdk/'hot.rsx').read_bytes()
    fixture = (ROOT/'tools/fixtures/banked-retire.mac').read_text().replace('TICK', service)
    probe, labels = assemble(work, args.assembler, 'retire', fixture, 256)
    check(labels['IMAGE'] == 256+len(probe), 'probe carrier placement')
    return {
        'COUNT.COM': (sdk/'count.com').read_bytes(),
        'RETIRE.COM': probe+hot,
        name+'.RSX': hot,
        'COLD.RSX': (sdk/'cold.rsx').read_bytes(),
        'BAD.RSX': reseal(hot, 16, 0),
        'WRONG.RSX': hot[:-1]+bytes([hot[-1]^1]),
    }


def profile(work, args, image):
    report = json.loads((image/'map.json').read_text())
    sdk = work/'developer'
    name, service = independent(sdk, image, args.assembler)
    cold = (sdk/'cold.rsx').read_bytes()
    files = test_files(work, args, sdk, name, service)
    raw = (image/'drivea.dsk').read_bytes()

    def kernel(data):
        return digest(data[:349*128]+data[350*128:])
    result = dict(name=name, service=service, os=kernel(raw), original=digest(raw), cold=digest(cold),
                  files={k: digest(v) for k, v in files.items()}, runs={})
    for mode in ('hot', 'cold', 'badcold'):
        root = work/mode
        shutil.copytree(image, root/'disks')
        boot = root/'disks/drivea.dsk'
        if mode == 'cold':
            shutil.copyfile(sdk/'cold.dsk', boot)
        selection = cold if mode == 'cold' else bytes(128)
        if mode == 'badcold':
            selection = reseal(cold, 16, 0)
            boot.write_bytes(raw[:349*128]+selection+raw[350*128:])
        before = boot.read_bytes()
        check(kernel(before) == result['os'] and before[349*128:350*128] == selection,
              'unexpected provisioning change')
        add(root, args, report, files)
        scenario = Scenario(mode, report['recovery']['variant'] == 'ansi', name, service)
        _, trace, _, _ = test.console.run_console(root, args, report['split'], mode, scenario=scenario)
        check(boot.read_bytes() == before, 'guest changed system disk')
        result['runs'][mode] = dict(transcript=trace, commands=scenario.history, disk=digest(before),
                                    os_after=kernel(boot.read_bytes()))
    return result


def expected_profiles():
    return {f'{monitor}/abi{abi}/{split}' for monitor in ('basic', 'ansi')
            for abi in (1, 2) for split in ('8000', 'C000')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('profile', 'simulator', 'images'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--assembler', type=Path, default=shutil.which('z80asm'))
    args = parser.parse_args()
    for key, value in vars(args).items():
        setattr(args, key, value.resolve())
    results = {}
    for d in sorted(args.images.glob('*/abi*/*/map.json'), reverse=True):
        key = str(d.parent.relative_to(args.images))
        print('Testing '+key, file=sys.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            results[key]=profile(Path(tmp), args, d.parent)
    check(set(results) == expected_profiles(), 'missing profiles')
    print(json.dumps(results, indent=2, sort_keys=True))
