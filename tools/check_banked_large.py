#!/usr/bin/env python3
"""Disposable Banked 1.1 feasibility test. No installed image or FDF changes."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

import build_banked_modules as modules
import check_banked_integration as test
from check_banked_calls import ROOT, assemble, check, digest

base = modules.base
BLOCK = 8192
SIZE = 1024*BLOCK


class Linear:
    """Private experimental DPB, no floppy sector list."""
    name = 'LINEAR8'
    cylinders = 128
    sides = 2
    sector_bytes = 128

    def binding(self, unit):
        dpb = struct.pack('<HBBBHHBBHH', 256, 6, 63, 3, 1023, 255, 128, 0, 0, 0)
        return (bytes([unit])+dpb).ljust(64, b'\0')


class Builder(modules.Builder):
    def place(self, name, start, limit, data):
        if name == 'native':
            data = bytearray(data)
            for i, letter in enumerate(base.LETTERS):
                self.volumes[letter] = Linear()
                offset = 80*i+16
                data[offset:offset+64] = Linear().binding(self.routes[letter])
        return super().place(name, start, limit, data)

    def assemble(self, name, origin, source=None, includes=None, **links):
        if name == 'mapper':
            links['WIDE'] = int(self.wide)
            body = (test.FIXTURES/'banked-large-map.inc').read_text()
            source = source[:source.index('Z_MAP:')] + body + source[source.index('Z_BADIX:'):]
            # The separate boot reader expects the high sector port cleared.
            source = source.replace('        IN A,(14)\n        PUSH AF',
                                    '        IN A,(14)\n        PUSH AF\n        XOR A\n        OUT (17),A')
        return super().assemble(name, origin, source, includes, **links)


def entry(name, first, count, records):
    check(0 < records <= 512 and 1 <= count <= 8, 'extent size')
    stem, ext = name.split('.')
    fields = bytes([31])+(stem.ljust(8)+ext).encode()
    blocks = b''.join(struct.pack('<H', n) for n in range(first, first+count))
    return fields+bytes([(records-1)//128, 0, 0, (records-1)%128+1])+blocks.ljust(16,b'\0')


def volume(files):
    disk = bytearray(SIZE)
    disk[:BLOCK] = b'\xe5'*BLOCK
    directory = bytearray()
    block = 1
    for name, data in files.items():
        count = (len(data)+BLOCK-1)//BLOCK
        directory.extend(entry(name, block, count, (len(data)+127)//128))
        disk[block*BLOCK:block*BLOCK+len(data)] = data
        block += count
    while block < 1023:
        count = min(8, 1023-block)
        directory.extend(entry(f'F{block:04}.BIN', block, count, count*64))
        block += count
    check(len(directory) < BLOCK, 'directory full')
    disk[:len(directory)] = directory
    return disk, len(directory)


class Session:
    def __init__(self, mode):
        self.mode = mode

    def exercise(self, x):
        prompt = test.commands.prompt()
        x(b'', test.recovery.HINT)
        x(b'R', test.recovery.MENU)
        x(b'M', prompt)
        reply = x(b'large '+self.mode+b'\r', prompt)
        check(b'ABCDEFGHIJKLMNOP pass' in reply, reply[-350:])
        reply = x(b'big\r', prompt)
        check(test.commands.BIG in reply, reply[-350:])
        x(b'exit\r', b'System halted', b'System halted')


def trial(args, work, split, wide):
    builder = Builder(args.profile, work, Path(shutil.which('z80asm')), recovery=True,
                      monitor=False, separate_mapper=True, drive_map=base.LETTERS,
                      saved_media='ccs', demo=args.demo)
    builder.wide = wide
    report = builder.build(2, split, 'B0:SUBMIT STARTUP', installable=True)
    check(report['common'] == 0xf900 and report['bound'] == 0xfcff, 'common changed')
    disks = work/'disks'
    disks.mkdir()
    (disks/'drivea.dsk').write_bytes(builder.disk)
    probe, _ = assemble(work, 'z80asm', 'large',
                        (test.FIXTURES/'banked-large-test.mac').read_text(), 256)
    shutil.copyfile(ROOT/'sdk/banked/diskdefs', work/'diskdefs')
    demo = args.demo/'abi2'/f'{split:04X}'/'driveb.dsk'
    subprocess.run(['cpmcp','-T','raw','-f','banked',demo,'0:big.com','big.com'], cwd=work, check=True)
    big = (work/'big.com').read_bytes()
    check(len(big) == 63488, 'BIG size')
    programs = {'LARGE.COM':probe, 'BIG.COM':big, 'EXIT.COM':builder.assemble('exit', 256)[0]}
    expected = {}
    for i, letter in enumerate(base.LETTERS):
        disk, pos = volume(programs if i == 1 else {})
        path = disks/('drive'+('p' if i == 0 else letter.lower())+'.dsk')
        start = (63*SIZE if i != 15 else 0) if wide else (SIZE if i == 0 else 0)
        with path.open('r+b' if path.exists() else 'wb') as f:
            if wide and i != 15:
                f.seek(start-128)
                f.write(b'G'*128)
            f.seek(start)
            f.write(disk)
            if wide and i == 15:
                f.write(b'H'*128)
        disk[pos:pos+32] = entry('LAST.DAT',1023,1,64)
        disk[-BLOCK:] = b''.join(bytes(range(i+j, i+j+128)) for j in range(64))
        expected[letter] = path, start, digest(disk)
    result = {}
    for mode in (b'W', b'R'):
        _, trace, _, _ = test.console.run_console(work,args,split,'large',scenario=Session(mode))
        result[mode.decode()] = trace
        check((disks/'drivea.dsk').read_bytes() == builder.disk, 'boot changed')
        for letter, (path, start, sha) in expected.items():
            length = 64*SIZE if wide else (2*SIZE if path.name == 'drivep.dsk' else SIZE)
            check(path.stat().st_size == length, 'image size')
            with path.open('rb') as f:
                if wide:
                    f.seek(start-128 if start else SIZE)
                    check(f.read(128) == (b'G' if start else b'H')*128, 'slice guard')
                f.seek(start)
                check(digest(f.read(SIZE)) == sha, 'unexpected changes on '+letter)
    return dict(bdos=report['components']['bdos']['sha256'], boot=report['boot_sha256'], mapper=report['components']['mapper']['code_bytes'],
                common=report['common'], bound=report['bound'], tpa=len(big), traces=result,
                disks={k:v[2] for k,v in expected.items()})


def host_boundary(work, fmt, size, block, slots):
    """Independent cpmtools check of the RCP/M directory and allocation limits."""
    path = work/'host.dsk'
    payload = bytes(range(256))*(block//256)
    last = size//block-1
    item = bytearray(entry('HIGH.DAT', last, 1, block//128))
    item[0] = 0
    with path.open('wb') as image:
        image.write(b'\xe5'*(32*(slots-1))+item)
        image.seek(size-block)
        image.write(payload)
    with path.open('rb') as image:
        image.seek(32*(slots-1))
        number = struct.unpack_from('<H', image.read(32), 16)[0]
        image.seek(number*block)
        check(image.read(block) == payload and image.tell() == size, fmt+' direct read')
    cp = subprocess.run(['cpmcp', '-T', 'raw', '-f', fmt, path, '0:HIGH.DAT', 'high.dat'],
                        cwd=work, capture_output=True, text=True)
    if not cp.returncode:
        check((work/'high.dat').read_bytes() == payload, fmt+' final block')
    else:
        check(fmt == 'z80pack-hd' and 'Bad parameter' in cp.stderr, cp.stderr)
    return dict(bytes=size, directory_index=slots-1, block=last, last_record=size//128-1,
                sha256=digest(payload), cpmcp_status=cp.returncode, stderr=cp.stderr.strip())


def formats(work):
    import fdf_v1 as v
    import fdf_format as f
    result = {}
    for n in (32, 64):
        source = f"""FDF_VERSION 1
