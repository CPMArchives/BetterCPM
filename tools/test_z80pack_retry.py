#!/usr/bin/env python3
"""Exercise the assembled cpmsim RAM and relocated ROM disk vectors with port fixtures."""
import argparse
import json
from pathlib import Path

from system_layout import LAYOUT
from test_bios import Z80


def cases():
    # Immediate completion, including every possible non-retryable status.
    for status in range(256):
        if status not in (4, 5, 6):
            yield [status]
    for failure in (4, 5, 6):
        for count in range(1, 11):
            yield [failure] * count + [0]
        yield [failure] * 11
    yield [4, 5, 6, 3]
    yield [6, 5, 4] * 3 + [4, 5]


def exercise(payload, origin, entry, drive, track, command, statuses):
    cpu = Z80(b"")
    cpu.mem[origin:origin + len(payload)] = payload
    cpu.mem[drive], cpu.mem[track] = 2, 10
    cpu.sp, cpu.bc, cpu.de, cpu.hl = 0x3800, 0xA55A, 0x4567, 0x8123
    events = []
    values = iter(statuses)

    def read(port):
        events.append((port & 255, None))
        return next(values)

    cpu.port_read = read
    cpu.port_write = lambda port, value: events.append((port & 255, value))
    cpu.run(entry)
    setup = [(10, 2), (11, 10), (15, 0x23), (16, 0x81)]
    if events != setup + [(13, command), (14, None)] * len(statuses):
        raise AssertionError(f"wrong port sequence at {entry:04X}: {events}")
    if (cpu.sp, cpu.bc, cpu.de, cpu.hl) != (0x3800, 0xA55A, 0x4567, 0x8123):
        raise AssertionError("transfer clobbered registers or stack")
    if (cpu.a, cpu.z, cpu.carry) != (statuses[-1], statuses[-1] == 0, False):
        raise AssertionError(f"wrong transfer result for {statuses}")


def check(image):
    rom = image / "rom"
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    count = 0
    for field, payload, origin in (("old_target", (image / "disk.bin").read_bytes(), LAYOUT["DISK"]),
                                   ("new_target", (rom / "rom-image.bin").read_bytes(), 0xDF00)):
        def address(source):
            target, = {r[field] for r in refs if r["component"] == "disk" and r["source"].strip() == source}
            return target

        drive, track = address("LD A,(ZP_DRIVE)"), address("LD A,(ZP_TRACK)")
        for command, jump in enumerate(("JP Z_READ", "JP Z_WRITE")):
            entry = address(jump)
            for statuses in cases():
                exercise(payload, origin, entry, drive, track, command, statuses)
                count += 1
    print(f"cpmsim RAM and ROM physical transfers: {count} port sequences passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-dir", type=Path, required=True)
    check(parser.parse_args().image_dir)
