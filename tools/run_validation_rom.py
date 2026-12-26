#!/usr/bin/env python3
"""Run returning CP/M 2.2 groups on guarded cpmsim and account for each card."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from fdf_format import select_fdf
from run_validation_returning import prepare_media, sha
from test_cpmsim_rom_guard import ROM_START, prove_guard_primitives
from test_z80pack_rom_boot import stack_measurements, verified_boot

SUITE = "a9a878fcd2e36698c7e856654a85847a004fdd20"
CATALOG = "suite/design/case-to-executable-catalog.tsv"
# The row count includes explicit skips. FILETEST also lists two RANDTEST
# prerequisites. Only the catalog owner supplies a card's final observation.
GROUPS = {
    "ENTRYTST": ("/GROUP:REQUIRED", 38),
    "BDOSTEST": ("/GROUP:REQUIRED", 59),
    "BIOSTEST": ("/SAFE", 46),
    "DIRTEST": ("/SAFE", 49),
    "FILETEST": ("/GROUP:REQUIRED", 70),
    "RANDTEST": ("/SAFE", 41),
    "DISKTEST": ("/GROUP:REQUIRED", 17),
    "CCPTEST": ("/GROUP:REQUIRED", 41),
    "CPUTEST": ("/ALL", 5),
    "ECOTEST": ("/GROUP:REQUIRED", 5),
    "ERRTEST": ("/SAFE", 43),
}
CLASS = {"REQUIRED": "R", "PROFILE REQUIRED": "X", "OPTIONAL": "X",
         "OUTSIDE SCOPE": "S", "NOT GUARANTEED": "N"}

SCRIPT = r'''set timeout 120
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before timeout {exit 1} eof {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
set prompt [format {A0>  %cA0> } 13]
expect -exact $prompt
if {[lindex $argv 2]} {
 send -s -- "B:\r"
 set prompt [format {B0>  %cB0> } 13]
 expect -exact $prompt
}
set cmd [lindex $argv 1]
send -s -- "$cmd\r"
if {[string match "DISKTEST *" $cmd]} {
 expect -exact {Enter its configured drive letter, or Q to quit (B-P or Q): }
 send -- D
}
expect -exact {Summary:}
expect -exact $prompt
expect_before
if {[lindex $argv 2]} {
 send -s -- "A:BYE /Y\r"
} else {
 send -s -- "BYE /Y\r"
}
expect {
 eof {}
 timeout {exit 1}
}
set result [wait]
if {[llength $result] != 4 || [lindex $result 2] != 0} {exit 1}
exit [lindex $result 3]
'''


def pinned(suite, name):
    """Use Git's pinned contents, independent of the working checksum file."""
    data = subprocess.check_output(["git", "show", f"{SUITE}:{name}"], cwd=suite)
    if (suite / name).read_bytes() != data:
        raise ValueError(f"suite input differs from {SUITE}: {name}")
    return hashlib.sha256(data).hexdigest()


def catalog_for(suite):
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=suite, text=True).strip() != SUITE:
        raise ValueError("wrong suite revision")
    pinned(suite, CATALOG)
    payload = "suite/runtime-payload"
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", SUITE, payload], cwd=suite, text=True)
    expected = {Path(path) for path in paths.splitlines() if path.endswith((".DAT", ".CFG"))}
    actual = {path.relative_to(suite) for path in (suite / payload).iterdir()
              if path.suffix.upper() in (".DAT", ".CFG")}
    if actual != expected:
        raise ValueError("suite fixture set changed")
    for path in sorted(expected):
        pinned(suite, path.as_posix())
    with (suite / CATALOG).open() as src:
        rows = list(csv.DictReader(src, delimiter="\t"))
    catalog = {row["ledger_entry"]: row for row in rows}
    if len(rows) != 627 or len(catalog) != 627:
        raise ValueError("incomplete suite catalog")
    return catalog


