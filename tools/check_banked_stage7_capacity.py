#!/usr/bin/env python3
"""Exercise disk and directory exhaustion with a live FCB on disposable disks."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest
from check_banked_modules import expected_profiles
from test_z80pack_sysgen_install import session


class Probe:
    def __init__(self, ansi, command, message):
        self.command, self.message = command, message
        self.ansi = ansi

    def exercise(self, x):
        row = test.commands.ROW if self.ansi else bytes
        prompt = row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'\r', prompt)
        reply = x(self.command, prompt)
        check(row(self.message) in reply, reply[-350:])
        x(b'exit\r', b'System halted', b'System halted')


def layout(stock):
    if stock:
        return 128, 2, [6*i % 26 + offset for offset in (0, 1) for i in range(13)]
    return 256, 6, [0, 4, 8, 12, 16, 2, 6, 10, 14, 1, 5, 9, 13, 17, 3, 7, 11, 15]


def offsets(stock):
    size, skip, skew = layout(stock)
    for track in range(skip, 77 if stock else 80):
        for sector in skew:
            yield (track*len(skew)+sector)*size


def seed(stock, files):
    # Each file fits one directory entry on both geometries.
    block = 1024 if stock else 2048
    logical = bytearray(b'\xe5'*2048)
    for index, (name, data) in enumerate(files.items()):
        start = len(logical)//block
        stem, ext = name.split('.')
        entry = bytearray(32)
        entry[0] = 0 if stock else 31
        entry[1:12] = (stem.ljust(8)+ext).encode()
        entry[15] = len(data)//128
        count = (len(data)+block-1)//block
        entry[16:16+count] = bytes(range(start, start+count))
        logical[index*32:index*32+32] = entry
        logical.extend(data.ljust(block*count, b'\xe5'))
    raw = bytearray(b'\xe5'*(256256 if stock else 368640))
    size = layout(stock)[0]
    for i, offset in enumerate(offsets(stock)):
        if i*size >= len(logical):
            break
        raw[offset:offset+size] = logical[i*size:i*size+size]
    return raw


def verify(raw, stock, files):
    size = layout(stock)[0]
    block = 1024 if stock else 2048
    logical = b''.join(raw[o:o+size] for o in offsets(stock))
    found = {}
    for i in range(0, 2048, 32):
        entry = logical[i:i+32]
        if entry[0] == 229:
            continue
        check(entry[0] == (0 if stock else 31) and entry[12:15] == bytes(3), entry)
        name = entry[1:9].decode().rstrip()+'.'+entry[9:12].decode()
        check(name not in found, name)
        data = b''.join(logical[b*block:(b+1)*block] for b in entry[16:] if b)
        found[name] = data[:entry[15]*128]
    check(found.keys() == files.keys(), found.keys() ^ files.keys())
    for name in files:
        check(found[name] == files[name], name+' data mismatch')


def trial(work, args, key, function, code):
    stock = key == 'stock'
    disks = work/'disks'
    boot = disks/'drivea.dsk'
    target = disks/('driveb.dsk' if stock else 'drivee.dsk')
    if stock:
        disks.mkdir()
        shutil.copyfile(args.stock, boot)
        fmt, user, block, blocks = 'ibm-3740', '0:', 1024, 241
    else:
        shutil.copytree(args.images/key, disks)
        shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
        info = json.loads((disks/'map.json').read_text())
        check(digest(boot.read_bytes()) == info['boot_sha256'], key)
        check(target.read_bytes() == b'\xe5'*368640, 'expected blank E')
        fmt, user, block, blocks = 'banked', '31:', 2048, 165

    def copy(disk, source, dest):
        subprocess.run(['cpmcp', '-T', 'raw', '-f', fmt, disk, source, dest],
                       cwd=work, check=True)

    def put(disk, name, data):
        (work/'seed').write_bytes(data)
        copy(disk, 'seed', user+name)

    put(boot if stock else disks/'driveb.dsk', 'CAPACITY.COM', code)
    if function == 22:
        files = {f'F{i:03}.DAT': bytes([i])*128 for i in range(63)}
    else:
        chunk = 12 if stock else 7
        files = {f'B{j:03}.DAT': b''.join(bytes([i])*block for i in range(j, min(j+chunk, blocks-1)))
                 for j in range(0, blocks-1, chunk)}
    initial = {'SPARE.DAT': b'S'*block, **files}
    target.write_bytes(seed(stock, initial))
    verify(target.read_bytes(), stock, initial)
    before = digest(target.read_bytes())
    original = digest(boot.read_bytes())
    def inspect():
        subprocess.run(['fsck.cpm', '-T', 'raw', '-n', '-f', fmt, target],
                       cwd=work, check=True, stdout=subprocess.PIPE)

    inspect()
    files['RESULT.DAT'] = b'Z'*128
    for command, message in [(b'CAPACITY\r', b'Retry passed'),
                             (b'CAPACITY V\r', b'Readback passed')]:
        if stock:
            trace = session(args.simulator, disks, [(command, b'A>', 10),
                            (b'BYE\r', b'System halted', 10)], initial_prompt=b'A>')
            check(message in trace, trace[-280:])
        else:
            probe = Probe(key.startswith('ansi'), command, message)
            test.console.run_console(work, args, info['split'], key, scenario=probe)
        check(original == digest(boot.read_bytes()), 'boot changed')
        verify(target.read_bytes(), stock, files)
        inspect()
        if command == b'CAPACITY\r':
            closed = target.read_bytes()
        else:
            check(closed == target.read_bytes(), 'cold read changed disk')
    return dict(cold_readback=True, probe=digest(code), before=before, after=digest(target.read_bytes()),
                boot=original, preserved_bytes=sum(map(len, files.values()))-128)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ('stock', 'images', 'simulator'):
        p.add_argument('--'+opt, type=Path, required=True)
    args = p.parse_args()
    args.simulator = args.simulator.resolve()
    source = (test.FIXTURES/'banked-capacity.mac').read_text()
    results = {}
    for key in sorted(expected_profiles())+["stock"]:
        results[key] = {}
        for fn in (21, 34, 40, 22):
            print(key, fn, file=sys.stderr)
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                prefix = f"TARGET EQU {2 if key == 'stock' else 5}\nCALLNO EQU {fn}\n"
                binary, _ = assemble(work, shutil.which('z80asm'), 'probe', prefix+source, 256)
                results[key][fn] = trial(work, args, key, fn, binary)
    print(json.dumps(dict(profiles=results, simulator=digest(args.simulator.read_bytes()),
                          stock=digest(args.stock.read_bytes())), indent=2, sort_keys=True))
