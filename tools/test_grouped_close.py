"""Exercise real BDOS calls on private CCS disks. Never change the supplied images."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from build_ccp import assemble
from build_z80pack_image import DEFAULT_FORMAT, disk_definition
from fdf_format import select_fdf
from test_z80pack_sysgen_install import session
from test_z80pack_rom_storage import put

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT/'tests/fixtures/conformance/grouped-close.mac'
FORMAT = select_fdf(ROOT/'metadata/DISK.FDF', DEFAULT_FORMAT)
PROBES = (128, 129, 255, 256, 257)
# Published Banked comparison, 3b981afe, ABI 1 and 2, both memory splits.
SEEDS = ('be989ecfecb41c0030373c9d90588d86ee45db2470535f228619735e01c599a1',
         'acf8873d1bca567256eb4a4c78ef83f827b46e287c686947ca126984bfea3a23')
GOOD = ('0b321d5178a50a6f5bbe57e854881c94b462adc55c0bb497d77b6f4331c077da',
        '2390f40c1667d89c1a77e02cf02c0f09c5c12353288b3a6890da9f48faae8cfb')
BAD = '992aa3c3681a20b24b6456a6d90ec37f9720f7d5ecbd80574202e628b63e1115'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expected(back):
    records = bytearray(257)
    for n in range(15, 256, 16):
        records[n] = n
    records[2], records[128], records[129], records[256] = 0xa5, 0x6b, 0x7c, 0xd4
    if back:
        records[127] = 0x5a
    return b''.join(bytes([v])*128 for v in records)


def program(work, mode, back, sequential=False):
    block, buf = (0xbfee, 0x7fc0) if mode == 2 else (0x7fee, 0xbfc0)
    header = f'MODE EQU {mode}\nBACKWARD EQU {int(back)}\nBLOCK EQU {block}\nBUFFER EQU {buf}\n'
    src = CLIENT.read_text()
    if mode == 3:
        # A fresh FCB for each probe. Log status even after a failed read.
        calls = ''.join(f"""        CALL INIT
        LD C,15
        CALL DIRECTORY
        LD HL,{n}
        CALL SETPOS
        LD C,33
        CALL FILE
