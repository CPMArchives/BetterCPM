#!/usr/bin/env python3
"""Run the three manual DIRTEST cases and compare complete protected and writable disks."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess

import run_validation_rom_flow as flow
import run_validation_rom_resident as resident
from run_validation_rom_flow import A_DISK, ccp, character, exits, lookup, retry, returning, sha, tables

RECORD = flow.RECORD.with_name("rom-flow.json")
PROBE = tables.FIXTURES / "rom-readonly.mac"
PROGRAM = "suite/build/DIRTEST.COM"
B_DISK, C_DISK, D_DISK = "driveb.dsk", "drivec.dsk", "drived.dsk"
CARDS = {"0370": "DIRTEST/0370,ROTEST/delete", "0371": "DIRTEST/0371,ROTEST/rename",
         "0567": "USER 1,DIRTEST/0567,USER 0"}
LINES = [("A0", "B:"), ("B0", "DIRTEST /0370"), ("B0", "DIRTEST /0371"),
         ("B0", "DIRTEST /0567"), ("B0", "USER 1"), ("B1", "DIRTEST /0567"),
         ("B1", "USER 0"), ("B0", "DIRTEST /0567"), ("B0", "ROTEST C:"),
         ("B0", "ROTEST D:"), ("B0", "A:"), ("A0", "BYE /Y")]
SCRIPT = ccp.START + "file copy disks/driveb.dsk initial-b.dsk\n" + "".join(
    f"line {{{cmd}}} {du[0]} {du[1:]}\n" + (
        f"file copy disks/driveb.dsk {cmd[-4:]}.dsk\n" if cmd in ("DIRTEST /0370", "DIRTEST /0371") else "")
    for (_, cmd), (du, _) in zip(LINES, LINES[1:])) + ccp.STOP.removeprefix("line A: A\n")
NAMES = {b"REMOVE  DAT": "REMOVE.DAT", b"SOURCE  DAT": "SOURCE.DAT"}


def payload(tag):
    # Cross both the 16 KiB and 32 KiB directory entry boundaries.
    return b"".join(bytes([tag, n >> 8, n & 255]).ljust(128, bytes([(tag + n) & 255]))
                    for n in range(257))


def prepare(g, disks, program):
    work = disks.parent
    probe = tables.assemble(Path.home() / "bin/z80asm", PROBE.read_text(), work / "ROTEST.COM",
                            work / "rotest.lst", 0x100)
    resident.put(disks, "B", 1, "DIRTEST.COM", program)
    tables.put(disks / B_DISK, "ROTEST.COM", probe)
    if tables.readback(disks / B_DISK, "ROTEST.COM") != probe:
        raise AssertionError("wrong installed companion")
    subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default", str(disks / B_DISK),
                    "1:DIRTEST.COM", "readback-user1.com"], cwd=work, check=True)
    if (work / "readback-user1.com").read_bytes() != program:
        raise AssertionError("wrong user-one DIRTEST")
    for tag, name in enumerate(NAMES.values(), 1):
        resident.put(disks, "C", 0, name, payload(tag))
        resident.put(disks, "C", 7, name, bytes([tag]) * 128)
    shutil.copyfile(disks / C_DISK, disks / D_DISK)
    for name in NAMES.values():
        subprocess.run(["cpmchattr", "-T", "raw", "-f", "bettercpm-default",
                        str(disks / D_DISK), "r", "0:" + name], cwd=work, check=True)
    shutil.copyfile(disks / C_DISK, work / "initial-c.dsk")
    return program


def check_terminal(data):
    header = (b"\r\nSTATUS: P=Pass F=Fail -=Not-run O=Observed\r\n"
              b"CLASS:  R=Required N=Not-guaranteed S=Out-of-scope X=Profile\r\n\r\n"
              b"ITEM  S  C  OBSERVED\r\n----  -  -  " + b"-" * 58 + b"\r\n")

    def result(row, passes=1):
        return (header + row + b"\r\n\r\nSummary: %d pass, 0 fail, 0 error, 0 observations\r\n" % passes
                + b"Details: DIRTEST /NNNN:REPORT   Help: DIRTEST /HELP\r\n\r")

    zero = result(b"0567  -  R  Run: USER 1, then DIRTEST /0567\r\n"
                  b"The supplied B: disk has DIRTEST.COM in user 1.\r\n"
                  b"PASS: Function 32 reports user 01. User 00 means FAIL.", 0)
    expected = [b"\r", result(b"0370  P  R  RO delete/search=FF; next=03"),
                result(b"0371  P  R  RO rename/search=FF; next=03"), zero, b"\r",
                result(b"0567  P  R  CCP/BDOS user=01; next=00"), b"\r", zero,
                b"0000\r\n\r", b"FFFF\r\n\r", b"\r"]
    frames = [row[3] for row in ccp.terminal_frames(data, [(du, cmd.encode()) for du, cmd in LINES])]
    if frames != expected:
        raise AssertionError("unexpected DIRTEST, USER or multi-extent result")
    return tables.digest(b"".join(frames))


def expected_media(g, work, initial):
    # DIRTEST cleans up its own zero-length files by clearing the
    # attribute and deleting them. The same unused slot is reused.
    b = bytearray((work / "initial-b.dsk").read_bytes())
    c = bytearray((work / "initial-c.dsk").read_bytes())
    if tables.digest(b) != initial[B_DISK] or tables.digest(c) != initial[C_DISK]:
        raise AssertionError("unexpected starting disks")
    pos = resident.offset(g, 0) + 3 * 32
    if b[pos:pos+32] != b"\xe5" * 32:
        raise AssertionError("expected free B directory slot 3")
    snapshots = {}
    for card, name in (("0370", b"BTATTR  TMP"), ("0371", b"BTRNSRC TMP")):
        b[pos:pos+32] = b"\xe5" + name + bytes(20)
        if (work / (card + ".dsk")).read_bytes() != b:
            raise AssertionError(f"unexpected DIRTEST cleanup after {card}")
        snapshots[card] = tables.digest(b)

    # Derive the entire protected D image from the independent writable
    # C seed. In particular no new name, freed block or partial rewrite
    # is permitted in the protected result.
    d = c.copy()
    counts = {key: 0 for key in NAMES}
    for slot in range(g.drm + 1):
        pos = resident.offset(g, slot // 4) + 32 * (slot % 4)
        if c[pos] != 0:
            continue
        name = bytes(c[pos+1:pos+12])
        counts[name] += 1
        d[pos+9] |= 0x80
        if name == b"REMOVE  DAT":
            c[pos] = 0xe5
        else:
            c[pos+1:pos+12] = b"TARGET  DAT"
    entries = 2 if g.dsm < 256 else 3
    if set(counts.values()) != {entries} or tables.digest(d) != initial[D_DISK]:
        raise AssertionError("expected only read-only flags to differ across C and D")
    expected = {B_DISK: tables.digest(b), C_DISK: tables.digest(c), D_DISK: tables.digest(d)}
    for name, digest in expected.items():
        if sha(work / "disks" / name) != digest:
            raise AssertionError(f"unexpected final {name}")
    for disk, name, tag in ((D_DISK, "REMOVE.DAT", 1), (D_DISK, "SOURCE.DAT", 2),
                            (C_DISK, "TARGET.DAT", 2)):
        if tables.readback(work / "disks" / disk, name) != payload(tag):
            raise AssertionError(f"wrong {disk} {name} contents")
    return dict(snapshots=snapshots, entries_per_file=entries, expected=expected)


def run(image, simulator, base, work, program):
    rom = work / "protected"
    g, _, report = tables.session(image, simulator, rom, dict(base, simulator_sha256=sha(simulator)),
                                  "DIRTEST", lambda fmt, disks: prepare(fmt, disks, program),
                                  {B_DISK, C_DISK}, SCRIPT, install_drive="b")
    frames = check_terminal((rom / "transcript.bin").read_bytes())
    media = expected_media(g, rom, report["initial"])
    ram = work / "ram"
    disks = ram / "disks"
    disks.mkdir(parents=True)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    shutil.copyfile(rom / "initial-b.dsk", disks / B_DISK)
    shutil.copyfile(rom / "initial-c.dsk", disks / C_DISK)
    shutil.copyfile(rom / "initial-c.dsk", ram / "initial-c.dsk")
    shutil.copyfile(rom / "disks" / D_DISK, disks / D_DISK)
    initial = {**report["initial"], A_DISK: base["ram"]["disks"][A_DISK]}
    if returning.disks_at(disks) != initial:
        raise AssertionError("paired RAM media mismatch")
    control = lookup.run_ram(simulator, ram, SCRIPT, check_terminal, expected_writes=media["expected"])
    if expected_media(g, ram, initial) != media:
        raise AssertionError("different RAM directory results")
    return dict(report, frames_sha256=frames, witness_sha256=sha(rom / "ROTEST.COM"),
                media=media, ram=dict(control, final=returning.disks_at(disks)))


def reproduce(suite, prior, output):
    buffered = json.loads(flow.RECORD.read_text())
    if prior["baseline_sha256"] != sha(flow.RECORD):
        raise ValueError("unexpected flow baseline")
    history = output / "history"
    history.mkdir()
    flow.reproduce(suite, buffered, history)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = buffered["default"] if key == "default" else buffered
        expected = prior["default"] if key == "default" else prior
        result = character.extend(history / "previous" / key / "cards.tsv", baseline,
                                  output / "previous" / key, flow.CARDS)
        if any(result[k] != expected[k] for k in result):
            raise ValueError(f"wrong {key} flow ledger")


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    program_sha = returning.pinned(suite, PROGRAM)
    program = (suite / PROGRAM).read_bytes()
    if (set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"] or tables.digest(program) != program_sha
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected flow campaign inputs")
    output.mkdir(parents=True)
    reproduce(suite, prior, output)

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]):
            raise ValueError(f"unexpected {label} media")
        result = run(image, simulator, base, output / label, program)
        print(label, "DIRTEST and multi-extent ROM and RAM PASS", flush=True)
        return label, dict(base, directory=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    for field in ("witness_sha256", "frames_sha256"):
        if len({run["directory"][field] for run in runs.values()}) != 1:
            raise AssertionError(f"inconsistent {field}")
    default = character.extend(output / "previous/default/cards.tsv", prior["default"], output / "default",
                               CARDS, owner="DIRTEST.COM")
    combined = character.extend(output / "previous/combined/cards.tsv", prior, output, CARDS, owner="DIRTEST.COM")
    record = dict(scope=prior["scope"], default=default, **combined, controlled=CARDS, withheld=prior["withheld"],
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE, layout=prior["layout"],
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  program_sha256=program_sha, probe_sha256=sha(PROBE), runner_sha256=sha(Path(__file__)),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (ccp, lookup, resident, retry, returning, tables, character, flow)},
                  script_sha256=tables.digest(SCRIPT.encode()), commands=LINES,
                  payload_sha256={name: tables.digest(payload(tag)) for tag, name in enumerate(NAMES.values(), 1)},
                  runs=runs)
    (output / "rom-readonly.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
