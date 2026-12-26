#!/usr/bin/env python3
"""Check READER and direct BIOS versus BDOS character handling on protected cpmsim."""
from __future__ import annotations

import argparse
import json
from collections import namedtuple
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_boot as boot
import run_validation_rom_console as console
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from run_validation_returning import sha
from test_bios import Z80

RECORD = console.RECORD.with_name("rom-console.json")
HEADER = Path(__file__).with_name("cpmsim_layers_trace.h")
PROBE = tables.FIXTURES / "rom-layers.mac"
CARDS = {"0471": "reader", "0473": "layers"}
SCRIPT = r'''set timeout 20
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1} -exact {LAYERS FAIL} {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
if {@PRIVATE@} {
    if {[file type reader.fifo] ne "fifo"} {exit 1}
    set reader [open reader.fifo wb]
    fconfigure $reader -translation binary -encoding binary
    for {set i 0} {$i < 256} {incr i} {
        puts -nonewline $reader [binary format c $i]
    }
    close $reader
    send -s -- "D:LAYERS PTR\r"
} else {
    send -s -- "D:LAYERS\r"
}
expect -exact {<READ>}
fconfigure $spawn_id -translation binary -encoding binary
puts -nonewline $spawn_id [binary format H* 52d2]
flush $spawn_id
expect -exact {<QUEUE>}
send -- Q
expect -exact {!}
send -- "\x10"
expect -exact {<COOK>}
send -- "\x10\x10Z"
expect -exact {LAYERS COMPLETE}
expect -exact [format {A0>  %cA0> } 13]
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


def run(image, simulator, work, base, private=False):
    source = dict(base["initial"])
    source["drived.dsk"] = source["drivec.dsk"]
    baseline = dict(base, source_disks=source, simulator_sha256=sha(simulator))
    _, _, report = tables.session(image, simulator, work, baseline, "LAYERS",
                                  lambda g, disks: PROBE.read_text(), set(),
                                  SCRIPT.replace("@PRIVATE@", str(int(private))))
    check_terminal((work / "transcript.bin").read_bytes())
    if (work / "printer.txt").exists():
        raise AssertionError("unexpected printer echo")
    report["command"] += " PTR" if private else ""
    return report


def check_terminal(data):
    # Direct output sends a literal TAB at column one. Function 2 then
    # fills through column eight. Only the two cooked reads should echo.
    frame = b"<READ><TAB>\rA\t       <QUEUE>!Q<COOK>Z<END> LAYERS COMPLETE"
    if frame not in data or data.count(b"<READ>") != 1 or b"LAYERS FAIL" in data:
        raise AssertionError("unexpected terminal output, formatting or echo")


def addresses(image):
    refs = json.loads((image / "rom/rom-references.json").read_text())["references"]
    fields = {"BIOS_ENTRY": boot.layout(image)["BIOS_ENTRY"]}
    for name in ("DMA", "COLUMN", "PENDING", "PENDCH"):
        targets = {r["new_target"] for r in refs if f"(UB_{name})" in r["source"]}
        if len(targets) != 1:
            raise ValueError(f"missing or ambiguous UB_{name}")
        fields[name + "_ADDR"] = targets.pop()
    return fields


def observer(simulator, work, fields):
    header = "".join(f"#define {key} {value}\n" for key, value in fields.items())
    traced = transfers.observer(simulator, work, header + HEADER.read_text(),
                                "observe_layers", private_reader=True)
    (traced.parent / "srctools").symlink_to(simulator.parent / "srctools")
    return traced


def check_list(image):
    """Exercise the shortened LIST dispatch on every IOBYTE in the emitted ROM."""
    rom = image / "rom"
    manifest, _ = returning.verified_boot(image)
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    init, = {r["new_target"] for r in refs if r["source"].strip() == "CALL MC_BASE"}
    cpu = Z80(b"")
    cpu.sp = 0x8000
    payload = (rom / "rom-boot.bin").read_bytes()
    cpu.mem[manifest["base"]:] = payload
    cpu.run(init)
    writes = []
    cpu.port_write = lambda port, value: writes.append((port & 255, value))
    count = 0
    for route in range(256):
        port = (1, 1, 3, None)[route >> 6]
        for byte in (ord("L"), 12):
            writes.clear()
            cpu.mem[3] = route
            cpu.c = byte
            cpu.run(manifest["bios_boot"] + 15)
            if writes != ([(port, byte)] if port else []):
                raise AssertionError(f"wrong LIST routing at IOBYTE {route:02X}: {writes}")
            count += 1
    if cpu.mem[manifest["base"]:] != payload:
        raise AssertionError("LIST trace changed ROM")
    return count


Call = namedtuple("Call", "phase vector route c a column pending ch port raw")


def check_trace(path):
    calls = [Call(*map(int, line.split())) for line in path.read_text().splitlines()]
    if (sorted({c.phase for c in calls}) != [1, 2, 3, 4]
            or [c.phase for c in calls] != sorted(c.phase for c in calls)
            or any(c.vector not in (6, 9, 12, 21) for c in calls)):
        raise AssertionError("unexpected BIOS phases or vectors")
    reader = [(c.phase, c.route, c.port, c.raw, c.a) for c in calls if c.vector == 21]
    expected = [(1, 0x95, 5, i, i & 127) for i in range(256)]
    expected += [(1, 0x95, 5, 26, 26), (1, 0x91, 1, 82, 82), (1, 0x91, 1, 210, 82),
                 (1, 0x99, -1, -1, 26), (1, 0x9d, -1, -1, 26)]
    if reader != expected:
        raise AssertionError("wrong READER port, byte, parity mask or EOF")
    if any(c.route != 0x95 for c in calls if c.phase != 1):
        raise AssertionError("reader assignment leaked into the BDOS checks")

    tabs = [(c.c, c.column) for c in calls if c.phase == 2 and c.vector == 12]
    if tabs != [(13, 0), (65, 0), (9, 1)] + [(32, i) for i in range(1, 8)]:
        raise AssertionError(f"unexpected raw or cooked TAB: {tabs}")
    # Q is cached by BDOS output lookahead. The direct status and input
    # calls see the terminal while Function 1 still owns the pending Q.
    queued = [(c.vector, c.c if c.vector == 12 else c.a, c.ch)
              for c in calls if c.pending]
    if (queued != [(12, 33, 81), (6, 0, 81), (9, 16, 81)]
            or any(c.phase != 3 or c.pending != 255 for c in calls if c.pending)):
        raise AssertionError(f"unexpected pending-input state: {queued}")
    if [(c.phase, c.a) for c in calls if c.vector == 9] != [
            (3, 81), (3, 16), (4, 16), (4, 16), (4, 90)]:
        raise AssertionError("unexpected direct or cooked input sequence")
    if bytes(c.c for c in calls if c.phase >= 3 and c.vector == 12) != b"<QUEUE>!Q<COOK>Z":
        raise AssertionError("wrong echo or extra logical output")
    return dict(trace_sha256=sha(path),
                reader=dict(ptr_bytes=256, ptr_eof=26, tty=[[82, 82], [210, 82]],
                            unassigned_eof={"99": 26, "9D": 26}),
                layers=dict(tab_and_column=tabs, pending=queued, dma="4000",
                            sentinel_bytes_per_buffer=128))


def qualify(images, simulator, suite, output, boot_record):
    # The port fix changed the guest. Bind to a fresh boot replay, then
    # rerun 0468-0470 on its images before extending the previous ledger.
    previous = json.loads(RECORD.read_text())
    output.mkdir(parents=True, exist_ok=False)
    console.qualify(images, simulator, suite, output / "console", boot_record)
    path = output / "console/rom-console.json"
    current = json.loads(path.read_text())
    for key in ("required", "controlled_phases", "suite_revision", "cards_sha256", "simulator_sha256"):
        if current[key] != previous[key]:
            raise ValueError(f"console replay differs in {key}")

    fields = addresses(images["332-focused"])
    if any(addresses(image) != fields for image in images.values()):
        raise ValueError("inconsistent BIOS or BDOS layout")
    traced = observer(simulator, output / "observer", fields)
    guard = output / "guard"
    guard.mkdir()
    returning.prove_guard_primitives(traced, guard)
    runs = {}
    for label, image in images.items():
        base = current["runs"][label]
        work = output / label
        stock = run(image, simulator, work / "stock", base)
        watched = run(image, traced, work / "observed", base, private=True)
        for key in ("program_sha256", "initial", "final", "stack_free"):
            if stock[key] != watched[key]:
                raise AssertionError(f"{label}: observer changed {key}")
        trace = check_trace(work / "observed/layers.trace")
        runs[label] = dict(stock, **trace, list_cases=check_list(image),
                           observed_command=watched["command"],
                           observed_transcript_sha256=watched["transcript_sha256"],
                           image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])
        print(label, "PASS", list(CARDS), stock["stack_free"])

    cards = {**current["controlled_phases"], **CARDS}
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    counts = tables.supplement(returning.catalog_for(suite), history, output, cards)
    report = dict(scope="Protected READER and direct BIOS character call layering",
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  boot_replay_sha256=sha(boot_record), console_replay_sha256=sha(path),
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  private_fifo_io_sha256=sha(output / "observer/cpmsim/srcsim/simio.c"),
                  observer_header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)),
                  probe_sha256=sha(PROBE), cards_sha256=sha(output / "cards.tsv"),
                  layout=fields, required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-layers.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "output", "boot-record"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve(),
            args.boot_record.resolve())