def parse(text, program, catalog):
    rows = {}
    for card, status, kind, note in re.findall(
            r"^[ \t]*(\d{4})[ \t]+(\S)[ \t]+(\S)[ \t]+(.*)$", text, re.M):
        if card in rows or card not in catalog or status not in "PFOE-":
            raise ValueError(f"invalid or duplicate row {card}: {status}")
        row = catalog[card]
        if row["executable"] != program + ".COM" and not (
                program == "FILETEST" and card in ("0368", "0369") and status == "-"):
            raise ValueError(f"{program}: unexpected owner for {card}")
        if CLASS[row["classification"]] != kind:
            raise ValueError(f"{program}: classification mismatch for {card}")
        rows[card] = (status, note.strip())
    if len(rows) != GROUPS[program][1]:
        raise ValueError(f"{program}: expected {GROUPS[program][1]} rows, got {len(rows)}")
    counts = Counter(status for status, _ in rows.values())
    summary = re.findall(r"^Summary: (\d+) pass, (\d+) fail, (\d+) error, "
                         r"(\d+) (?:observations|observed)(?:, (\d+) not-run)?$", text, re.M)
    if len(summary) != 1:
        raise ValueError(f"{program}: missing or ambiguous summary")
    # Some utilities do not print a not-run total.
    for value, status in zip(summary[0], "PFEO-"):
        if value and int(value) != counts[status]:
            raise ValueError(f"{program}: inconsistent summary for {status}")
    return rows


def disks_at(directory):
    return {name: sha(directory / name) for name in ("drivea.dsk", "driveb.dsk",
                                                     "drivec.dsk", "drived.dsk")}


def check_boot(before, after, program, geometry):
    if before == after:
        return
    if program != "ENTRYTST":
        raise AssertionError(f"{program}: boot disk changed")
    # Function 40 creates and deletes ENT40.$$$ on the current drive.
    # Allow only its deleted entry and the previously erased block it names.
    slots = geometry.raw_record_map()

    def logical(raw):
        return b"".join(raw[i:i+128] for i in
                        (track * geometry.raw_track_bytes + slot * 128
                         for track in range(geometry.raw_tracks) for slot in slots))

    expected, actual = bytearray(logical(before)), logical(after)
    start = geometry.reserved_records * 128
    size = geometry.block_bytes
    erased = bytes([0xe5])
    entries = [i for i in range(start, start + (geometry.drm+1)*32, 32)
               if actual[i:i+12] == b"\xe5ENT40   $$$" and expected[i:i+32] == erased * 32]
    if len(entries) != 1:
        raise AssertionError(f"{program}: missing deleted ENT40 entry")
    pos = entries[0]
    width = 1 if geometry.dsm < 256 else 2
    block = int.from_bytes(actual[pos+16:pos+16+width], "little")
    offset = start + block * size
    if (not geometry.directory_blocks <= block <= geometry.dsm or
            expected[offset:offset+size] != erased * size):
        raise AssertionError(f"{program}: ENT40 used unexpected storage")
    expected[pos:pos+32] = actual[pos:pos+32]
    expected[offset:offset+size] = actual[offset:offset+size]
    if expected != actual or len(before) != len(after):
        raise AssertionError(f"{program}: unrelated boot disk changes")


