"""Private-media setup and independent checks for the guarded cpmsim BIOS."""
from __future__ import annotations

import re
import struct

from test_z80pack_rom_storage import FIXTURES

PROBE = FIXTURES / "rom-bios-setup.mac"
CARDS = {"0449": "bios.transfers", "0450": "bios.selection_hl,bios.samples"}
SELECT, TRACK, SECTOR, DMA, READ, WRITE = range(27, 43, 3)
NAMES = dict(zip((SELECT, TRACK, SECTOR, DMA, READ, WRITE),
                 ("SELDSK", "SETTRK", "SETSEC", "SETDMA", "READ", "WRITE")))
# (drive, logical track, logical record) -> first byte of a 128-byte ramp.
SEEDS = {(1, 9, 1): 0x10, (1, 10, 1): 0x20, (1, 10, 7): 0x30, (2, 10, 7): 0x40}
WRITES = {(2, 10, 7): 0x51, (1, 10, 7): 0x52, (1, 9, 7): 0x53, (1, 9, 1): 0x55}


def media(g, drive, records):
    raw = bytearray(b"\xe5" * g.image_bytes)
    slots = g.raw_record_map()
    for (unit, track, sector), seed in records.items():
        if unit == drive:
            pos = track * g.raw_track_bytes + slots[sector] * 128
            raw[pos:pos+128] = bytes(range(seed, seed + 128))
    return raw


def prepare(g, disks):
    for drive, letter in enumerate("bc", 1):
        (disks / f"drive{letter}.dsk").write_bytes(media(g, drive, SEEDS))
    return PROBE.read_text().replace("@DPB@", ",".join(map(str, g.binding(1)[1:16])))


def observations(text, g, disks):
    # Accept only this sequence. In particular, a passing read following a
    # write must reuse the current state without another setup call.
    steps = [(SELECT, i) for i in range(16)]
    steps += [(SELECT, 1), (TRACK, 9), (SECTOR, 1), (DMA, 0x4001), (READ, 0x10),
              (TRACK, 10), (READ, 0x20), (SECTOR, 7), (READ, 0x30),
              (DMA, 0x4183), (READ, 0x30), (SELECT, 2), (READ, 0x40)]
    for setup, seed in zip((None, (SELECT, 1), (TRACK, 9), (SECTOR, 1), (DMA, 0x4001)),
                           range(0x51, 0x56)):
        if setup:
            steps.append(setup)
        steps.extend([(WRITE, seed), (READ, seed)])
    steps.extend([(SELECT, 0), (DMA, 0x80)])
    rows = [line[5:] for line in text.splitlines() if line.startswith("BIOS ")]
    if (len(rows) != len(steps) or text.count("SETUP COMPLETE") != 1
            or "SETUP FAIL" in text):
        raise AssertionError("incomplete BIOS sequence")
    state, selections, transfers = {}, {}, []
    for i, (row, expected) in enumerate(zip(rows, steps)):
        if not re.fullmatch("[0-9A-F]{16}", row):
            raise AssertionError(f"bad controller sample {i}")
        op, arg, status, drive, track, hl = struct.unpack("<BHBBBH", bytes.fromhex(row))
        if (op, arg) != expected:
            raise AssertionError(f"unexpected BIOS call {i}: {row}")
        if op == SELECT:
            if (arg < 4 and not 0 < hl <= 0xfff0) or (arg >= 4 and hl):
                raise AssertionError(f"drive {arg}: invalid DPH {hl:04X}")
            # This profile has one stable DPH per configured drive. Check
            # that property without assuming any particular table location.
            letter = chr(65 + arg)
            if selections.setdefault(letter, f"{hl:04X}") != f"{hl:04X}":
                raise AssertionError(f"changed DPH on {letter}")
        elif hl:
            raise AssertionError(f"unexpected HL sample {i}")
        if op < READ:
            # The invalid command marker is sticky until a real command.
            # Also check the physical drive/track latches for early selection.
            if (status, drive, track) != (7, (arg & 1) ^ 1, 0xfe):
                raise AssertionError(f"early controller activity at {NAMES[op]} {i}: {row}")
            state[op] = arg
        else:
            if (status, drive, track) != (0, state[SELECT], state[TRACK]):
                raise AssertionError(f"missing or misdirected {NAMES[op]} at {i}: {row}")
            transfers.append(f"{NAMES[op]} {chr(65 + drive)} {track} {state[SECTOR]} "
                             f"{state[DMA]:04X} {arg:02X}")
    if len({selections[letter] for letter in "ABCD"}) != 4:
        raise AssertionError("aliased DPH")
    for drive, letter in enumerate("bc", 1):
        actual = (disks / f"drive{letter}.dsk").read_bytes()
        if actual != media(g, drive, {**SEEDS, **WRITES}):
            raise AssertionError(f"incorrect final image on {letter.upper()}")
    return dict(selection_hl=selections, transfers=transfers, samples=rows)
