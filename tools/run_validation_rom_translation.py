#!/usr/bin/env python3
"""Trace relocated BDOS positioning and exercise live null and translated drives."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import rom_bios_setup as bios
import run_validation_rom as returning
import run_validation_rom_tables as tables
from run_validation_returning import sha

from test_bios import Z80
from test_z80pack_rom_storage import FIXTURES

PROBE = FIXTURES / "rom-translation.mac"
CARDS = {"0453": "translation.boundaries", "0454": "translation.vectors"}


def prepare(g, disks):
    if g.spt != 36 or g.block_bytes != 2048 or g.off != 6:
        raise ValueError("expected the pinned protected geometries")
    # Rotate within each logical track before the adapter's FDF skew. Put
    # the directory and file data through the same permutation.
    blocks = (8, 9, 10, g.dsm)
    entry = tables.extent(g, b"POSITIONDAT", blocks, 64)
    slots = g.raw_record_map()
    for unit, letter in enumerate("bc", 1):
        data = bytes((unit * 64 + i + j) & 255 for i in range(64) for j in range(128))
        raw = tables.fixture(g, entry, blocks, data)
        if unit == 2:
            source = raw
            raw = bytearray(source)
            for base in range(g.off * g.raw_track_bytes, len(raw), g.raw_track_bytes):
                for sector, slot in enumerate(slots):
                    dest = base + slots[(sector + 5) % g.spt] * 128
                    start = base + slot * 128
                    raw[dest:dest+128] = source[start:start+128]
        (disks / f"drive{letter}.dsk").write_bytes(raw)
    xlt = [(s + 5) % g.spt for s in range(g.spt)]
    return PROBE.read_text().replace("@XLT@", ",".join(map(str, xlt)))


class Trace(Z80):
    """Observe CALL operands before the model enters each public BIOS vector."""
    def word(self, address):
        value = super().word(address)
        if address == self.pc and self.mem[address-1] == 0xcd and value in self.vectors:
            self.calls.append((self.vectors[value], self.bc, self.de, self.hl))
        return value


def trace(image, g):
    # Use the relocation inventory to locate the actual protected instructions
    # and RAM operands. Execute the ROM jump table and implementations intact.
    rom = image / "rom"
    refs = json.loads((rom / "rom-references.json").read_text())["references"]

    def target(instruction):
        values = {r["new_target"] for r in refs if r["component"] in ("bdos", "bios")
                  and " ".join(r["source"].split(";")[0].split()) == instruction}
        if len(values) != 1:
            raise ValueError(f"ambiguous or missing {instruction}")
        return values.pop()

    cpu = Trace(b"")
    manifest, _ = returning.verified_boot(image)
    payload = (rom / "rom-boot.bin").read_bytes()
    cpu.mem[manifest["base"]:] = payload
    entry = target("JP UB_POSITION")
    dpbc = target("LD DE,(UB_DPBC)")
    dph = 0x60ff                         # cross a page on the XLT word
    cpu.setword(target("LD HL,(UB_DPH)"), dph)
    cpu.mem[dpbc:dpbc+15] = g.binding(1)[1:16]
    trk = target("LD (BIO_TRACK),BC")
    sec = target("LD (BIO_SECTOR),BC")
    names = ("SETTRK", "SECTRAN", "SETSEC")
    cpu.vectors = {target("CALL BIO_" + name): name for name in names}
    base = json.loads((rom / "rom-image.json").read_text())["entries"]["bios_boot"]
    if list(cpu.vectors) != [base + i for i in (30, 48, 33)]:
        raise AssertionError("wrong public vectors")
    cpu.sp = 0x9000
    last = (g.dsm + 1) * (g.block_bytes // 128) - 1
    boundaries = []
    for xlt in (0, 0x70f0):
        cpu.setword(dph, xlt)
        if xlt:
            cpu.mem[xlt:xlt+g.spt] = bytes((s + 5) % g.spt for s in range(g.spt))
        for record in range(last + 1):
            track, logical = divmod(record, g.spt)
            sector = (logical + 5) % g.spt if xlt else logical
            track += g.off
            cpu.calls = []
            cpu.hl, cpu.carry = record, True
            cpu.setword(trk, 0xffff)
            cpu.setword(sec, 0xffff)
            cpu.run(entry, limit=2000)
            if (tuple(c[0] for c in cpu.calls) != names or cpu.calls[0][1] != track
                    or cpu.calls[1][1:3] != (logical, xlt)
                    or cpu.calls[2][1] != sector or cpu.calls[2][3] != sector
                    or (cpu.word(trk), cpu.word(sec)) != (track, sector)
                    or (cpu.sp, cpu.a, cpu.carry, cpu.z) != (0x9000, 0, False, True)):
                raise AssertionError(f"record {record}, XLT {xlt:04X}: {cpu.calls}")
            if record in (0, g.spt-1, g.spt, 143, 144, last):
                boundaries.append([record, track, logical, xlt, sector])
    # Isolate the word carry in SETTRK without issuing out-of-range disk I/O.
    cpu.setword(dpbc + 13, 255)
    word_tracks = []
    for record in (g.spt - 1, g.spt):
        cpu.calls = []
        cpu.hl = record
        cpu.run(entry)
        word_tracks.append(cpu.word(trk))
    if word_tracks != [255, 256]:
        raise AssertionError("SETTRK lost the high track byte")
    if cpu.mem[manifest["base"]:] != payload:
        raise AssertionError("ROM changed during instruction trace")
    return dict(vectors={name: f"{addr:04X}" for addr, name in cpu.vectors.items()},
                positions=2 * (last + 1), boundaries=boundaries, synthetic_tracks=word_tracks)


def check_set(image, simulator, suite, work, previous):
    # The guest changed. Re-establish the complete returning baseline on
    # these exact bytes before using the historical ledger as a template.
    returning.qualify(image, suite, simulator, work / "returning")
    path = work / "returning/returning.json"
    current = json.loads(path.read_text())
    for key in ("catalog_sha256", "suite_revision", "simulator_sha256", "cards_sha256"):
        if current[key] != previous[key]:
            raise ValueError(f"{image}: returning {key} changed")
    receipt = image / "rom/rom-xip-qualification.json"
    xip = json.loads(receipt.read_text())
    if (not xip["protected_xip_qualified"]
            or xip["system_disk_sha256"] != current["source_disks"]["drivea.dsk"]
            or any(xip[k] != current[k] for k in ("image_sha256", "hex_sha256", "simulator_sha256"))):
        raise ValueError(f"{image}: protected execution receipt mismatch")
    result = tables.run(image, simulator, work / "tables", current)
    g, text, direct = tables.session(image, simulator, work / "bios", current, "SETUP",
                                     bios.prepare, {"driveb.dsk", "drivec.dsk"})
    direct.update(bios.observations(text, g, work / "bios/disks"))
    g, text, translated = tables.session(image, simulator, work / "translation", current,
                                         "XLTCHECK", prepare, set())
    if (text.count("XLTCHECK B OK") != 1 or text.count("XLTCHECK COMPLETE") != 1
            or "XLTCHECK FAIL" in text):
        raise AssertionError("incomplete live translation test")
    translated.update(trace(image, g))
    return dict(image_sha256=current["image_sha256"], hex_sha256=current["hex_sha256"],
                source_disks=current["source_disks"], xip_sha256=sha(receipt),
                returning_sha256=sha(path), returning_cards_sha256=current["cards_sha256"],
                tables=result, bios=direct, translation=translated)


def qualify(images, simulator, suite, output):
    record = tables.BASE / "rom-returning.json"
    history = json.loads(record.read_text())
    catalog = returning.catalog_for(suite)
    if set(images) != set(history["runs"]):
        raise ValueError("expected all three development sets")
    output.mkdir(parents=True, exist_ok=False)
    runs = {}
    for name, image in images.items():
        runs[name] = check_set(image, simulator, suite, output / name, history["runs"][name])
        print(name, "PASS", runs[name]["translation"]["positions"], "position traces", flush=True)
    cards = {**tables.CARDS, **bios.CARDS, **CARDS}
    counts = tables.supplement(catalog, history, output, cards)
    report = dict(scope="Protected returning rerun and controlled disk checks",
                  baseline_sha256=sha(record), suite_revision=returning.SUITE,
                  simulator_sha256=sha(simulator), probe_sha256=sha(PROBE),
                  runner_sha256=sha(Path(__file__)), cards_sha256=sha(output / "cards.tsv"),
                  required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-translation.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
