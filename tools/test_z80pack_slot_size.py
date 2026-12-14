#!/usr/bin/env python3
"""Check the assembled cpmsim sector-size decoder and its stack budget."""
import argparse
from pathlib import Path

from build_z80pack_image import symbols
from system_layout import LAYOUT
from test_bios import Z80


class Probe(Z80):
    def push(self, value):
        super().push(value)
        self.low = min(self.low, self.sp)


def check(image):
    entry = symbols(image / "disk.lst")["ZP_BYTES"]
    resident = (image / "resident.bin").read_bytes()
    base = LAYOUT["SYSTEM"]
    cpu = Probe(b"")
    cpu.mem[base:base+len(resident)] = resident
    cpu.ix = 0x50E0  # packed size table crosses a page relative to IX
    for mixed in (False, True):
        cpu.mem[cpu.ix+52] = int(mixed)
        for code in range(4):
            cpu.mem[cpu.ix+18] = code
            # Each slot sees every size. Vary adjacent packed bytes too.
            sizes = [(slot + slot // 4 + code) % 4 for slot in range(32)]
            for i in range(8):
                cpu.mem[cpu.ix+53+i] = sum(sizes[4*i+j] << (2*j) for j in range(4))
            for slot in range(32):
                cpu.sp = cpu.low = 0x8000
                cpu.a, cpu.bc, cpu.hl = slot, 0xBEEF, 0x43A5
                cpu.run(entry)
                expected = 128 << (sizes[slot] if mixed else code)
                if (cpu.de, cpu.bc, cpu.hl, cpu.ix, cpu.sp) != (
                        expected, 0xBEEF, 0x43A5, 0x50E0, 0x8000):
                    raise AssertionError((mixed, code, slot, cpu.de, expected))
                # Exclude the two-byte return address pushed by run().
                if 0x7FFE - cpu.low > (2 if mixed else 0):
                    raise AssertionError(f"slot {slot}: stack budget exceeded")
    print("PASS: 128 uniform and 128 mixed slots, preserved registers and stack bounds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-dir", type=Path, required=True)
    check(parser.parse_args().image_dir)
