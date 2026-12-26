#!/usr/bin/env python3
"""Check Standard CCP input and command recognition on protected cpmsim."""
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

MARKER = tables.FIXTURES / "ccpmark.mac"
COMMAND_CARDS = {"0480": "tab", "0481": "case", "0482": "builtins",
                 "0483": "exact", "0484": "precedence"}

START = r'''set timeout 15
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1} -exact {WHERE FAIL} {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
proc line {cmd drive {user 0}} {
    send -s -- "$cmd\r"
    expect -exact "\r\n"
    expect -exact "${drive}${user}>  [format %c 13]${drive}${user}> "
}
'''
STOP = r'''line A: A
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
SCRIPT = START + r'''line D: D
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
''' + STOP


def prepare(g, disks):
    for letter in "BC":
        disk = disks / f"drive{letter.lower()}.dsk"
        name = letter + "ONLY.DAT"
        data = letter.encode() * 128
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"incorrect fixture on {letter}")
    return PROBE.read_text()


BUILTINS = ("DIR", "ERA", "REN", "TYPE", "SAVE", "USER")
NEAR = ("DI", "DIRX")
MIXED = b"nAmE mIxEd aZz-09"
LISTING = (b"\r\nB0: DIR      COM : ERA      COM : REN      COM : TYPE     COM\r\n"
           b"B0: SAVE     COM : USER     COM : DI       COM : DIRX     COM\r\n"
           b"B0: ONE      TXT : NAME     COM\r\n\r")


def marker(name, tail=""):
    return f"MARK {name} DU B/00 TAIL[{tail}]\r\n\r".encode()


# Each row specifies the exact bytes sent before CR, the observed dispatch
# route and the expected response. Drive prefixes exercise the same COM
# files that must lose to their unqualified built-in names.
COMMANDS = {
    b"\tDIR": ("load", b"\n?\r"),
    b"dir": ("handled", LISTING),
    b"NAME\tMIXED": ("load", b"\n?\r"),
    b"NAME MIXED": ("load", marker("NAME", " MIXED")),
    MIXED: ("load", marker("NAME", " MIXED AZZ-09")),
    b"DIR ONE.TXT": ("handled", b"\r\nB0: ONE      TXT\r\n\r"),
    b"ERA MISSING.TXT": ("handled", b"\r\nNO FILE\r\n\r"),
    b"REN NEW=MISSING": ("handled", b"\r\nNO FILE\r\n\r"),
    b"TYPE ONE.TXT": ("handled", b"FIRST\r\nLAST\r\n\r"),
    b"SAVE X BAD.DAT": ("save", b"\r\n? SAVE pages filename\r\n\r"),
    b"USER 0": ("handled", b"\r"),
    **{name.encode(): ("load", marker(name)) for name in NEAR},
    b"DIRECTORY": ("load", b"\n?\r"),
    **{("B:" + name).encode(): ("load", marker(name)) for name in BUILTINS},
}
COMMAND_LINES = (("A", b"B:"), *(("B", keys) for keys in COMMANDS),
                 ("B", b"A:"), ("A", b"BYE /Y"))
COMMAND_SCRIPT = START + "line B: B\n" + "".join(
    f"line [binary format H* {keys.hex()}] B\n" for keys in COMMANDS) + STOP


def prepare_commands(g, disks):
    disk = disks / "driveb.dsk"
    work = disks.parent
    template = MARKER.read_text()
    for name in BUILTINS + NEAR:
        file = name + ".COM"
        program = tables.assemble(Path.home() / "bin/z80asm", template.replace("@ID@", name),
                                  work / file, work / (name + ".lst"), 0x100)
        tables.put(disk, file, program)
        if tables.readback(disk, file) != program:
            raise AssertionError(f"incorrect marker {name}")
    text = b"FIRST\r\nLAST\r\n\x1a"
    tables.put(disk, "ONE.TXT", text)
    if tables.readback(disk, "ONE.TXT") != text:
        raise AssertionError("incorrect TYPE fixture")
    return template.replace("@ID@", "NAME")


def run(image, simulator, work, base, commands=False):
    source = dict(base["initial"])
    source["drived.dsk"] = source["drivec.dsk"]
    baseline = dict(base, source_disks=source, simulator_sha256=sha(simulator))
    if commands:
        _, _, report = tables.session(image, simulator, work, baseline, "NAME", prepare_commands,
                                      set(), COMMAND_SCRIPT, install_drive="b")
    else:
        _, _, report = tables.session(image, simulator, work, baseline, "WHERE", prepare, set(), SCRIPT)
    check_terminal((work / "transcript.bin").read_bytes(), commands)
    report["command"] = "NAME" if commands else "WHERE"
    return report


def offsets(image, listing):
    fields = {"CCPBASE": boot.layout(image)["CCPBASE"]}
    refs = json.loads((image / "rom/rom-references.json").read_text())["references"]
    for name in ("DRIVE", "USERNO"):
        target, = {r["new_target"] for r in refs if f"(UB_{name})" in r["source"]}
        fields[name] = target
    labels = symbols(listing)
    for key in ("CCP_READLN", "CCP_EDFIN", "CCP_DISPATCH", "CCP_COUNT", "CCP_DATA",
                "V_COMMAND", "CCP_NAVIGATE", "CCP_CORE", "CPX_DISPATCH", "CCP_LOAD", "CCP_LOOP",
                "CCP_SAVE", "CPX_RETURN"):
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


def terminal_frames(data, lines):
    # Separate real prompts after LF from the editor's CR-only redraws.
    frames = re.split(rb"\n([A-P][0-9]{1,2})> \r\1>  \r\1> ", data)
    if len(frames) != 1 + 2 * len(lines) or b"Booting..." not in frames[0]:
        raise AssertionError("missing or extra prompts")
    for (drive, keys), prompt, frame in zip(lines, frames[1::2], frames[2::2]):
        if prompt != (drive + "0" if len(drive) == 1 else drive).encode():
            raise AssertionError(f"wrong prompt {prompt!r} for {keys!r}")
        before, crlf, output = frame.partition(b"\r\n")
        if not crlf or b"\n" in before:
            raise AssertionError(f"missing command termination for {keys!r}")
        command = b"DIR" if keys == EDIT else keys
        # No diagnostic or command output may be hidden by a redraw.
        redraws = before.split(b"\r")
        prefix = prompt + b"> "
        if redraws[0] != b"" or redraws[-1] != (prefix + command).expandtabs() + b" ":
            raise AssertionError(f"wrong final edit for {keys!r}")
        text = b""
        expected = [b"", prefix]
        for key in keys:
            old = text
            text = text[:-1] if key == 8 else text + bytes([key])
            shown = (prefix + text).expandtabs()
            expected.extend([shown + b"_ " + b" " * (len(old) > len(text)), shown])
        expected.append((prefix + command).expandtabs() + b" ")
        if redraws != expected:
            raise AssertionError(f"unexpected output during editing of {keys!r}")
        if command == b"BYE /Y":
            if not output.startswith(b"\r\r\nSystem halted"):
                raise AssertionError("unexpected shutdown")
            continue
        yield drive, keys, command, output


def check_terminal(data, commands=False):
    lines = COMMAND_LINES if commands else LINES
    for drive, keys, command, output in terminal_frames(data, lines):
        expected_output = b"\r"
        if commands and command in COMMANDS:
            expected_output = COMMANDS[command][1]
        elif command == b"WHERE":
            expected_output = b"<DEFAULT D0>\r\n\r"
        elif command == b"DIR":
            expected_output = f"\r\n{drive}0: {drive}ONLY    DAT\r\n\r".encode()
        if output != expected_output:
            raise AssertionError(f"unexpected result of {keys!r}: {output!r}")


def counted(data):
    return str(len(data)) + "".join(f" {byte:02X}" for byte in data)


def check_trace(path, commands=False):
    events = path.read_text().splitlines()
    expected = []
    lines = COMMAND_LINES if commands else LINES
    for drive, keys in lines:
        expected.append(f"read {drive} 0")
        expected.extend(f"key {key:02X}" for key in keys + b"\r")
        command = b"DIR" if keys == EDIT else keys
        expected.extend(["finish " + counted(command), "dispatch " + counted(command)])
        if command.strip(b" "):
            expected.extend(["verb " + counted(command.upper()), "navigate"])
            if not command.endswith(b":"):
                if commands and command in COMMANDS:
                    route = COMMANDS[command][0]
                else:
                    route = "handled" if command == b"DIR" else "load"
                expected.append("core")
                if route != "save":
                    expected.append("cpx")
                expected.append(route)
                if route == "load":
                    continue
        expected.append("loop")
    if events != expected:
        for i, (actual, want) in enumerate(zip(events, expected)):
            if actual != want:
                raise AssertionError(f"CCP event {i}: expected {want!r}, saw {actual!r}")
        raise AssertionError(f"expected {len(expected)} CCP events, saw {len(events)}")
    if commands:
        return dict(trace_sha256=sha(path),
                    tab=dict(rejected_hex=[keys.hex() for keys in COMMANDS if b"\t" in keys],
                             accepted="NAME MIXED"),
                    case=dict(typed=MIXED.decode(), normalized=MIXED.upper().decode(),
                              tail=" MIXED AZZ-09"),
                    builtins={name: "core" if name == "SAVE" else "CPX" for name in BUILTINS},
                    exact=dict(markers=list(NEAR), rejected="DIRECTORY"),
                    precedence=["B:" + name for name in BUILTINS])
    return dict(trace_sha256=sha(path), prompts=[drive + "0>" for drive, _ in LINES],
                edited=dict(keys_hex=(EDIT + b"\r").hex(), count=3, command="DIR"),
                blank=dict(space_counts=[0, 1, 2], following_command="DIR"))


def check_pair(image, simulator, traced, work, base, commands=False):
    stock = run(image, simulator, work / "stock", base, commands)
    watched = run(image, traced, work / "observed", base, commands)
    for key in ("initial", "final", "program_sha256", "stack_free"):
        if stock[key] != watched[key]:
            raise AssertionError(f"{work}: observer changed {key}")
    trace = check_trace(work / "observed/ccp.trace", commands)
    return dict(stock, **trace, observed_transcript_sha256=watched["transcript_sha256"])


def qualify(images, simulator, suite, output, listing, commands=False):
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
    ccp_cards = dict(CARDS)
    if commands:
        ccp_cards.update(COMMAND_CARDS)
    for label, image in images.items():
        base = prior["runs"][label]
        work = output / label
        runs[label] = dict(check_pair(image, simulator, traced, work, base),
                           image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])
        if commands:
            runs[label]["commands"] = check_pair(image, simulator, traced, work / "commands",
                                                 base, commands=True)
        print(label, "PASS", list(ccp_cards), runs[label]["stack_free"])

    cards.update(ccp_cards)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=ccp_cards)
    scope = "Protected CCP prompts, edited input and blank commands"
    report = dict(scope=scope,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  observer_header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)),
                  probe_sha256=sha(PROBE), cards_sha256=sha(output / "cards.tsv"),
                  listing_sha256=sha(listing), layout=fields,
                  required=counts, controlled_phases=cards, runs=runs)
    if commands:
        report["scope"] += ", token recognition and command precedence"
        report["marker_sha256"] = sha(MARKER)
    filename = "rom-ccp-commands.json" if commands else "rom-ccp-input.json"
    (output / filename).write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "output", "ccp-listing"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--commands", action="store_true",
                        help="also run the command recognition cases 0480 through 0484")
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve(),
            args.ccp_listing.resolve(), args.commands)