def run_group(image, suite, simulator, work, program, catalog, boot, geometry):
    work.mkdir()
    source = image / "rom-disks"
    name = program + ".COM"
    identity = pinned(suite, "suite/build/" + name)
    disks, data, fixtures, control = prepare_media(
        work, source / "drivea.dsk", image / "diskdefs", suite, program,
        file_required=program == "FILETEST", disk_required=program == "DISKTEST",
        rom_disks=source)

    def extract(drive, filename):
        target = work / ("readback-" + filename)
        subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default",
                        str(disks / f"drive{drive}.dsk"), "0:" + filename, str(target)],
                       check=True, cwd=work)
        return target

    if sha(extract("b" if data else "a", name)) != identity:
        raise AssertionError(f"incorrect installed {name}")
    (work / "rom-boot.hex").write_bytes(boot)
    (work / "test.exp").write_text(SCRIPT)
    initial = disks_at(disks)
    before = (disks / "drivea.dsk").read_bytes()
    command = program + " " + GROUPS[program][0]
    env = dict(os.environ, CPMSIM_ROM_START=ROM_START)
    env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
    transcript = work / "transcript.bin"
    with transcript.open("wb") as stream:
        run = subprocess.run(["expect", "test.exp", str(simulator), command, str(int(data))],
                             cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT,
                             timeout=180)
    text = transcript.read_bytes().decode("ascii", errors="replace").replace("\r", "")
    if run.returncode or "System halted" not in text or (work / "rom-boot.hex").read_bytes() != boot:
        raise AssertionError(f"{program}: unexpected session exit\n{text[-800:]}")
    stacks = stack_measurements(text)
    rows = parse(text, program, catalog)
    final = disks_at(disks)
    check_boot(before, (disks / "drivea.dsk").read_bytes(), program, geometry)
    writable = {"BDOSTEST": "b", "DIRTEST": "b", "FILETEST": "bc", "RANDTEST": "b",
                "DISKTEST": "d", "ERRTEST": "b"}.get(program, "")
    for drive in "bcd":
        disk = f"drive{drive}.dsk"
        if drive not in writable and final[disk] != initial[disk]:
            raise AssertionError(f"{program}: unexpected change on {disk}")
    if program == "DISKTEST":
        # The guest returns to B after selecting D at the scratch prompt.
        expected = control.read_bytes()
        if extract("d", "BTFULL.DAT").read_bytes() != expected:
            raise AssertionError("failed growth changed the completed extent")
    report = {"command": command, "drive": "B" if data else "A",
              "program_sha256": identity, "transcript_sha256": sha(transcript),
              "exit_status": run.returncode, "initial": initial, "final": final,
              "stack_free": {k: v["margin"] for k, v in stacks.items()},
              "counts": dict(Counter(status for status, _ in rows.values()))}
    if program == "DISKTEST":
        report["scratch_selection"] = "D"
    (work / "result.json").write_text(json.dumps(dict(report, fixtures=fixtures, rows=rows),
                                                indent=2) + "\n")
    if report["counts"].get("E") or report["counts"].get("F"):
        raise AssertionError(f"{program}: failed or error rows in {work}")
    print(program, report["counts"], "stack free", report["stack_free"], flush=True)
    return report, rows


def qualify(image, suite, simulator, output):
    manifest, boot = verified_boot(image)
    disks = disks_at(image / "rom-disks")
    fmt = json.loads((image / "boot-format.json").read_text())
    geometry = select_fdf(Path(fmt["fdf"]), fmt["format"])
    blank = hashlib.sha256(b"\xe5" * geometry.image_bytes).hexdigest()
    if any(disks[f"drive{x}.dsk"] != blank for x in "bcd"):
        raise ValueError("expected fresh blank B, C and D images")
    catalog = catalog_for(suite)
    sim_hash = sha(simulator)
    output.mkdir(parents=True, exist_ok=False)
    guard = output / "guard"
    guard.mkdir()
    prove_guard_primitives(simulator, guard)
    runs, observations = {}, {}
    for name in GROUPS:
        runs[name], rows = run_group(image, suite, simulator, output / name, name,
                                     catalog, boot, geometry)
        for card, row in rows.items():
            if catalog[card]["executable"] == name + ".COM":
                observations[card] = row
    if (sha(simulator) != sim_hash or verified_boot(image) != (manifest, boot)
            or disks_at(image / "rom-disks") != disks):
        raise AssertionError("qualification inputs changed")
    counts = Counter()
    ledger = output / "cards.tsv"
    with ledger.open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        fields = ["ledger_entry", "executable", "classification", "selected_profile_ids"]
        writer.writerow(fields + ["status", "observation"])
        for card, item in sorted(catalog.items()):
            status, note = observations.get(card, ("NOT_CAPTURED", ""))
            counts[status] += 1
            writer.writerow([item[k] for k in fields] + [status, note])
    report = {"scope": "protected returning groups only", "suite_revision": SUITE,
              "catalog_sha256": sha(suite / CATALOG), "simulator_sha256": sim_hash,
              "boundary": int(ROM_START, 16), "entry": manifest["entry"],
              "image_sha256": manifest["sha256"], "hex_sha256": hashlib.sha256(boot).hexdigest(),
              "source_disks": disks, "runs": runs, "cards_sha256": sha(ledger),
              "counts": dict(counts)}
    (output / "returning.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Canonical cards", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("image-dir", "suite", "simulator", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify(args.image_dir.resolve(), args.suite.resolve(), args.simulator.resolve(),
            args.output.resolve())
