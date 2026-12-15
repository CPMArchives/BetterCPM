#!/usr/bin/env python3
"""Check Standard CCP prompts, edited input and blank commands on protected cpmsim."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_boot as boot
import run_validation_rom_layers as layers
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from build_ccp import LINK_BASE
from build_z80pack_image import symbols
from run_validation_returning import sha

RECORD = layers.RECORD.with_name("rom-layers.json")
HEADER = Path(__file__).with_name("cpmsim_ccp_trace.h")
PROBE = tables.FIXTURES / "rom-where.mac"
CARDS = {"0475": "prompts", "0477": "edited", "0479": "blank"}

SCRIPT = r'''set timeout 15
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1} -exact {WHERE FAIL} {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact {A0> _ }
proc line {cmd drive} {
    send -s -- "$cmd\r"
    expect -exact "\r\n"
    expect -exact "${drive}0> _ "
}
line D: D
line WHERE D
line B: B
line DIR B
line C: C
line DIR C
line B: B
foreach blank {{} { } {  }} {
    line $blank B
    line DIR B
}
send -s -- "DIX\x08R"
expect -exact {B0> DIR_ }
after 100
line "" B
line A: A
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


def prepare(g, disks):
    for letter in "BC":
        disk = disks / f"drive{letter.lower()}.dsk"
        name = letter + "ONLY.DAT"
        data = letter.encode() * 128
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"incorrect fixture on {letter}")
    return PROBE.read_text()


def run(image, simulator, work, base):
    source = dict(base["initial"])
    source["drived.dsk"] = source["drivec.dsk"]
    baseline = dict(base, source_disks=source, simulator_sha256=sha(simulator))
    _, _, report = tables.session(image, simulator, work, baseline, "WHERE", prepare, set(), SCRIPT)
    check_terminal((work / "transcript.bin").read_bytes())
    report["command"] = "WHERE"
    return report


def offsets(image, listing):
    fields = {"CCPBASE": boot.layout(image)["CCPBASE"]}
    refs = json.loads((image / "rom/rom-references.json").read_text())["references"]
    for name in ("DRIVE", "USERNO"):
        target, = {r["new_target"] for r in refs if f"(UB_{name})" in r["source"]}
        fields[name] = target
    labels = symbols(listing)
    for key in ("CCP_READLN", "CCP_EDFIN", "CCP_DISPATCH", "CCP_COUNT", "CCP_DATA",
                "V_COMMAND", "CCP_NAVIGATE", "CCP_CORE", "CPX_DISPATCH", "CCP_LOAD", "CCP_LOOP"):
        fields[key] = labels[key] - LINK_BASE
    # After the Function 6 poll, empty check and parity mask, CP 13 sees
    # each accepted key exactly once, including backspace and the final CR.
    fields["EDIT_KEY"] = labels["CCP_EDGET"] - LINK_BASE + 12
    return fields


# Expected drive at acquisition and keys before Enter. An independent
# directory on each of B and C makes a stale drive observable.
EDIT = b"DIX\x08R"
LINES = (("A", b"D:"), ("D", b"WHERE"), ("D", b"B:"), ("B", b"DIR"),
         ("B", b"C:"), ("C", b"DIR"), ("C", b"B:"),
         ("B", b""), ("B", b"DIR"), ("B", b" "), ("B", b"DIR"),
         ("B", b"  "), ("B", b"DIR"), ("B", EDIT), ("B", b"A:"), ("A", b"BYE /Y"))


def check_terminal(data):
    # Separate real prompts after LF from the editor's CR-only redraws.
    frames = re.split(rb"\n([A-P]0)> \r\1> _ ", data)
    if len(frames) != 1 + 2 * len(LINES) or b"Booting..." not in frames[0]:
        raise AssertionError("missing or extra prompts")
    for (drive, keys), prompt, frame in zip(LINES, frames[1::2], frames[2::2]):
        if prompt != (drive + "0").encode():
            raise AssertionError(f"wrong prompt {prompt!r} for {keys!r}")
        before, crlf, output = frame.partition(b"\r\n")
        if not crlf or b"\n" in before:
            raise AssertionError(f"missing command termination for {keys!r}")
        command = b"DIR" if keys == EDIT else keys
        # No diagnostic or command output may be hidden by a redraw.
        redraws = before.split(b"\r")
        prefix = prompt + b"> "
        if redraws[0] != b"" or redraws[-1] != prefix + command + b" ":
            raise AssertionError(f"wrong final edit for {keys!r}")
        text = b""
        expected = [b"", prefix]
        for key in keys:
            old = text
            text = text[:-1] if key == 8 else text + bytes([key])
            expected.extend([prefix + text + b"_ " + b" " * (len(old) > len(text)),
                             prefix + text])
        expected.append(prefix + command + b" ")
        if redraws != expected:
            raise AssertionError(f"unexpected output during editing of {keys!r}")
        if command == b"BYE /Y":
            if not output.startswith(b"\r\r\nSystem halted"):
                raise AssertionError("unexpected shutdown")
            continue
        expected_output = b"\r"
        if command == b"WHERE":
            expected_output = b"<DEFAULT D0>\r\n\r"
        elif command == b"DIR":
            expected_output = f"\r\n{drive}0: {drive}ONLY    DAT\r\n\r".encode()
        if output != expected_output:
            raise AssertionError(f"unexpected result of {keys!r}: {output!r}")


def check_trace(path):
    events = path.read_text().splitlines()
    expected = []
    for drive, keys in LINES:
        expected.append(f"read {drive} 0")
        expected.extend(f"key {key:02X}" for key in keys + b"\r")
        command = b"DIR" if keys == EDIT else keys
        counted = str(len(command)) + "".join(f" {byte:02X}" for byte in command)
        expected.extend(["finish " + counted, "dispatch " + counted])
        if command.strip(b" "):
            expected.extend(["verb", "navigate"])
            if not command.endswith(b":"):
                expected.extend(["core", "cpx"])
        expected.append("load" if command in (b"WHERE", b"BYE /Y") else "loop")
    if events != expected:
        for i, (actual, want) in enumerate(zip(events, expected)):
            if actual != want:
                raise AssertionError(f"CCP event {i}: expected {want!r}, saw {actual!r}")
        raise AssertionError(f"expected {len(expected)} CCP events, saw {len(events)}")
    return dict(trace_sha256=sha(path), prompts=[drive + "0>" for drive, _ in LINES],
                edited=dict(keys_hex=(EDIT + b"\r").hex(), count=3, command="DIR"),
                blank=dict(space_counts=[0, 1, 2], following_command="DIR"))


def qualify(images, simulator, suite, output, listing):
    prior = json.loads(RECORD.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    catalog = returning.catalog_for(suite)
    if (set(images) != set(prior["runs"]) or prior["simulator_sha256"] != sha(simulator)
            or prior["suite_revision"] != returning.SUITE or prior["baseline_sha256"] != sha(layers.RECORD)):
        raise ValueError("expected the protected reader campaign inputs")
    cards = {**json.loads(layers.RECORD.read_text())["controlled_phases"], **layers.CARDS}
    output.mkdir(parents=True, exist_ok=False)
    previous = output / "previous"
    previous.mkdir()
    if (cards != prior["controlled_phases"]
            or tables.supplement(catalog, history, previous, cards) != prior["required"]
            or sha(previous / "cards.tsv") != prior["cards_sha256"]):
        raise ValueError("previous ledger mismatch")

    fields = offsets(images["332-focused"], listing)
    for image in images.values():
        manifest, _ = returning.verified_boot(image)
        if (offsets(image, listing) != fields
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError("inconsistent CCP or ROM layout")
    header = "".join(f"#define {key} {value}\n" for key, value in fields.items())
    traced = transfers.observer(simulator, output / "observer", header + HEADER.read_text(),
                                "observe_ccp")
    (traced.parent / "srctools").symlink_to(simulator.parent / "srctools")
    for label, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{label}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)
    runs = {}
    for label, image in images.items():
        base = prior["runs"][label]
        work = output / label
        stock = run(image, simulator, work / "stock", base)
        watched = run(image, traced, work / "observed", base)
        for key in ("initial", "final", "program_sha256", "stack_free"):
            if stock[key] != watched[key]:
                raise AssertionError(f"{label}: observer changed {key}")
        trace = check_trace(work / "observed/ccp.trace")
        runs[label] = dict(stock, **trace, observed_transcript_sha256=watched["transcript_sha256"],
                           image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])
        print(label, "PASS", list(CARDS), stock["stack_free"])

    cards.update(CARDS)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=CARDS)
    report = dict(scope="Protected CCP prompts, edited input and blank commands",
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  observer_header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)),
                  probe_sha256=sha(PROBE), cards_sha256=sha(output / "cards.tsv"),
                  listing_sha256=sha(listing), layout=fields,
                  required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-ccp-input.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "output", "ccp-listing"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve(),
            args.ccp_listing.resolve())
