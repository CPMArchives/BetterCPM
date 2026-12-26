#!/usr/bin/env python3
"""Qualify bounded cpmsim controller retries and BDOS physical error handling."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_limits as limits
import run_validation_rom_lookup as lookup
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from run_validation_returning import sha

RECORD = limits.RECORD.with_name("rom-drive-resources.json")
PROBE = tables.FIXTURES / "rom-operator.mac"
CONTROLLER = Path(__file__).with_name("cpmsim_retry_controller.h")
SCRIPT = transfers.disk_trace_start(ccp.START) + r'''line B: B
set disk disks/drivec.dsk
send -s -- "D:FAULT @MODE@\r"
expect -exact "READY\r\n"
if {"@MODE@" in {R T}} {
    file rename $disk intact.dsk
    close [open $disk wb]
} elseif {"@MODE@" eq "F"} {
    close [open report-after-write wb]
} else {
    file attributes $disk -permissions 0444
}
send -- Y
expect -exact "Bad Sector\r\n"
expect_before
set saved_timeout $timeout
set timeout 1
expect {
    -re {.+} {exit 1}
    eof {exit 1}
    timeout {}
}
set timeout $saved_timeout
expect_before timeout {exit 1} eof {exit 1}
if {"@MODE@" in {R T}} {
    if {[file size $disk] != 0} {exit 1}
    file rename -force intact.dsk $disk
} else {
    file attributes $disk -permissions 0600
}
send -- "@KEY@"
expect -exact [format {B0>  %cB0> } 13]
if {"@MODE@" eq "F"} {
    line {D:FAULT P} B
} else {
    line {D:FAULT V} B
}
''' + ccp.STOP


def prepare(g, disks):
    payload = bytes(range(128))
    disk = disks / "drivec.dsk"
    tables.put(disk, "ONE.DAT", payload)
    if tables.readback(disk, "ONE.DAT") != payload:
        raise AssertionError("ONE.DAT seed failed")
    return PROBE.read_text()


def inputs(image, simulator):
    receipt = json.loads((image / "rom/rom-xip-qualification.json").read_text())
    source = returning.disks_at(image / "rom-disks")
    ram = returning.disks_at(image / "disks")
    if (not receipt["protected_xip_qualified"] or receipt["simulator_sha256"] != sha(simulator)
            or receipt["system_disk_sha256"] != source["drivea.dsk"]
            or receipt["stat_maps"]["ram"]["disk_sha256"] != ram["drivea.dsk"]):
        raise ValueError("XIP evidence or boot media mismatch")
    return dict(source_disks=source, image_sha256=receipt["image_sha256"],
                hex_sha256=receipt["hex_sha256"], ram=dict(disks=ram))


CARDS = {"0392": "controller", "0393": "eof,operator", "0394": "bad_sector",
         "0395": "ignore", "0396": "abort", "0397": "ccp_restart", "0581": "wait",
         "0586": "abandon", "0587": "verify"}


def check_terminal(data, mode, abort):
    verify = b"D:FAULT P" if mode == "F" else b"D:FAULT V"
    lines = (("A", b"B:"), ("B", b"D:FAULT " + mode.encode()), ("B", verify),
             ("B", b"A:"), ("A", b"BYE /Y"))
    frames = [output for _, _, _, output in ccp.terminal_frames(data, lines)]
    result = b"READY\r\nY\r\nBad Sector\r\n"
    if not abort:
        result += b"CALLER RESUMED\r\n"
    if frames != [b"\r", result + b"\r", b"VERIFY OK\r\n\r", b"\r"]:
        raise AssertionError(f"incorrect {mode} operator dialogue: {frames!r}")


def controller(work, g, track, record, commands):
    # The cpmsim deblocker stages C in LY_BUF+512 on these paired builds.
    layout = {row["entry"]: int(row["ram_start"], 16) for row in transfers.read_map()}
    dma = layout["physical-sector-buffer"] + 512
    offset = g.raw_record_map()[record] * 128 // g.sector_bytes * g.sector_bytes
    expected = [(phase, op, n, track, g.raw_track_bytes, offset, g.sector_bytes, dma, status)
                for phase, op, statuses in commands for n, status in enumerate(statuses, 1)]
    log = work / "controller.trace"
    rows = [tuple(map(int, line.split())) for line in log.read_text().splitlines()]
    if rows != expected:
        raise AssertionError(f"unexpected controller commands in {work}: {rows!r}")
    return dict(commands=len(rows), controller_sha256=sha(log))


def direct(work, g, attempts, inject=False):
    retry = [4, 0] if inject else [0]
    reads = [5] * 10 + [0] if inject else [0]
    writes = [6] * 10 + [0] if inject else [0]
    return controller(work, g, 10, 7, [(8, 0, retry), (9, 0, [5] * attempts),
                      (10, 0, [0]), (10, 1, [6] * attempts), (11, 0, reads),
                      (12, 0, [0]), (12, 1, writes), (13, 0, [0])])


def check_operator(work, g, mode, abort):
    phase = {"R": 20, "W": 21, "F": 21, "T": 33, "U": 34}[mode]
    write = int(phase in (21, 34))
    track, record = divmod(g.directory_blocks * (g.block_bytes // 128), g.spt)
    track += g.off
    log = work / "bios.trace"
    rows = [tuple(int(v, 16) for v in line.split()) for line in log.read_text().splitlines()]
    setup, transfer, *remaining = rows
    if (setup[:3] != (phase, 36, 0x4001) or setup[3:6] != (2, track, record) or setup[7] != 0
            or transfer[:2] != (phase, 39 + 3 * write)
            or transfer[3:] != (2, track, record, 0x4001, 5 + write)
            or any(row[3] == 2 for row in remaining)
            or bool(remaining) != abort):
        raise AssertionError(f"unexpected BIOS error or recovery in {work}")
    commands = [(phase, 0, [0])] if write else []
    commands.append((phase, write, [5 + write] * 11))
    return dict(bios_sha256=sha(log), bios_status=transfer[7],
                **controller(work, g, track, record, commands))


def check_directory(work, g, mode, abort):
    phase = {"D": 19, "N": 23}[mode]
    bios = work / "bios.trace"
    rows = [tuple(int(v, 16) for v in line.split()) for line in bios.read_text().splitlines()]
    writes = [r for r in rows if r[1] == 42 and r[3] == 2]
    if (len(writes) != 1 or writes[0][:2] != (phase, 42)
            or writes[0][4:6] != (g.off, 0) or writes[0][-1] != 6
            or any(r[0] != phase or (r[1] != 42 and r[-1]) for r in rows)):
        raise AssertionError("unexpected directory transfer")
    # Only the first C directory sector contains ONE.DAT. All retries
    # must address that sector. Recovery must never flush a second write.
    log = work / "controller.trace"
    commands = [tuple(map(int, line.split())) for line in log.read_text().splitlines()]
    offset = g.raw_record_map()[0] * 128
    expected = [(phase, 1, n, g.off, g.raw_track_bytes, offset, g.sector_bytes, 6) for n in range(1, 12)]
    if ([r[:7] + r[-1:] for r in commands if r[1]] != expected
            or any(r[0] != phase or (not r[1] and r[-1]) for r in commands)
            or (abort and rows[-1][3] == 2)):
        raise AssertionError("unexpected directory retries or restart")
    return dict(bios_sha256=sha(bios), bios_status=6, commands=len(commands), controller_sha256=sha(log))


def post_write(image, traced, work, base, abort):
    """Return controller status 6 after the real write on a disposable C disk."""
    script = SCRIPT.replace("@MODE@", "F").replace("@KEY@", r"\003" if abort else "I")
    disk = work / "disks/drivec.dsk"

    def seed(g, disks):
        source = prepare(g, disks)
        shutil.copyfile(disk, work / "before.dsk")
        return source

    g, _, report = tables.session(image, traced, work, dict(base, simulator_sha256=sha(traced)),
                                  "FAULT", seed, {"drivec.dsk"}, script)
    check_terminal((work / "transcript.bin").read_bytes(), "F", abort)
    expected = bytearray((work / "before.dsk").read_bytes())
    track, record = divmod(g.directory_blocks * (g.block_bytes // 128), g.spt)
    offset = (track + g.off) * g.raw_track_bytes + g.raw_record_map()[record] * 128
    if expected[offset:offset + 128] != bytes(range(128)):
        raise AssertionError("wrong original record")
    expected[offset:offset + 128] = b"\xa5" * 128
    if disk.read_bytes() != expected or tables.readback(disk, "ONE.DAT") != b"\xa5" * 128:
        raise AssertionError("unexpected post-transfer result")
    return dict(report, **check_operator(work, g, "F", abort))


def operator(image, simulator, traced, work, base, mode, abort):
    script = SCRIPT.replace("@MODE@", mode).replace("@KEY@", r"\003" if abort else "I")
    reports = []
    for label, binary in (("stock", simulator), ("observed", traced)):
        dest = work / label
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "FAULT", prepare, set(), script)
        check_terminal((dest / "transcript.bin").read_bytes(), mode, abort)
        reports.append(report)
    stock, observed = reports
    for key in ("initial", "final", "program_sha256", "stack_free"):
        if stock[key] != observed[key]:
            raise AssertionError(f"observer changed {key}")
    check = check_directory if mode in ("D", "N") else check_operator
    evidence = check(work / "observed", g, mode, abort)
    ram = work / "ram"
    shutil.copytree(work / "stock/disks", ram / "disks")
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", ram / "disks/drivea.dsk")
    if returning.disks_at(ram / "disks") != {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}:
        raise ValueError("RAM media mismatch")
    control = lookup.run_ram(simulator, ram, script, lambda data: check_terminal(data, mode, abort))
    return dict(stock, ram=control, observed_transcript_sha256=observed["transcript_sha256"], **evidence)


def physical(image, previous, simulator, traced, work, base, prior):
    # Reproduce the pre-fix failure on the recorded image, then compare the
    # guest-visible BIOS trace before and after adding transient errors.
    g, original = transfers.run(previous, traced, work / "before", dict(prior, simulator_sha256=sha(traced)))
    before = direct(work / "before", g, 1)
    if original["program_sha256"] != prior["bios"]["program_sha256"]:
        raise AssertionError("transfer fixture changed")
    normal = limits.physical(image, simulator, traced, work, base, prior["bios"])
    observed = direct(work / "observed", g, 11)
    injected = work / "injected"
    injected.mkdir()
    (injected / "inject-retries").touch()
    g, report = transfers.run(image, traced, injected, dict(base, simulator_sha256=sha(traced)))
    trace = transfers.check_trace(injected / "bios.trace", g, transfers.directory_buffer(image))
    if (trace["trace_sha256"] != normal["trace_sha256"]
            or any(report[k] != normal[k] for k in ("initial", "final", "program_sha256", "stack_free"))):
        raise AssertionError("transient errors changed guest results")
    return dict(normal, before=dict(before, image_sha256=prior["image_sha256"],
                                    transcript_sha256=original["transcript_sha256"]),
                observed=observed, injected=dict(direct(injected, g, 11, True),
                transcript_sha256=report["transcript_sha256"]))


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    owners.update(dict.fromkeys(CARDS, "ERRTEST.COM"))
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    old = json.loads(limits.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (set(images) != set(prior["runs"]) or prior["simulator_sha256"] != sha(simulator)
            or prior["baseline_sha256"] != sha(limits.RECORD)
            or prior["suite_revision"] != returning.SUITE
            or returning.pinned(suite, limits.exits.LEDGER) != prior["suite_ledger_sha256"]
            or sha(transfers.HEADER) != prior["observer_header_sha256"]):
        raise ValueError("unexpected disk qualification inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = old["default"] if key == "default" else old
        expected = prior["default"] if key == "default" else prior
        check = limits.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    layouts = {transfers.addresses(image) for pair in images.values() for image in pair}
    if len(layouts) != 1:
        raise ValueError("expected matching BIOS entry and disk state")
    entry, state = layouts.pop()
    header = f"#define BIOS_ENTRY {entry}\n#define DISK_STATE {state}\n" + transfers.HEADER.read_text()
    traced = transfers.observer(simulator, output / "observer", header, "observe_disk", controller=CONTROLLER)
    for label, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{label}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)
    runs = {}
    for label, (image, previous) in images.items():
        base = inputs(image, simulator)
        work = output / label
        ref = prior["runs"][label]
        bios = physical(image, previous, simulator, traced, work / "bios", base, ref)
        print(label, "controller and BIOS PASS")
        results = {}
        for mode in "RW":
            for abort in (False, True):
                key = mode + ("_abort" if abort else "_ignore")
                results[key] = operator(image, simulator, traced, work / key, base, mode, abort)
                print(label, key, "protected, observed and RAM PASS")
        logical = {}
        for drive in "bc":
            key = "directory_full_" + drive
            logical[key] = limits.logical(image, simulator, work / key, base, drive)
            print(label, key, "protected and RAM PASS")
        runs[label] = dict(base, bios=bios, operator=results, logical=logical)
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Cumulative ledger. Repeated physical and logical disk checks on retry builds. "
                        "0493 and 0494 use PATH $$ only.", default=default, **combined,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS, withheld=prior["withheld"],
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), probe_sha256=sha(PROBE),
                  controller_sha256=sha(CONTROLLER), runner_sha256=sha(Path(__file__)),
                  helpers={Path(m.__file__).name: sha(Path(m.__file__)) for m in
                           (limits, transfers, tables, ccp, lookup, returning)}, runs=runs)
    (output / "rom-retry.json").write_text(json.dumps(result, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "previous-332",
                   "previous-692", "previous-development", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": (args.focused_332.resolve(), args.previous_332.resolve()),
             "692-focused": (args.focused_692.resolve(), args.previous_692.resolve()),
             "692-development": (args.development_692.resolve(), args.previous_development.resolve())},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
