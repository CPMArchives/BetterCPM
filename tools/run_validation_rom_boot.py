#!/usr/bin/env python3
"""Run programmed BOOT, WBOOT and gateway repair on private protected media."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from system_layout import LAYOUT

import run_validation_rom as returning
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
import run_validation_rom_translation as translation
from run_validation_returning import sha

HEADER = Path(__file__).with_name("cpmsim_boot_trace.h")
SCRIPT = r'''set timeout 15
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
file copy disks/driveb.dsk disks/initial.dsk
send -s -- "B:\r"
expect -exact [format {B0>  %cB0> } 13]
foreach card {0465 0466 0464} {
    send -s -- "BIOSTEST /$card\r"
    expect -exact {Continue (Y/N)? }
    send -- Y
    expect -exact {Evidence saved. Transferring control now...}
    if {$card eq "0464"} {
        expect {
            -exact [format {B0>  %cB0> } 13] {exit 1}
            -exact [format {A0>  %cA0> } 13] {}
        }
        send -s -- "B:\r"
    }
    expect {
        -exact [format {A0>  %cA0> } 13] {exit 1}
        -exact [format {B0>  %cB0> } 13] {}
    }
    file copy disks/driveb.dsk disks/$card-armed.dsk
    send -s -- "BIOSTEST /$card\r"
    if {$card eq "0464"} {
        expect -exact {Did cold BOOT first resume at the CCP on drive A (Y/N)? }
        send -- Y
    }
    expect -exact {BTBOOT.DAT is retained}
    expect -exact [format {B0>  %cB0> } 13]
    file copy disks/driveb.dsk disks/$card-done.dsk
}
expect_before
send -s -- "BYE /Y\r"
expect {
 eof {}
 timeout {exit 1}
}
set result [wait]
if {[llength $result] != 4 || [lindex $result 2] != 0} {exit 1}
exit [lindex $result 3]
'''

PRIOR = transfers.RECORD.with_name("rom-transfers.json")
CARDS = {"0465": "programmed_wboot", "0466": "opcode_repair", "0464": "programmed_boot"}


def layout(image):
    rom = image / "rom"
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    manifest = json.loads((rom / "rom-image.json").read_text())
    fields = {"BIOS_ENTRY": manifest["entries"]["bios_boot"], "BDOS": manifest["entries"]["bdos"]}
    for name in ("UB_DRIVE", "UB_DMA", "ECB_CCPBASE", "ECB_TPATOP"):
        matches = [r for r in refs if f"({name})" in r["source"]]
        targets = {r["new_target"] for r in matches}
        if len(targets) != 1:
            raise ValueError(f"missing or ambiguous {name}")
        fields[name.split("_")[1]] = targets.pop()
        if name == "ECB_CCPBASE":
            ref, = matches
            jump = ref["packed_operand"] + 2
            offset = jump - manifest["base"]
            code = (rom / "rom-boot.bin").read_bytes()
            if code[offset-3:offset+1] != b"\x2a" + fields["CCPBASE"].to_bytes(2, "little") + b"\xe9":
                raise ValueError("expected SYS_RESUME to jump through the live CCP base")
            fields["RESUME_JUMP"] = jump
    return fields


def check_trace(path, fields):
    rows = []
    for line in path.read_text().splitlines():
        phase, *values = line.split()
        rows.append((phase, *[int(v, 16) for v in values]))
    # Initial cold start, then two launches per selector. Each verification
    # transient returns through the normal WBOOT path before the next prompt.
    phases = ["cold", "ccp"]
    programmed = {}
    for card in CARDS:
        programmed[len(phases) + 1] = card
        phases += ["test", "cold" if card == "0464" else "warm", "ccp", "test", "warm", "ccp"]
    if [r[0] for r in rows] != phases:
        raise AssertionError(f"unexpected boot sequence in {path}")
    bios = fields["BIOS_ENTRY"]
    handoffs = []
    for index, row in enumerate(rows):
        (phase, pc, c, drive, dma, op0, warm, io, saved, op5, gate, ccp, top, opcode, dest) = row
        if phase in ("cold", "warm") and pc != bios + (3 if phase == "warm" else 0):
            raise AssertionError(f"wrong BIOS entry at {index}: {row}")
        if index == 0:  # Power-on RAM is undefined.
            continue
        op = 0 if programmed.get(index) == "0466" else 0xC3
        if ((op0, warm, io, op5, gate, opcode, dest) !=
                (op, bios + 3, 0x95, op, top, 0xC3, fields["BDOS"]) or top != LAYOUT["TPA"]):
            raise AssertionError(f"unexpected public state at {index}: {row}")
        if phase == "ccp":
            want = 0 if phases[index-1] == "cold" else 1
            if pc != ccp or (c, drive, saved, dma) != (want, want, want, 0x80):
                raise AssertionError(f"incorrect CCP handoff at {index}: {row}")
            handoffs.append(dict(entry=f"{pc:04X}", c=c, drive=drive, page4=saved))
        elif (drive, saved) != (1, 1):
            raise AssertionError(f"lost B drive at {index}: {row}")
        elif index in programmed:
            if c != int(phase == "warm"):
                raise AssertionError(f"incorrect programmed drive at {index}: {row}")
    return dict(trace_sha256=sha(path), ccp_handoffs=handoffs, iobyte="95", dma="0080",
                wboot=f"{bios+3:04X}", bdos_gateway=f"{LAYOUT['TPA']:04X}", bdos=f"{fields['BDOS']:04X}")


def check_media(work, g, program, bios):
    disks = work / "disks"
    initial = (disks / "initial.dsk").read_bytes()
    slots = g.raw_record_map()

    def offset(record):
        track, sector = divmod(g.reserved_records + record, g.spt)
        return track * g.raw_track_bytes + slots[sector] * 128

    # On these blank media cpmcp allocated BIOSTEST contiguously from the
    # first free block. One or two directory slots precede BTBOOT.DAT.
    block = g.directory_blocks + (len(program) + g.block_bytes - 1) // g.block_bytes
    pos = next(i for i in range(offset(0), offset(0)+128, 32) if initial[i] == 0xe5)
    data = offset(block * (g.block_bytes // 128))
    expected = bytearray(initial)
    expected[pos:pos+32] = tables.extent(g, b"BTBOOT  DAT", [block], 1)
    bits = 0
    records = {}
    for card in CARDS:
        selector = int(card) - 463
        for step in ("armed", "done"):
            pending = selector
            if step == "done":
                bits |= 1 << (selector - 1)
                pending = 0
            record = (b"BTB8" + bytes([bits, pending, 1]) +
                      (bios + 3).to_bytes(2, "little") + LAYOUT["TPA"].to_bytes(2, "little")).ljust(128, b"\0")
            expected[data:data+128] = record
            disk = disks / f"{card}-{step}.dsk"
            if disk.read_bytes() != expected or tables.readback(disk, "BTBOOT.DAT") != record:
                raise AssertionError(f"unexpected continuation record or collateral writes on {disk}")
            records[disk.stem] = record[:11].hex()
    if ((disks / "driveb.dsk").read_bytes() != expected
            or tables.readback(disks / "driveb.dsk", "BIOSTEST.COM") != program):
        raise AssertionError("final B contents changed")
    return records


def run(image, simulator, work, base, program, fields):
    g, text, report = tables.session(image, simulator, work, dict(base, simulator_sha256=sha(simulator)),
                                     "BIOSTEST", lambda g, disks: program, {"driveb.dsk"}, SCRIPT, "b")
    rows = re.findall(r"^[ \t]*(\d{4})\s+(\S)\s+(\S)\s+(.+)$", text, re.M)
    if [(card, status, kind) for card, status, kind, _ in rows] != [(c, "P", "R") for c in CARDS]:
        raise AssertionError(f"incomplete or unexpected BIOSTEST results: {rows}")
    if sha(work / "disks/initial.dsk") != report["initial"]["driveb.dsk"]:
        raise AssertionError("B changed before the first selector")
    report["records"] = check_media(work, g, program, fields["BIOS_ENTRY"])
    return report


def qualify(images, simulator, suite, output):
    output.mkdir(parents=True, exist_ok=False)
    catalog = returning.catalog_for(suite)
    name = "suite/build/BIOSTEST.COM"
    program = (suite / name).read_bytes()
    if tables.digest(program) != returning.pinned(suite, name):
        raise ValueError("BIOSTEST changed")
    # Changing the resident gateway invalidates the old guest hashes. Run
    # every earlier group on these images, preserving the original receipts.
    translation.qualify(images, simulator, suite, output / "disk")
    disk_path = output / "disk/rom-translation.json"
    transfers.qualify(images, simulator, suite, output / "dma", disk_path)
    dma_path = output / "dma/rom-transfers.json"
    disk = json.loads(disk_path.read_text())
    dma = json.loads(dma_path.read_text())
    previous = json.loads(PRIOR.read_text())
    for key in ("cards_sha256", "required", "controlled_phases", "simulator_sha256"):
        if dma[key] != previous[key]:
            raise ValueError(f"transfer replay differs in {key}")
    fields = layout(images["332-focused"])
    if any(layout(img) != fields for img in images.values()):
        raise ValueError("inconsistent boot layouts")
    header = "".join(f"#define {key} {value}\n" for key, value in fields.items())
    header += f"#define TEST_SP {int.from_bytes(program[:2], 'little')}\n"
    header += f"#define TEST_OP {int.from_bytes(program[2:4], 'little')}\n"
    traced = transfers.observer(simulator, output / "observer", header + HEADER.read_text(),
                                "observe_boot")
    guard = output / "guard"
    guard.mkdir()
    returning.prove_guard_primitives(traced, guard)
    runs = {}
    for label, image in images.items():
        base = disk["runs"][label]
        work = output / label
        stock = run(image, simulator, work / "stock", base, program, fields)
        watched = run(image, traced, work / "observed", base, program, fields)
        for key in ("initial", "final", "stack_free", "records", "program_sha256"):
            if stock[key] != watched[key]:
                raise AssertionError(f"{label}: observer changed {key}")
        trace = check_trace(work / "observed/boot.trace", fields)
        runs[label] = dict(stock, **trace, observed_transcript_sha256=watched["transcript_sha256"],
                           image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"],
                           xip_sha256=base["xip_sha256"], returning_sha256=base["returning_sha256"],
                           transfer_calls=dma["runs"][label]["calls"])
        print(label, "PASS", list(CARDS), stock["stack_free"])
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    cards = {**dma["controlled_phases"], **CARDS}
    counts = tables.supplement(catalog, history, output, cards)
    report = dict(scope="Protected BOOT, WBOOT and gateway reconstruction",
                  suite_revision=returning.SUITE, baseline_sha256=sha(PRIOR),
                  disk_replay_sha256=sha(disk_path), dma_replay_sha256=sha(dma_path),
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  observer_header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)),
                  layout=fields, cards_sha256=sha(output / "cards.tsv"),
                  required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-boot-contracts.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
