#!/usr/bin/env python3
"""Exercise OR-0143 on disposable Standard cpmsim ROM and matching RAM disks."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import run_validation_rom_protection as protection
from run_validation_rom_protection import (A_DISK, B_DISK, ccp, character, exits, lookup,
                                           resident, retry, returning, sha, tables)

RECORD = protection.RECORD.with_name("rom-protection.json")
PROBE = tables.FIXTURES / "rom-media.mac"
CASES = {"reject": ("W", "NEW"), "reset": ("R", "NEW"),
         "same": ("S", "OLD"), "equal": ("E", "DOL"),
         "last": ("W", "NEW"), "outside": ("U", "NEW")}
CARDS = {"0143": "MEDIA/reject,MEDIA/reset,MEDIA/last"}
PAYLOAD = bytes(range(128))


def script(mode):
    return ccp.START.replace("WHERE FAIL", "MEDIA ERROR") + r'''send -s -- "C:MEDIA @MODE@\r"
expect -exact "EXCHANGE B\r\n"
file copy disks/driveb.dsk logged.dsk
set src [open replacement.dsk rb]
set dst [open disks/driveb.dsk r+]
fconfigure $dst -translation binary
fcopy $src $dst
close $dst
close $src
file copy disks/driveb.dsk exchanged.dsk
send -- Y
expect -exact [format {A0>  %cA0> } 13]
file copy disks/driveb.dsk recovered.dsk
line {DIR B:} A
'''.replace("@MODE@", mode) + ccp.STOP.removeprefix("line A: A\n")


def prepare(g, disks, case):
    _, name = CASES[case]
    record = {"last": g.cks - 1, "outside": g.cks}.get(case, 0)
    if not g.cks or record * 4 > g.drm:
        raise AssertionError("invalid directory boundary")
    first, pos = resident.offset(g, 0), resident.offset(g, record)
    disk = disks / B_DISK
    tables.put(disk, "OLD.TXT", PAYLOAD)
    data = bytearray(disk.read_bytes())
    if data[first:first+12] != b"\0OLD     TXT":
        raise AssertionError("missing OLD in slot zero")
    if record:
        if data[pos:pos+128] != b"\xe5" * 128:
            raise AssertionError("occupied target directory record")
        data[pos:pos+32] = data[first:first+32]
        data[first:first+32] = b"\xe5" * 32
        disk.write_bytes(data)
    if tables.readback(disk, "OLD.TXT") != PAYLOAD:
        raise AssertionError("incorrect original file")
    original = disks.parent / "original.dsk"
    original.write_bytes(data)
    data[pos+1:pos+4] = name.encode()
    (disks.parent / "replacement.dsk").write_bytes(data)
    return PROBE.read_text()


def check_terminal(data, case, cks):
    mode, name = CASES[case]
    lines = [("A", b"C:MEDIA " + mode.encode()), ("A", b"DIR B:"), ("A", b"BYE /Y")]
    frames = [frame[3] for frame in ccp.terminal_frames(data, lines)]
    # All three drives stay logged until the selective reset. B's bit is 0002h.
    output = f"{cks:04X} 0007/0000\r\nEXCHANGE B\r\nY0007/0000\r\n"
    directory = f"\r\nB0: {name}      TXT"
    if case in ("reject", "last"):
        output += "0007/0002\r\n\r\nDisk R/O\r\n"
    elif case == "reset":
        output += "0007/0002\r\n0005/0000\r\n0007/0000\r\n0007/0000\r\nCREATED\r\n"
        directory += " : CREATED  TXT"
    else:
        output += "0007/0000\r\n"
    if frames != [(output + "\r").encode(), (directory + "\r\n\r").encode()]:
        raise AssertionError(f"unexpected {case} vectors, outcome or directory: {frames!r}")


def expected_media(work, g, case):
    original = (work / "original.dsk").read_bytes()
    replacement = (work / "replacement.dsk").read_bytes()
    record = {"last": g.cks - 1, "outside": g.cks}.get(case, 0)
    pos = resident.offset(g, record)
    old = original[pos:pos+128]
    new = replacement[pos:pos+128]
    name = CASES[case][1].encode()
    if (len(original) != g.image_bytes or old[:12] != b"\0OLD     TXT"
            or replacement != original[:pos+1] + name + original[pos+4:]):
        raise AssertionError("expected only a three-character filename substitution")
    sums = [sum(row) % 256 for row in (old, new)]
    if (sums[0] == sums[1]) != (case in ("same", "equal")):
        raise AssertionError("unexpected checksum control")
    expected = bytearray(replacement)
    if case == "reset":
        if new[32:64] != b"\xe5" * 32:
            raise AssertionError("occupied Make slot")
        expected[pos+32:pos+64] = b"\0CREATED TXT" + bytes(20)
    return dict(record=record, checksums=sums, logged=tables.digest(original),
                exchanged=tables.digest(replacement), recovered=tables.digest(expected))


def check_media(work, case, expected):
    for stage in ("logged", "exchanged", "recovered"):
        if sha(work / (stage + ".dsk")) != expected[stage]:
            raise AssertionError(f"unexpected {case} B image at {stage}")
    disk = work / "disks" / B_DISK
    if sha(disk) != expected["recovered"] or tables.readback(disk, CASES[case][1] + ".TXT") != PAYLOAD:
        raise AssertionError(f"{case} changed other disk bytes or lost the sentinel")


def run_case(image, simulator, base, work, case, geometry):
    command = script(CASES[case][0])
    rom, ram = work / "rom", work / "ram"
    g, _, report = tables.session(image, simulator, rom, dict(base, simulator_sha256=sha(simulator)),
                                  "MEDIA", lambda g, disks: prepare(g, disks, case),
                                  {B_DISK}, command, install_drive="c")
    if (g.cks, g.drm + 1) != geometry:
        raise AssertionError("unexpected directory geometry")
    check_terminal((rom / "transcript.bin").read_bytes(), case, g.cks)
    expected = expected_media(rom, g, case)
    if report["initial"][B_DISK] != expected["logged"]:
        raise AssertionError("wrong starting B")
    check_media(rom, case, expected)

    # Restore the original B before replaying the exchange with the RAM boot disk.
    disks = ram / "disks"
    shutil.copytree(rom / "disks", disks)
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    shutil.copyfile(rom / "original.dsk", disks / B_DISK)
    shutil.copyfile(rom / "replacement.dsk", ram / "replacement.dsk")
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    if returning.disks_at(disks) != {**report["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("mismatched RAM controls")
    control = lookup.run_ram(simulator, ram, command, lambda data: check_terminal(data, case, g.cks),
                             expected_writes={B_DISK: expected["recovered"]})
    check_media(ram, case, expected)
    return dict(**expected, rom=report, ram=control)


def reproduce(suite, prior, history):
    previous = json.loads(protection.RECORD.read_text())
    if prior["baseline_sha256"] != sha(protection.RECORD):
        raise ValueError("unexpected protection baseline")
    history.mkdir()
    protection.reproduce(suite, previous, history / "previous")
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = protection.extend(history, baseline, key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} protection ledger")


def extend(output, prior, key):
    sub = "default" if key == "default" else ""
    return character.extend(output / "previous" / sub / "cards.tsv", prior, output / sub, CARDS,
                            owner="BDOSTEST.COM", previous="-")


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    if (set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected media campaign inputs")
    output.mkdir(parents=True)
    reproduce(suite, prior, output / "previous")
    guard = output / "guard"
    guard.mkdir()
    returning.prove_guard_primitives(simulator, guard)

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]):
            raise ValueError(f"unexpected {label} media")
        geometry = (16, 64) if label == "332-focused" else (32, 320)
        results = {}
        for case in CASES:
            if case == "outside" and geometry[0] * 4 == geometry[1]:
                continue
            results[case] = run_case(image, simulator, base, output / label / case, case, geometry)
        print(label, len(results), "protected ROM and paired RAM cases passed", flush=True)
        return label, dict(base, cks=geometry[0], entries=geometry[1], media=results)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    if len({r["rom"]["program_sha256"] for run in runs.values() for r in run["media"].values()}) != 1:
        raise AssertionError("probe changed across runs")
    default = extend(output, prior["default"], "default")
    combined = extend(output, prior, "combined")
    record = dict(scope=prior["scope"], default=default, **combined, controlled=CARDS,
                  withheld=prior["withheld"], baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  layout=prior["layout"], probe_sha256=sha(PROBE), runner_sha256=sha(Path(__file__)),
                  scripts={k: tables.digest(script(mode).encode()) for k, (mode, _) in CASES.items()},
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (ccp, character, exits, lookup, protection, resident, retry, returning, tables)},
                  runs=runs)
    (output / "rom-media.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