FORMAT
ID BIG8
SPT 256
BSH 6
DSM 1023
DRM 255
AL0 128
AL1 0
CKS 0
OFF 0
PSECTORS {n}
SECSIZE {32768//n}
CYLINDERS 128
SIDES 2
ENCODING MFM
SECTOR_IDS {','.join(map(str,range(1,n+1)))}
END
"""
        defs = v.parse(source)
        check(v.read_fdb(v.serialize(defs)).descriptors[0].format == defs[0], 'FDF round trip')
        path = work/'DISK.FDF'
        path.write_text(source)
        fmt = f.select_fdf(path, 'BIG8')
        check(fmt.image_bytes == SIZE, 'FDF image size')
        result[str(n)] = dict(sector_bytes=32768//n, binding_bytes=len(fmt.binding(1)))
        try:
            v.parse(source.replace('DSM 1023', 'DSM 1024'))
        except ValueError as exc:
            check('record-address range' in str(exc), str(exc))
        else:
            raise ValueError('unexpected FDF v1 acceptance of 65,600 records')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('profile','demo','simulator'):
        p.add_argument('--'+name, required=True, type=lambda item: Path(item).resolve())
    args=p.parse_args()
    results={}
    with tempfile.TemporaryDirectory() as folder:
        results["formats"] = formats(Path(folder))
    for fmt, size, block, slots in (("z80pack-hd", 4177920, 2048, 1024),
                                    ("z80pack-hdb", 536870912, 16384, 8192)):
        with tempfile.TemporaryDirectory() as folder:
            results[fmt] = host_boundary(Path(folder), fmt, size, block, slots)
    for split in (0x8000, 0xc000):
        for wide in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                key = ('sparse512' if wide else 'packed')+f'/{split:04X}'
                results[key] = trial(args, Path(folder), split, wide)
    print(json.dumps(results, indent=2, sort_keys=True))
