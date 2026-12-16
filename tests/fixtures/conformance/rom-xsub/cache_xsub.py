"""Reject TEST removal inside a DRI XSUB batch on the private cpmsim --restore image."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cache_return as direct
import chain
import chain_control as control
import chain_remove as remove
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, sha, submit, tables

# Run the probe before the submitted input consumer. Only retry after
# the empty queue and manual input have released the hook.
QUEUE = submit.commands("dri")
QUEUE.insert(QUEUE.index("B:IN42"), "B:REJECT")
BATCH = [("B:SUBMIT B:RUN42", "rejected", "rejected-b"),
         ("DIR $$$.SUB",), ("SVCTEST",), ("B:PROVE",), ("STAT MEM",)]
AFTER = [("SVCTEST",), ("B:PROVE",), ("STAT MEM", "checked"),
         ("B:RESTORE", "restored"), ("RSX UNLOAD TEST", "hello"), ("B:ABSENT",),
         ("B:PROVE",), ("STAT MEM",), ("RSX UNLOAD HELLO",), ("STAT MEM",),
         ("B:LAST42 CONSOLE",)]
# Retain the timed wait for a blocked manual read in the standard XSUB session.
MANUAL = matrix.POSITIVE[matrix.POSITIVE.index('send -s -- "B:IN42'):matrix.POSITIVE.index("line {B:LAST42 CONSOLE}")]


def script(before):
    return (ccp.START + direct.lines(before) + MANUAL + direct.lines(AFTER)
            + ccp.STOP.removeprefix("line A: A\n"))


def check_trace(rows, bare):
    both = bare - control.BOTH
    page = both - 0xa06
    # SUBMIT, FIRST and XSUB still enter at the native two-provider gate.
    start = [bare, bare-chain.TEST] + [both]*5
    # REJECT, IN42, FINAL, SVCTEST, PROVE, STAT and the manual IN42.
    active = 7
    end = [both]*5 + [bare-remove.HELLO]*4 + [bare]*3
    hooks = f"{page+47:04X} {page+6:04X}"
    owners = ([f"owner {v:04X} 00" for v in start] +
              [f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {both:04X}"]*active +
              [f"owner {v:04X} 00" for v in end])
    entries = [f"F1A7 {v:04X}" for v in start] + [hooks]*active + [f"F1A7 {v:04X}" for v in end]
    warms = entries[1:]
    # DRI releases WBOOT first. The worker then recovers the native CALL 5.
    warms[len(start) + active - 1] = f"F1A7 {page+6:04X}"
    if (matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != entries
            or [r[5:] for r in rows if r.startswith("warm ")] != warms
            or [r for r in rows if r.startswith("returned ")] != ["returned 7 42415443483432", "returned 6 4D414E55414C"]):
        raise AssertionError("unexpected ownership, warm boot or buffered input")


def check_terminal(work, lengths, gap, before, fault):
    commands = [s[0] for s in before] + ["B:IN42"] + [s[0] for s in AFTER]
    (load, append, drop, change, stream, search, hooked_test, hooked_hello, hooked_map, manual,
     test, hello, native_map, restore, retry, absent, survivor, single, unload, final,
     console) = ownership.frames(work, commands)
    # Match the inserted command and its reply at the precise point between
    # installation and IN42. Check the rest against the original DRI control.
    prefix = b"A0> B:XSUB\r\n\r\n"
    probe = b"A0> B:REJECT\r\n" + direct.DIRECT + b"\r\n(xsub active)\r\n"
    if stream.count(prefix + probe) != 1:
        raise AssertionError(f"missing immediate rollback proof in {work}: {stream!r}")
    matrix.check_positive([stream.replace(prefix + probe, prefix), search, manual, console])
    if not (load == append == retry == unload == b"\r" and drop == b"B0 SOURCE REMOVED\r\n\r"
            and change == fault.changed + b"\r\n\r" and restore == fault.restored + b"\r\n\r"
            and hooked_test == test == chain.SERVICE and absent == b"TEST ABSENT\r\n\r"
            and hooked_hello == direct.PROOF + b"\n(xsub active)\r" and hello == survivor == direct.PROOF):
        raise AssertionError(f"wrong service or cache recovery in {work}")
    for data, active, size in ((hooked_map, True, control.BOTH), (native_map, False, control.BOTH),
                               (single, False, remove.HELLO), (final, False, 0)):
        qualify.memory(data, capacity.ROM, active, size, lengths=lengths, gap=gap)


def exercise(image, observer, base, files, work, profile, case):
    before = direct.before_rejection(case) + BATCH
    fault = remove.FAULTS[case]
    ids, lengths, old, _ = profile
    gap = 64 if old & 255 == 0x46 else 0

    def install(g, disks):
        direct.prepare(g, disks, ids, case, hook=True)
        batch = ("\r\n".join(QUEUE) + "\r\n").encode("ascii").ljust(128, b"\x1a")
        direct.put_files(disks / remove.B_DISK, {
            **files, "RUN42.SUB": batch,
            "APPEND.COM": capacity.assemble_probe(work, "APPEND", control.APPEND),
            "ABSENT.COM": capacity.assemble_probe(work, "ABSENT", remove.ABSENT)})
        return ccp.MARKER.read_text().replace("@ID@", "LAST42")

    g, _, report = tables.session(image, observer, work, base, "LAST42", install,
                                  {A_DISK, remove.B_DISK}, script(before), install_drive="b")
    check_terminal(work, lengths, gap, before, fault)
    trace = work / "submit.trace"
    check_trace(trace.read_text().splitlines(), old-gap)
    disks = remove.check_cache(g, work, case, queue=QUEUE)
    disks.update(remove.check_deletion(g, work, report["initial"][remove.B_DISK]))
    for stage in (fault.stage, "rejected", "restored"):
        disks[stage] = sha(work / (stage + ".dsk"))
    return dict(probe_sha256=sha(work / "REJECT.COM"), trace_sha256=sha(trace),
                transcript_sha256=report["transcript_sha256"], stack_free=report["stack_free"], disks=disks)


def main(prototype, output, case):
    image, observer, base, reference = direct.inputs(prototype)
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if any(tables.digest(data) != reference["files"][k] for k, data in files.items()):
        raise ValueError("wrong DRI utilities or input probe")
    output.mkdir(parents=True)

    def run(profile):
        label = "".join(map(str, profile[0]))
        row = exercise(image, observer, base, files, output / label, profile, case)
        print(label, "PASS", flush=True)
        return label, row

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run, [p for p in matrix.profiles() if p[2] & 255 in (6, 0x46)]))
    if len(results) != 16:
        raise AssertionError("missing XSUB settings")
    sources = [Path(__file__), direct.SOURCE, chain.REFERENCE] + [
        Path(module.__file__) for module in (direct, remove, control, chain, matrix, ownership, qualify)]
    if case == "corrupt":
        sources.append(remove.SWAP)
    record = dict(inputs={p.name: sha(p) for p in sources}, system_disk_sha256=base["source_disks"][A_DISK],
                  observer_sha256=sha(observer), profiles=results)
    name = "cache-xsub-corrupt.json" if case == "corrupt" else "cache-xsub.json"
    (output / name).write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-corrupt", dest="case", action="store_const", const="corrupt", default="retry",
                        help="damage the cached greeting instead of hiding the cache")
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.case)
