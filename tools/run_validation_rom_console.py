#!/usr/bin/env python3
"""Qualify direct console and logical output vectors on protected cpmsim."""
from __future__ import annotations

import argparse
import json
from collections import namedtuple
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_boot as boot
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from run_validation_returning import sha

RECORD = boot.PRIOR.with_name("rom-boot-contracts.json")
HEADER = Path(__file__).with_name("cpmsim_console_trace.h")
PROBE = tables.FIXTURES / "rom-console.mac"
CARDS = {"0468": "status", "0469": "input", "0470": "output"}

SCRIPT = r'''set timeout 15
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1} -exact {CHARIO FAIL} {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
send -s -- "D:CHARIO\r"
expect -exact {<KEY>}
send -- K
expect -exact {<CONTROL>}
after 100
send -- "\x10"
expect -exact {<PARITY>}
after 100
fconfigure $spawn_id -translation binary -encoding binary
puts -nonewline $spawn_id [binary format H* cb]
flush $spawn_id
expect -exact {CHARIO COMPLETE}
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


def run(image, simulator, work, base):
    # The boot runner installed BIOSTEST on B. Its untouched C is the
    # same blank format as B, also independently checked by session().
    source = dict(base["initial"])
    source["driveb.dsk"] = source["drivec.dsk"]
    baseline = dict(base, source_disks=source, simulator_sha256=sha(simulator))
    _, _, report = tables.session(image, simulator, work, baseline, "CHARIO",
                                     lambda g, disks: PROBE.read_text(), set(), SCRIPT)
    terminal = (work / "transcript.bin").read_bytes()
    printer = (work / "printer.txt").read_bytes()
    check_output(terminal, printer)
    report["printer_hex"] = printer.hex()
    report["terminal_hex"] = terminal.split(b"<OUTPUT>")[1].split(b"<END>")[0].hex()
    return report


def check_output(terminal, printer):
    # Preserve literal controls and reject any echo between input prompts.
    frame = b"<KEY><CONTROL><PARITY><OUTPUT>O\x07\tP\x1bL\x0c<END> CHARIO COMPLETE"
    if (frame not in terminal or printer != b"L\x0c" or b"CHARIO FAIL" in terminal
            or any(terminal.count(m) != 1 for m in (b"<KEY>", b"<OUTPUT>", b"CHARIO COMPLETE"))):
        raise AssertionError("unexpected console echo, formatting or device output")


Call = namedtuple("Call", "vector route c a empty ready raw port out")


def check_trace(path):
    # Offsets from BOOT, IOBYTE, entry C, return A, empty/ready hardware
    # polls, unmasked input byte, output port and byte. -1 denotes no I/O.
    calls = [Call(*map(int, line.split())) for line in path.read_text().splitlines()]
    index = 0

    def take():
        nonlocal index
        if index == len(calls):
            raise AssertionError("missing console call")
        index += 1
        return calls[index-1]

    def status(ready):
        call = take()
        if call != Call(6, 0x95, call.c, 255 * ready, 1 - ready, ready, -1, -1, -1):
            raise AssertionError(f"unexpected CONST: {call}")

    status(0)
    # The number of empty polls between the prompt and host input varies.
    while index < len(calls) and calls[index].vector == 6 and calls[index].a == 0:
        status(0)
    empty_polls = index
    status(1)
    status(1)
    inputs = []
    # K is already queued. Both delayed reads must see an empty port first.
    for raw, expected, delayed in ((0x4b, 0x4b, False), (0x10, 0x10, True), (0xcb, 0x4b, True)):
        call = take()
        if (call != Call(9, 0x95, call.c, expected, call.empty, 1, raw, -1, -1)
                or call.empty < 0 or (call.empty > 0) != delayed):
            raise AssertionError(f"unexpected CONIN or missing wait: {call}")
        inputs.append(dict(raw=raw, returned=call.a, empty_polls=call.empty))
        status(0)

    outputs = []
    for vector, route, port, data in ((12, 0x95, 1, b"O\x07\t"), (15, 0x95, 3, b"L\x0c"),
                                      (18, 0x85, 1, b"P\x1b"), (15, 0x55, 1, b"L\x0c")):
        for byte in data:
            call = take()
            if call != Call(vector, route, byte, call.a, 0, 0, -1, port, byte):
                raise AssertionError(f"wrong output vector, routing or byte: {call}")
        outputs.append(dict(vector=vector, iobyte=f"{route:02X}", port=port, data_hex=data.hex()))
    status(0)
    if index != len(calls):
        raise AssertionError("extra console calls")
    return dict(trace_sha256=sha(path), status=dict(initial_empty_polls=empty_polls,
                ready_before_read=2, empty_after_each_read=True), input=inputs, output=outputs)


def qualify(images, simulator, suite, output, record=RECORD):
    prior = json.loads(record.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    catalog = returning.catalog_for(suite)
    if (set(images) != set(prior["runs"]) or prior["simulator_sha256"] != sha(simulator)
            or prior["suite_revision"] != returning.SUITE or prior["baseline_sha256"] != sha(boot.PRIOR)):
        raise ValueError("expected the protected boot campaign inputs")
    cards = {**json.loads(boot.PRIOR.read_text())["controlled_phases"], **boot.CARDS}
    output.mkdir(parents=True, exist_ok=False)
    previous = output / "previous"
    previous.mkdir()
    if (cards != prior["controlled_phases"]
            or tables.supplement(catalog, history, previous, cards) != prior["required"]
            or sha(previous / "cards.tsv") != prior["cards_sha256"]):
        raise ValueError("previous ledger mismatch")

    entry = prior["layout"]["BIOS_ENTRY"]
    header = f"#define BIOS_ENTRY {entry}\n" + HEADER.read_text()
    traced = transfers.observer(simulator, output / "observer", header, "observe_console")
    # Use the qualification build's own cpmrecv for both simulator builds.
    receiver = simulator.parent / "srctools/cpmrecv"
    manifest = json.loads((simulator.parents[2] / "environment.json").read_text())
    if sha(receiver) != manifest["executables"]["cpmsim/srctools/cpmrecv"]:
        raise ValueError("changed qualification receiver")
    (traced.parent / "srctools").symlink_to(receiver.parent)
    for label, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{label}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)

    runs = {}
    for label, image in images.items():
        base = prior["runs"][label]
        if (boot.layout(image) != prior["layout"] or
                sha(image / "rom/rom-xip-qualification.json") != base["xip_sha256"]):
            raise ValueError(f"{label}: boot layout or protected execution receipt changed")
        work = output / label
        stock = run(image, simulator, work / "stock", base)
        watched = run(image, traced, work / "observed", base)
        for key in ("initial", "final", "program_sha256", "stack_free", "printer_hex", "terminal_hex"):
            if stock[key] != watched[key]:
                raise AssertionError(f"{label}: observer changed {key}")
        trace = check_trace(work / "observed/console.trace")
        runs[label] = dict(stock, **trace, observed_transcript_sha256=watched["transcript_sha256"],
                           image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])
        print(label, "PASS", list(CARDS), stock["stack_free"])

    cards.update(CARDS)
    counts = tables.supplement(catalog, history, output, cards)
    report = dict(scope="Protected BIOS console status, input and logical output",
                  baseline_sha256=sha(record), suite_revision=returning.SUITE, bios_entry=entry,
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  observer_header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)),
                  probe_sha256=sha(PROBE), cards_sha256=sha(output / "cards.tsv"),
                  required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-console.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