""" for n in PROBES)
        src = src[:src.index('        IF MODE NE 2')]+calls+src[src.index('        LD DE,PASS'):]
        src = src[:src.index('RANGE:')]+src[src.index('SETPOS:'):]
        src = src[:src.index('        IF MODE NE 0')]+src[src.index('TRACE:'):]
        src = src.replace('SKIP:\n        ENDIF','SKIP:')
        src = src.replace("DB 0,'RNDTEST DAT'", "DB 2,'RNDTEST DAT'")  # B even when launched from C
    if sequential:
        src = src.replace('        LD HL,127\n        CALL OVER','''        LD HL,127
        CALL SETPOS
        LD C,33
        CALL SUCCESS
        LD A,05AH
        CALL FILL
        LD C,21
        CALL SUCCESS''')
    return assemble(Path.home()/'bin/z80asm', header+src, work/f'{mode}.bin', work/f'{mode}.lst', 256)


def payload(raw, back, broken):
    # Read physical blocks independent of RC and CP/M's file-size result.
    f = FORMAT
    slots = f.raw_record_map()

    def record(n):
        track, slot = divmod(n, f.spt)
        start = ((f.off+track)*f.spt+slots[slot])*128
        return raw[start:start+128]

    directory = b''.join(record(n) for n in range(f.directory_blocks << f.bsh))
    entries = [directory[i:i+32] for i in range(0, len(directory), 32)
               if directory[i:i+12] == b'\0RNDTEST DAT']
    first, second = entries
    assert first[12:16] == bytes([1, 0, 0, 1 if broken else 128]), first
    assert second[12:16] == bytes([2, 0, 0, 1]), second
    blocks = first[16:]+second[16:17]
    assert len(set(blocks)) == 17 and min(blocks) >= f.directory_blocks
    data = b''.join(record((b << f.bsh)+i) for b in blocks for i in range(16))[:257*128]
    assert data == expected(back)
    return dict(entries=[e.hex() for e in entries], allocation=blocks.hex(), payload_sha256=sha(data))


def run(image, sim, work, back, old, seeds, sequential=False):
    disks = work/'disks'
    disks.mkdir(parents=True)
    system = image.read_bytes()
    (disks/'drivea.dsk').write_bytes(system)
    b = disks/'driveb.dsk'
    c = disks/'drivec.dsk'
    (work/'diskdefs').write_text(disk_definition(FORMAT))
    for letter in 'bcd':
        (disks/f'drive{letter}.dsk').write_bytes(b'\xe5'*FORMAT.image_bytes)
    if seeds and not sequential:
        b.write_bytes((seeds/f'seed{int(back)}'/'initial.dsk').read_bytes())
        assert sha(b.read_bytes()) == SEEDS[back]
    else:
        put(b,'RWRITE.COM',program(work,1,back,sequential))
        put(b,'RREAD.COM',program(work,2,back))
    put(c,'PROBE.COM',program(work,3,back))
    start = b.read_bytes()
    (work/'initial.dsk').write_bytes(start)
    broken = back and old
    prompt = b'B0> _ '
    def boot(label, commands):
        steps = [(b'B0:\r',prompt,10)]+[(name+b'\r',prompt,30) for name in commands]
        return session(sim,disks,steps,work/(label+'.log'),initial_prompt=b'A0> _ ')
    status = b'Random I/O failed' if broken else b'Random I/O passed'
    log = boot('write',[b'RWRITE',b'RREAD'])
    assert b'Random I/O passed' in log and log.count(status) == (1 if broken else 2), log[-350:]
    raw = b.read_bytes()
    (work/'written.dsk').write_bytes(raw)
    result = payload(raw,back,broken)
    if seeds and not sequential:
        assert sha(raw) == (BAD if broken else GOOD[back]), sha(raw)
    cold = boot('cold',[b'RREAD',b'C:PROBE'])
    assert b.read_bytes() == raw
    reader, probe = cold.split(b'C:PROBE \r\n',1)
    assert status in reader and b'Random I/O passed' in probe
    def traces(data, fn):
        return [bytes.fromhex(x.decode()) for x in re.findall(rb'[0-9A-F]{76}',data) if int(x[2:4],16)==fn]
    size, = traces(reader,35)
    assert size[0]==0 and int.from_bytes(size[-3:],'little')==257
    reads = traces(reader,33)
    if broken:
        assert reads[-1][0]==1 and reads[-1][-3:]==bytes([255,0,0])
    samples = traces(probe,33)
    assert [int.from_bytes(x[-3:],'little') for x in samples] == list(PROBES)
    values = [x[0] for x in samples]
    assert values == ([0,1,1,0,1] if broken else [0,0,0,0,1]),values
    result.update(size=257,probes=dict(zip(PROBES,values)),first_reverse_eof=255 if broken else None,
                  verified_records=1 if broken else 257,initial_sha256=sha(start),written_sha256=sha(raw),
                  write_log_sha256=sha(log),cold_log_sha256=sha(cold))
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without Python optimization to enable assertions')
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('image','simulator','output','seeds'):
        ap.add_argument('--'+name,type=Path,required=name!='seeds')
    ap.add_argument('--legacy-sha256',choices=(
        'c443fbde6a0ed60c649f38229539eaea4190c7f7887bc2480fef7724c3f83659',
        'fd9c2b91c23e00230134f19027a550098557d64df903df43d09ef4dd815f8e63'),
        help='Only a pinned failing image may expect EOF at 255')
    a=ap.parse_args()
    image_hash=sha(a.image.read_bytes())
    if a.legacy_sha256 and image_hash!=a.legacy_sha256:
        ap.error('legacy image hash mismatch')
    report=dict(system_sha256=image_hash,simulator_sha256=sha(a.simulator.read_bytes()),
                geometry=vars(FORMAT),client_sha256=sha(CLIENT.read_bytes()))
    for case in ('backward','normal','sequential'):
        if case=='sequential' and a.legacy_sha256:
            continue
        report[case]=run(a.image,a.simulator.resolve(),a.output.resolve()/case,case!='normal',
                         bool(a.legacy_sha256),a.seeds,case=='sequential')
        print(case,report[case]['probes'],report[case]['written_sha256'],flush=True)
    (a.output/'result.json').write_text(json.dumps(report,indent=2)+'\n')
