#!/usr/bin/env python3
"""Compare Standard 1.4 cpmsim behavior with the remaining named CP/M 2.2 profiles."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

from build_cpmsim_compat import PAIRS, ROOT
import rom_current_only as current
import run_validation_rom_flow as flow
import run_validation_rom_protection as protection
import run_validation_rom_ret as ret
from run_validation_rom_retry import ccp, lookup, returning, sha, tables, transfers
from system_layout import CURRENT_ONLY, PAIRED_XSUB

retry = ret.retry
buffered = flow.buffered
character = buffered.character
PROBE = tables.FIXTURES / "rom-fidelity.mac"
MODES = {"R": "seq_read", "W": "seq_write", "F": "completed_write",
         "T": "random_read", "U": "random_write", "D": "delete", "N": "rename"}

# A match describes a tested proposition, never adoption of an entire
# profile. Keep the named-profile results out of the generic ledger.
MATCH = {
    "0069": "BEL and DEL retained column three, TAB, BS and wrapping checked",
    "0070": "LF reset column three to zero",
    "0071": "CR kept column three",
    "0103": "Function 1 returned Ctrl-P twice, without echo or LIST changes",
    "0104": "Function 11 read Q once and Function 1 echoed it without another BIOS read",
    "0125": "Ctrl-P omitted from LX, LIST enabled then disabled",
    "0126": "LIST received L alone during line input",
    "0127": "C1h at the terminal delivered A through the seven-bit BIOS",
    "0128": "Ctrl-R redisplay retained two columns of indentation after BS-space-BS",
    "0129": "noninitial Ctrl-C stored as 03h and echoed as ^C",
    "0246": "sequential read error, ignore and abort",
    "0283": "sequential write failure before and after transfer, ignore and abort",
    "0314": "Delete and Rename directory write failures, ignore and abort",
    "0354": "random read and write failures, ignore and abort",
}
DIFFER = {
    "0154": "E through P returned FFh without prompting, preserving D and login vector",
    "0385": "protection restarted without waiting for a response",
    "0387": "File R/O and Disk R/O without the DRI prefix",
    "0411": "Bad Sector without the DRI prefix",
    "0490": "question mark without a repeated command token",
    "0580": "DIR included the user number in the drive prefix",
}

# The terminal is byte-oriented. Sending C1 through Tcl's default UTF-8
# encoding would exercise two characters. Wait for A's echo before Ctrl-C
# so the line editor, rather than output lookahead, receives it.
SCRIPT = ccp.START.replace('WHERE FAIL', 'FIDELITY FAIL') + r'''send -s -- "D:FIDELITY\r"
expect -exact {S>}
send -- Q
expect -exact {1>}
send -- "\x10"
expect -exact {2>}
send -- "\x10"
expect -exact {P>}
send -- "\x10L"
expect -exact L
send -- "\x10X\r"
expect -exact {M>}
fconfigure $spawn_id -translation binary -encoding binary
puts -nonewline $spawn_id [binary format H* c10d]
flush $spawn_id
expect -exact {C>}
send -- A
expect -exact A
send -- "\003B\r"
expect -exact {E>}
send -s -- "AB\010\022C\r"
expect -exact [format {A0>  %cA0> } 13]
line NOMATCH A
line {DIR C:} A
''' + ccp.STOP.removeprefix("line A: A\n")

# TAB after ABC and LF, CR, BS, BS at zero, BEL and DEL respectively.
# Column one plus 256 W's should still need seven spaces to the next tab.
COLUMNS = (b"\r\nABC\n        L\r\nABC\r     R\r\nABC\x08      B\r\n\x08        Z"
           b"\r\nABC\x07     G\r\nABC\x7f     D\r\nA" + b"W" * 256 + b"       W")
CONSOLE = (COLUMNS + b"\r\nS>Q1>2>\r\nP>LX\r\r\nM>A\r\r\nC>A^CB\r\r\n"
           b"E>AB\x08 \x08#\r\n  AC\r\r\nSELECT E-P FF D LOGIN OK\r\n")
LINES = [("A", cmd) for cmd in (b"D:FIDELITY", b"NOMATCH", b"DIR C:", b"BYE /Y")]


def terminal(data):
    replies = [row[3] for row in ccp.terminal_frames(data, LINES)]
    if replies != [CONSOLE + b"\r", b"\n?\r", b"\r\nC0: AAA      TXT : BBB      TXT\r\n\r"]:
        raise AssertionError(f"unexpected console or resident result {replies!r}")


def endpoints(work, observed):
    printer = (work / "printer.txt").read_bytes()
    if printer != b"L":
        raise AssertionError(f"wrong printer stream {printer!r}")
    if not observed:
        return {}
    trace = work / "flow.trace"
    events = [line.split() for line in trace.read_text().splitlines()]
    # Compare each stream independently. Poll timing may change the order
    # between typeahead reads and echoes, but never their bytes or owners.
    reads = [(int(fn), int(byte, 16)) for fn, kind, byte in events if kind == "in"]
    keys = b"\x10L\x10X\rA\rA\x03B\rAB\x08\x12C\r"
    if reads != [(11, ord("Q")), (1, 16), (1, 16)] + [(10, b) for b in keys]:
        raise AssertionError(f"unexpected BIOS inputs {reads!r}")
    writes = bytes(int(b, 16) for _, kind, b in events if kind == "out")
    listed = [(int(fn), int(b, 16)) for fn, kind, b in events if kind == "list"]
    if writes != CONSOLE or listed != [(10, 76)]:
        raise AssertionError("incorrect BIOS console or LIST output")
    return dict(trace_sha256=sha(trace), inputs=reads, listed=listed)


def console(image, monitor, traced, base, work):
    def seed(g, disks):
        for name in ("AAA.TXT", "BBB.TXT"):
            tables.put(disks / "drivec.dsk", name, b"A" * 128)
        return PROBE.read_text()

    runs = {}
    for variant, binary in (("stock", monitor), ("observed", traced)):
        dest = work / variant
        _, _, row = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                   "FIDELITY", seed, set(), SCRIPT)
        terminal((dest / "transcript.bin").read_bytes())
        runs[variant] = dict(row, **endpoints(dest, variant == "observed"))
    for key in ("program_sha256", "initial", "final", "stack_free"):
        if runs["stock"][key] != runs["observed"][key]:
            raise AssertionError(f"observation changed {key}")
    ram = work / "ram"
    shutil.copytree(work / "stock/disks", ram / "disks")
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", ram / "disks/drivea.dsk")
    runs["ram"] = lookup.run_ram(monitor, ram, SCRIPT, terminal)
    if runs["ram"]["disks"] != {**runs["stock"]["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}:
        raise AssertionError("mismatched RAM media")
    endpoints(ram, False)
    return runs


def compare(original, suite, baseline, output):
    if not PAIRED_XSUB or not CURRENT_ONLY:
        raise ValueError("use the staged --current-only source tree")
    prior = json.loads(baseline.read_text())
    monitor = ROOT.parent / "monitor/cpmsim/cpmsim"
    build = ROOT / "build"
    images = {label: build / name for label, name in PAIRS.items()}
    fields = prior["layout"]
    if (prior["original_sha256"] != sha(original) or prior["simulator_sha256"] != sha(monitor)
            or prior["suite_revision"] != returning.SUITE or prior["required"] != prior["default"]["required"]
            or prior["required"] != {"P": 273, "PASS_CONTROLLED": 157, "-": 0, "NOT_CAPTURED": 0}
            or prior["suite_ledger_sha256"] != returning.pinned(suite, ret.exits.LEDGER)):
        raise ValueError("unexpected current-only baseline")
    audit = current.audit(suite, baseline.parent / "default/cards.tsv")
    if audit != prior["profile_audit"] or sha(baseline.parent / "default/cards.tsv") != prior["cards_sha256"]:
        raise ValueError("profile inputs or generic ledger changed")
    pending = {card: owner for owner, cards in audit["unassessed"].items() for card in cards}
    if MATCH.keys() & DIFFER.keys() or MATCH.keys() | DIFFER.keys() != pending.keys():
        raise ValueError("unmapped or duplicate profile case")
    inputs = {path: returning.pinned(suite, path) for path in (*protection.INPUTS, character.PROGRAM)}
    programs = [(suite / path).read_bytes() for path in protection.INPUTS]
    constest = (suite / character.PROGRAM).read_bytes()
    bases = {}
    for label, image in images.items():
        base = retry.inputs(image, monitor)
        ref = prior["runs"][label]["lookup"]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or ref["xip_sha256"] != sha(image / "rom/rom-xip-qualification.json")
                or ret.layout(image, build / "ccp/ccp.lst") != fields
                or prior["devices"]["runs"][label]["ram"] != base["ram"]):
            raise ValueError(f"unexpected media or layout for {label}")
        bases[label] = base
    output.mkdir(parents=True)
    for folder in ("console", "protection", "buffered"):
        (output / folder).mkdir()
    flow_cpu = lookup.observer(original, output / "console", fields, source=flow.HEADER, callback="observe_flow")
    buffer_cpu = lookup.observer(original, output / "buffered", fields, source=buffered.HEADER,
                                 callback="observe_buffer")
    addresses, = {tuple(sorted(protection.addresses(i, fields).items())) for i in images.values()}
    protect_cpu = lookup.observer(original, output / "protection", dict(addresses),
                                  source=protection.HEADER, callback="observe_protection")
    (bios, state), = {transfers.addresses(image) for image in images.values()}
    header = f"#define BIOS_ENTRY {bios}\n#define DISK_STATE {state}\n" + transfers.HEADER.read_text()
    disk_cpu = transfers.observer(original, output / "disk", header, "observe_disk", controller=retry.CONTROLLER)
    for name, binary in (("monitor", monitor), ("disk", disk_cpu)):
        guard = output / ("guard-" + name)
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)

    def exercise(label):
        image, base, work = images[label], bases[label], output / label
        result = console(image, monitor, flow_cpu, base, work / "console")
        # Re-exercise the affected generic cases against this actual image.
        result["flow"] = flow.run(image, monitor, flow_cpu, base, work / "flow")
        result["buffered"] = buffered.run(image, monitor, buffer_cpu, base, work / "buffered", constest)
        result["character"] = character.run(image, monitor, base, work / "character", constest)
        print(label, "console, generic input/output and CCP passed", flush=True)
        protected = protection.run(image, monitor, protect_cpu, base, work / "protection", programs)
        print(label, "protection and writable controls passed", flush=True)
        trials = {}
        for mode, name in MODES.items():
            for abort in (False, True):
                key = name + ("_abort" if abort else "_ignore")
                if mode == "F":
                    trials[key] = retry.post_write(image, disk_cpu, work / key, base, abort)
                else:
                    trials[key] = retry.operator(image, monitor, disk_cpu, work / key, base, mode, abort)
            print(label, name, "passed", flush=True)
        if retry.inputs(image, monitor) != base:
            raise AssertionError(f"source images changed for {label}")
        return label, dict(base, console=result, protection=protected, disk=trials)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    sources = (PROBE, retry.PROBE, flow.HEADER, flow.PROBE, buffered.HEADER, buffered.WITNESS, character.WITNESS,
               protection.HEADER, transfers.HEADER, retry.CONTROLLER, Path(__file__).resolve(),
               *(Path(m.__file__) for m in (flow, buffered, character, character.keys)),
               *(Path(m.__file__) for m in (current, retry, protection, transfers, tables, lookup, ccp, ret)))
    record = dict(scope="Standard 1.4 cpmsim D506h current-only profile comparisons. No generic ledger changes.",
                  baseline_sha256=sha(baseline), suite_revision=returning.SUITE, inputs=inputs,
                  sources={str(p.relative_to(ROOT)): sha(p) for p in sources}, profiles=pending,
                  matched=MATCH, differences=DIFFER, console_hex=CONSOLE.hex(),
                  observers=dict(console=sha(flow_cpu), buffered=sha(buffer_cpu), protection=sha(protect_cpu),
                                 disk=sha(disk_cpu)), runs=runs)
    (output / "rom-profiles.json").write_text(json.dumps(record, indent=2) + "\n")
    print(len(MATCH), "matched,", len(DIFFER), "differences", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("simulator", "suite", "baseline", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    compare(args.simulator.resolve(), args.suite.resolve(), args.baseline.resolve(), args.output.resolve())
