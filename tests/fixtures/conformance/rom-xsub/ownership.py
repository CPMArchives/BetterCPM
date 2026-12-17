"""Reproduce mixed RSX reporting and stale page-zero failures on the D506h export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matrix
from matrix import A_DISK, capacity, ccp, sha, submit, tables

# The stale case changes only the flag from 0 to 1. D486h is a valid
# ceiling for a different PDS configuration. No hook or RSX is installed.
STALE = """        ORG 100H
        LD HL,0
        LD (0052H),HL
        LD HL,0D486H
        LD (0056H),HL
        LD A,@FLAG@
        LD (0054H),A
        JP 0
        END
"""
NORMAL = "owner D506 00"
TEST = "owner CF06 00"
ACTIVE = "owner C500 01 C506 C52F CF06"


def frames(work, commands):
    lines = [("A", cmd.encode()) for cmd in (*commands, "BYE /Y")]
    data = (work / "transcript.bin").read_bytes()
    return [out for _, _, _, out in ccp.terminal_frames(data, lines)]


def memory(data, rsx):
    text = data.decode("ascii").strip()
    title, _, block = text.partition("\r\n")
    if title != "BetterCP/M Memory Map":
        raise AssertionError("missing memory map")
    capacity.check_map(block, capacity.ROM, (192, 0, 0), 54272, rsx, 8448)


def stale(image, binary, work, base, flag):
    commands = ("B:STALE", "STAT MEM", "STAT MEM")
    script = ccp.START + "".join("line {" + cmd + "} A\n" for cmd in commands)
    script += ccp.STOP.removeprefix("line A: A\n")
    _, _, report = tables.session(image, binary, work, base, "STALE",
                                  lambda g, d: STALE.replace("@FLAG@", str(flag)), set(),
                                  script, install_drive="b")
    probe, first, second = frames(work, commands)
    if probe != b"\r" or first != second:
        raise AssertionError("stale-state result changed")
    memory(first, 128 if flag else 0)
    return report, [NORMAL] + (["owner D486 00"] if flag else [NORMAL]) * 3


def mixed(image, binary, work, base, files, *, probes=None, direct=False):
    commands = ("RSX LOAD TEST", "SVCTEST", "B:SUBMIT B:RUN42", "DIR $$$.SUB", "STAT MEM",
                "SVCTEST", "B:IN42", "STAT MEM", "SVCTEST", "RSX UNLOAD TEST", "STAT MEM",
                "B:LAST42 CONSOLE")
    script = matrix.POSITIVE.replace(ccp.START, ccp.START + "line {RSX LOAD TEST} A\nline {SVCTEST} A\n")
    script = script.replace("line {DIR $$$.SUB} A", "line {DIR $$$.SUB} A\nline {STAT MEM} A\nline {SVCTEST} A")
    script = script.replace("line {B:LAST42 CONSOLE} A", "line {STAT MEM} A\nline {SVCTEST} A\n"
                            "line {RSX UNLOAD TEST} A\nline {STAT MEM} A\nline {B:LAST42 CONSOLE} A")
    if probes:
        commands = commands[:4] + ("B:MIXED", "B:EXCESS") + commands[4:]
        script = script.replace("line {DIR $$$.SUB} A", "line {DIR $$$.SUB} A\nline {B:MIXED} A\nline {B:EXCESS} A")

    def install(g, disks):
        if probes:
            probes(disks)
        return submit.prepare(disks, "dri", files)

    _, _, report = tables.session(image, binary, work, base, "LAST42", install, {A_DISK}, script, install_drive="b")
    replies = frames(work, commands)
    if probes:
        if replies[4:6] != [b"MIXED FIT PASS\r\n\r\n(xsub active)\r",
                            b"\r\n(xsub active)\r\nFILE WILL NOT FIT\r\n\r"]:
            raise AssertionError(f"unexpected mixed COM boundary: {replies[4:6]!r}")
        del replies[4:6]
    load, before, stream, search, active, during, manual, restored, after, unload, final, console = replies
    matrix.check_positive([stream, search, manual, console], direct=direct)
    service = b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r"
    if load != b"\r" or unload != b"\r" or before != service or during != service or after != service:
        raise AssertionError("unexpected TEST service")
    if probes:
        from qualify import memory as check_owners
        check_owners(active, capacity.ROM, True, rsx=1536)
    elif active != b"\r\nSTAT MEM cannot identify the BIOS layout\r\n\r":
        raise AssertionError("unexpected active map")
    memory(restored, 1536)
    memory(final, 0)
    return report, [NORMAL] + [TEST]*4 + [ACTIVE]*(6 if probes else 5) + [TEST]*3 + [NORMAL]*3


def main(prototype, output):
    image, simulator, observed, _, files, base = matrix.inputs(prototype)
    output.mkdir(parents=True)
    record = dict(runner_sha256=sha(Path(__file__)), matrix_sha256=sha(Path(matrix.__file__)),
                  system_disk_sha256=base["source_disks"][A_DISK], image_sha256=base["image_sha256"],
                  simulator_sha256=sha(simulator), observed_sha256=sha(observed), cases={})
    for label, run, argument, outcome in (
            ("inactive", stale, 0, "No RSXs loaded, 54272 bytes"),
            ("stale", stale, 1, "Reported phantom 128-byte RSX, 54144 bytes"),
            ("mixed", mixed, files, "TEST service and XSUB work, active STAT MEM cannot identify BIOS")):
        reports = []
        for mode, binary in (("protected", simulator), ("observed", observed)):
            work = output / label / mode
            report, owners = run(image, binary, work, dict(base, simulator_sha256=sha(binary)), argument)
            reports.append(report)
        stock, watched = reports
        for key in ("initial", "final", "stack_free", "program_sha256"):
            if stock[key] != watched[key]:
                raise AssertionError(f"observer changed {label} {key}")
        trace = output / label / "observed/submit.trace"
        rows = trace.read_text().splitlines()
        vectors = {NORMAL: "F1A7 D506", TEST: "F1A7 CF06", ACTIVE: "C52F C506", "owner D486 00": "F1A7 D486"}
        if matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != [vectors[o] for o in owners]:
            raise AssertionError("unexpected owner or vector sequence")
        record["cases"][label] = dict(stock, outcome=outcome, owners=owners, trace_sha256=sha(trace),
                                       observed_transcript_sha256=watched["transcript_sha256"])
        print(label, outcome, flush=True)
    (output / "ownership.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
