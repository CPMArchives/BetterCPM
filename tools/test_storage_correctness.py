#!/usr/bin/env python3
"""Execute SQ cases on the assembled shared BIOS and production disk mapper.

Only physical sector READ/WRITE vectors are replaced by controlled host devices.
This qualifies record/mapping behavior, not WD timing, firmware or power safety.
Run after build_bdos.py, build_fileloader.py and build_system.py.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from system_layout import LAYOUT as L
from test_bios import Z80, install_drive_tables

ROOT = Path(__file__).resolve().parents[1]


def symbols(path):
    return {name: int(at, 16) for at, name in re.findall(
        r'^([0-9a-f]{4})\s+.*?\b(\w+):', path.read_text(encoding='latin1'), re.M | re.I)}


class Device:
    def __init__(self, cpu, bios, disk):
        self.cpu, self.bios, self.disk = cpu, bios, disk
        self.media, self.calls = {}, []
        self.read_error = self.write_error = 0
        for vector, hook, port in ((9, 0x7000, 254), (12, 0x7010, 253)):
            cpu.mem[L['DISK']+vector:L['DISK']+vector+3] = bytes(
                (0xc3, hook & 255, hook >> 8))
            cpu.mem[hook:hook+4] = bytes((0xdb, port, 0xb7, 0xc9))
        cpu.port_read = self.io

    def key(self):
        c, b, d = self.cpu, self.bios, self.disk
        return tuple(c.mem[b[n]] for n in
                     ('B_PDrive', 'BIO_PCYL', 'B_PSide', 'BIO_PSEC')) + (
                         128 << c.mem[d['DC_SIZE']],)

    def io(self, port):
        operation = 'read' if port & 255 == 254 else 'write'
        assert port & 255 in (253, 254)
        key, c = self.key(), self.cpu
        self.calls.append((operation, key))
        error = self.read_error if operation == 'read' else self.write_error
        if error:
            return error
        size, address = key[-1], c.hl
        if key not in self.media:
            # Different bytes in every subrecord and on every physical target.
            self.media[key] = bytes((i*13 + (i//128)*29 + sum(key[:-1])) & 255
                                    for i in range(size))
        if operation == 'read':
            c.mem[address:address+size] = self.media[key]
        else:
            self.media[key] = bytes(c.mem[address:address+size])
        return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT/'build/storage-correctness.json')
    a = p.parse_args()
    binary = ROOT/'build/bios/bios.bin'
    bs = symbols(binary.with_suffix('.lst'))
    ds = symbols(ROOT/'build/system/disk.lst')
    results = []
    for size_code in range(4):
        c = Z80(binary.read_bytes())
        c.sp = 0x6800
        install_drive_tables(c)
        device = Device(c, bs, ds)
        size, records = 128 << size_code, 1 << size_code
        # Two-sided, ten-sector common geometry, alternate sector-ID ordering.
        ids = bytes((1, 3, 5, 7, 9, 2, 4, 6, 8, 10))
        spt = 20*records
        for drive in range(4):
            binding = L['TABLES']+80*drive+16
            c.setword(binding+1, spt)
            c.mem[binding+16:binding+20] = bytes((80, 10, size_code, 0x80))
            c.mem[binding+20:binding+30] = ids

        def call(index, bc=None):
            if bc is not None:
                c.bc = bc
            c.run(L['BIOS']+3*index, limit=30000)

        def select(drive, track, sector, dma=0x7200):
            call(9, drive)
            assert c.hl, ('SELDSK', drive)
            call(10, track)
            call(11, sector)
            call(12, dma)

        def check(name):
            results.append({'case': name, 'physical_bytes': size, 'status': 'PASS'})

        for drive in range(4):
            select(drive, 7, spt-1)
            before = len(device.calls)
            call(8)
            assert c.word(bs['BIO_TRACK']) == 0
            assert c.word(bs['BIO_SECTOR']) == spt-1
            assert c.word(bs['BIO_DMA']) == 0x7200
            assert len(device.calls) == before  # HOME does not invent a write.
            call(13)
            assert c.a == 0 and device.calls[-1][1][1] == 0
        check('SQ-01 HOME followed by READ, A-D, sector and DMA retained')

        for drive in range(4):
            for track in (0, 79):
                # First/last physical sectors on both sides; every subrecord.
                for physical in (0, 9, 10, 19):
                    for quarter in range(records):
                        sector = physical*records+quarter
                        select(drive, track, sector)
                        call(13)
                        assert c.a == 0
                        key = device.calls[-1][1]
                        assert key[1:4] == (track, physical//10, ids[physical % 10])
                        before = dict(device.media)
                        old = device.media[key]
                        payload = bytes((drive*17+quarter+i+0x31) & 255 for i in range(128))
                        c.mem[0x7200:0x7280] = payload
                        call(14, sector % 3)  # write types 0, 1, 2
                        assert c.a == 0
                        expected = old[:quarter*128]+payload+old[(quarter+1)*128:]
                        before[key] = expected
                        assert device.media == before, ('sibling/unrelated change', key, quarter)
                        call(13)
                        assert bytes(c.mem[0x7200:0x7280]) == payload
        check('SQ-04/SQ-16 all subrecords, A-D, boundary tracks, sides, IDs, write types')

        select(1, 3, records-1)
        call(13)
        unchanged = dict(device.media)
        payload = bytes([0xa7])*128
        c.mem[0x7200:0x7280] = payload
        for error in (4, 8, 64):
            device.read_error = error
            before = len(device.calls)
            call(14)
            assert c.a == error and len(device.calls) == before+1
            assert device.calls[-1][0] == 'read' and device.media == unchanged
            assert bytes(c.mem[0x7200:0x7280]) == payload
            call(13)
            assert c.a == error and bytes(c.mem[0x7200:0x7280]) == payload
        device.read_error = 0
        check('SQ-05 failed prerequisite read suppresses write and preserves DMA')
        for error in (1, 8, 64):
            device.write_error = error
            call(14)
            assert c.a == error and device.media == unchanged
            assert bytes(c.mem[0x7200:0x7280]) == payload
        device.write_error = 0
        call(14)
        assert c.a == 0
        call(13)
        assert bytes(c.mem[0x7200:0x7280]) == payload
        check('SQ-06 failed writes propagate; explicit retry succeeds')

        # Deliberately allowed aliases: two logical drives, one physical unit.
        c.mem[L['TABLES']+160+16] = 1
        select(2, 3, records-1)
        call(13)
        assert bytes(c.mem[0x7200:0x7280]) == payload
        check('SQ-08 sequential BIOS alias reads see completed writes')
        key = device.calls[-1][1]
        device.media[key] = bytes([0x5c])*size
        call(13)
        assert bytes(c.mem[0x7200:0x7280]) == bytes([0x5c])*128
        check('SQ-10/SQ-11 direct BIOS rereads replaced/external data; no persistent cache')

        for dma in (0x7f80, 0x7fc0, 0x8000):
            select(1, 4, records-1, dma)
            c.mem[dma-1] = 0x3e
            c.mem[dma+128] = 0x6d
            call(13)
            expected = bytes(c.mem[dma:dma+128])
            assert c.a == 0
            assert c.mem[dma-1] == 0x3e and c.mem[dma+128] == 0x6d
            call(14)
            assert c.a == 0 and bytes(c.mem[dma:dma+128]) == expected
        check('SQ-14 flat-RAM DMA crosses 8000h with canaries intact')
        select(1, 0, 0)
        for track, sector in ((80, 0), (0x100, 0), (0, spt), (0, 0x100)):
            call(10, track)
            call(11, sector)
            count = len(device.calls)
            call(13)
            assert c.a != 0 and len(device.calls) == count
            call(14)
            assert c.a != 0 and len(device.calls) == count
        call(9, 4)
        assert c.hl == 0
        check('SQ-15 invalid track/record rejected before physical I/O; invalid SELDSK')

    inputs = [binary, binary.with_suffix('.lst'), ROOT/'build/system/disk.bin',
              ROOT/'build/system/tables.bin', Path(__file__).resolve()]
    report = {'status': 'PASS', 'scope': __doc__, 'checks': results,
              'inputs': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
                         for f in inputs},
              'limits': ['controlled physical devices; no controller timing or physical hardware',
                         'shared Model 4 record path and common mapper, not all platform adapters',
                         'no full BDOS media-change, format or warm-boot qualification',
                         'flat DMA case is not RomWBW bank-switch qualification']}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2)+'\n')
    print(f'PASS: {len(results)} storage case groups across 128/256/512/1024-byte sectors')


if __name__ == '__main__':
    main()
