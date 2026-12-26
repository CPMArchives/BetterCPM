#!/usr/bin/env python3
"""Run controlled Fn 27/31 checks and optional direct BIOS checks on protected cpmsim."""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import rom_bios_setup as bios
from build_ccp import assemble
from fdf_format import select_fdf
from run_validation_rom import (CATALOG, ROM_START, SUITE, catalog_for, disks_at,
                                prove_guard_primitives, sha, stack_measurements, verified_boot)
from test_z80pack_rom_storage import FIXTURES, digest, put

BASE = FIXTURES.parents[2] / "docs/engineering/evidence/2026-12-14-cpmsim-rom"
PROBE = FIXTURES / "rom-disk-tables.mac"
CARDS = {
    "0424": "empty_B,seed_C,return_B",
    "0425": "seed_C,repeat_C",
    "0426": "empty_B,final_B",
    "0427": "return_B,closed_B,deleted_B",
    "0431": "empty_B,seed_C",
    "0432": "empty_B,seed_C,return_B",
    "0433": "return_B,changed_B,restored_B,final_B",
}
SCRIPT = r'''set timeout 30
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
set name [lindex $argv 1]
expect_before timeout {exit 1} eof {exit 1} -exact "$name FAIL" {exit 1}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
send -s -- "D:$name\r"
expect -exact "$name COMPLETE"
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


def extent(g, name, blocks, records, user=0):
    width = 1 if g.dsm < 256 else 2
    pointers = b"".join(b.to_bytes(width, "little") for b in blocks)
    return bytes([user]) + name + bytes([0, 0, 0, records]) + pointers.ljust(16, b"\0")


def fixture(g, entry, blocks, data):
    """Place a single extent using the FDF's physical sector order."""
    raw = bytearray(b"\xe5" * g.image_bytes)
    slots = g.raw_record_map()

    def write(record, payload):
        track, sector = divmod(g.reserved_records + record, g.spt)
        start = track * g.raw_track_bytes + slots[sector] * 128
        raw[start:start+len(payload)] = payload

    write(0, entry)
    for i in range(0, len(data), 128):
        block, offset = divmod(i, g.block_bytes)
        write(blocks[block] * (g.block_bytes // 128) + offset // 128, data[i:i+128])
    return bytes(raw)


def seeded(g):
    # Cross the byte boundary and exercise the final legal bit, even for
    # the large geometry where allocation pointers are little-endian words.
    blocks = (7, 8, g.dsm)
    data = b"".join(bytes([i]) * g.block_bytes for i in (1, 2, 3))
    entry = extent(g, b"SEED    DAT", blocks, len(data) // 128)
    return fixture(g, entry, blocks, data), data


def check_deleted(g, raw):
    entry = (g.reserved_records + g.raw_record_map()[0]) * 128
    width = 1 if g.dsm < 256 else 2
    block = int.from_bytes(raw[entry+16:entry+16+width], "little")
    if not g.directory_blocks <= block <= g.dsm:
        raise AssertionError("invalid deleted allocation")
    deleted = extent(g, b"LIVE    DAT", [block], 1, 0xe5)
    if raw != fixture(g, deleted, [block], bytes(range(128, 0, -1))):
        raise AssertionError("B differs from the expected deleted one-record file")
    return block


def observations(text, g, live):
    dpb = g.binding(1)[1:16]
    changed = bytearray(dpb)
    changed[13] ^= 1

    def vector(*blocks):
        result = bytearray((g.dsm + 8) // 8)
        result[:2] = bytes((g.al0, g.al1))
        for block in blocks:
            result[block // 8] |= 128 >> (block % 8)
        return bytes(result)

    expected = []
    for phase, alv in (("empty_B", vector()), ("seed_C", vector(7, 8, g.dsm)),
                       ("return_B", vector()), ("closed_B", vector(live)),
                       ("deleted_B", vector()), ("repeat_C", vector(7, 8, g.dsm)),
                       ("final_B", vector())):
        expected.extend([(phase, "DPB", dpb), (phase, "ALV", alv)])
        if phase == "return_B":
            expected.extend([("changed_B", "DPB", changed), ("restored_B", "DPB", dpb)])
    rows = [line.split() for line in text.splitlines() if line.startswith(("DPB ", "ALV "))]
    if len(rows) != len(expected) or text.count("TABLES COMPLETE") != 1 or "TABLES FAIL" in text:
        raise AssertionError("incomplete or duplicate table evidence")
    result = {}
    for (phase, table, data), (kind, pointer, value) in zip(expected, rows):
        if (kind != table or value != data.hex().upper()
                or not re.fullmatch("[0-9A-F]{4}", pointer)
                or not 0 < int(pointer, 16) <= 0x10000 - len(data)):
            raise AssertionError(f"{phase} {table}: got {kind} {pointer} {value}, expected {data.hex()}")
        result.setdefault(phase, {})[kind] = [pointer, value]
    return result


def readback(disk, name):
    work = disk.parent.parent
    target = work / ("readback-" + name)
    subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default",
                    str(disk), "0:" + name, str(target)], cwd=work, check=True)
    return target.read_bytes()


def prepare_tables(g, disks):
    raw, data = seeded(g)
    c = disks / "drivec.dsk"
    c.write_bytes(raw)

    if readback(c, "SEED.DAT") != data:
        raise AssertionError("independent C extent readback failed")
    size = (g.dsm + 8) // 8
    source_text = PROBE.read_text().replace("@SIZE@", str(size))
    source_text = source_text.replace("@DPB@", ",".join(map(str, g.binding(1)[1:16])))
    return source_text


def session(image, simulator, work, baseline, command, prepare, writable, script=SCRIPT,
            install_drive="d"):
    manifest, boot = verified_boot(image)
    source = image / "rom-disks"
    original = disks_at(source)
    for key, value in (("source_disks", original), ("image_sha256", manifest["sha256"]),
                       ("hex_sha256", digest(boot)), ("simulator_sha256", sha(simulator))):
        if value != baseline[key]:
            raise ValueError(f"{image}: returning baseline mismatch for {key}")
    fmt = json.loads((image / "boot-format.json").read_text())
    g = select_fdf(Path(fmt["fdf"]), fmt["format"])
    if any(original[f"drive{x}.dsk"] != digest(b"\xe5" * g.image_bytes) for x in "bcd"):
        raise ValueError("expected blank development media")
    disks = work / "disks"
    disks.mkdir(parents=True)
    for name in original:
        shutil.copyfile(source / name, disks / name)
    shutil.copyfile(image / "diskdefs", work / "diskdefs")
    source_text = prepare(g, disks)
    name = command + ".COM"
    if isinstance(source_text, bytes):
        program = source_text
    else:
        program = assemble(Path.home() / "bin/z80asm", source_text, work / name,
                           work / (command.lower() + ".lst"), 0x100)
    target = disks / f"drive{install_drive}.dsk"
    put(target, name, program)
    if readback(target, name) != program:
        raise AssertionError("incorrect installed probe")
    initial = disks_at(disks)
    (work / "rom-boot.hex").write_bytes(boot)
    (work / "test.exp").write_text(script)
    env = dict(os.environ, CPMSIM_ROM_START=ROM_START)
    env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
    transcript = work / "transcript.bin"
    with transcript.open("wb") as stream:
        subprocess.run(["expect", "test.exp", str(simulator), command], cwd=work, env=env,
                       stdout=stream, stderr=subprocess.STDOUT, timeout=90, check=True)
    text = transcript.read_bytes().decode("ascii", errors="replace").replace("\r", "")
    final = disks_at(disks)
    if ("System halted" not in text or (work / "rom-boot.hex").read_bytes() != boot
            or verified_boot(image) != (manifest, boot) or original != disks_at(source)
            or sha(simulator) != baseline["simulator_sha256"]):
        raise AssertionError("session exit or input integrity failure")
    if any(final[k] != initial[k] for k in initial if k not in writable):
        raise AssertionError("unexpected change outside scratch media")
    report = dict(command=install_drive.upper() + ":" + command, exit_status=0, format=g.name,
                  program_sha256=digest(program), transcript_sha256=sha(transcript),
                  initial=initial, final=final,
                  stack_free={k: v["margin"] for k, v in stack_measurements(text).items()})
    return g, text, report


def run(image, simulator, work, baseline):
    g, text, report = session(image, simulator, work, baseline, "TABLES", prepare_tables,
                              {"driveb.dsk"})
    live = check_deleted(g, (work / "disks/driveb.dsk").read_bytes())
    return dict(report, dsm=g.dsm, alv_bytes=(g.dsm + 8) // 8, live_block=live,
                tables=observations(text, g, live))


def supplement(catalog, history, output, cards, *, ccp_cards=(), entry_cards=(), extra_owners=None):
    owners = dict(extra_owners or {})
    if owners.keys() - cards.keys():
        raise ValueError("owner supplied for uncontrolled card")
    for name, group in (("CCPTEST.COM", ccp_cards), ("ENTRYTST.COM", entry_cards)):
        if owners.keys() & set(group):
            raise ValueError("ambiguous controlled card owner")
        owners.update(dict.fromkeys(group, name))
    ledger = BASE / "rom-returning-cards.tsv"
    if sha(ledger) != history["combined_cards_sha256"]:
        raise ValueError("returning ledger changed")
    with ledger.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    if [row["ledger_entry"] for row in rows] != sorted(catalog):
        raise ValueError("incomplete or duplicate historical cards")
    counts = Counter()
    fields = ["ledger_entry", "executable", "classification", "selected_profile_ids"]
    with (output / "cards.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(fields + ["returning", "combined", "controlled_phases"])
        for row in rows:
            card = row["ledger_entry"]
            if any(row[k] != catalog[card][k] for k in fields):
                raise ValueError(f"catalog mismatch at {card}")
            status = row["status"]
            if card in cards:
                owner = owners.get(card, "BIOSTEST.COM")
                if (row["executable"], row["classification"], status) != (owner, "REQUIRED", "-"):
                    raise ValueError(f"unexpected controlled card {card}")
                status = "PASS_CONTROLLED"
            if row["classification"] == "REQUIRED":
                counts[status] += 1
            writer.writerow([row[k] for k in fields] + [row["status"], status, cards.get(card, "")])
    expected = {"P": 273, "PASS_CONTROLLED": len(cards), "-": 95 - len(cards),
                "NOT_CAPTURED": 62}
    if counts != expected:
        raise AssertionError(f"unexpected required coverage {counts}")
    return dict(counts)


def qualify(images, simulator, suite, output, direct=False):
    record = BASE / "rom-returning.json"
    history = json.loads(record.read_text())
    catalog = catalog_for(suite)
    baselines = history["runs"]
    if set(images) != set(baselines):
        raise ValueError("need all three returning image sets")
    output.mkdir(parents=True, exist_ok=False)
    guard = output / "guard"
    guard.mkdir()
    prove_guard_primitives(simulator, guard)
    runs = {}
    for name, image in images.items():
        base = baselines[name]
        if base["suite_revision"] != SUITE or base["catalog_sha256"] != sha(suite / CATALOG):
            raise ValueError("different suite or catalog")
        runs[name] = run(image, simulator, output / name, base)
        print(name, "PASS", runs[name]["stack_free"])
    cards = dict(CARDS)
    if direct:
        for name, image in images.items():
            work = output / name / "bios"
            g, text, result = session(image, simulator, work, baselines[name], "SETUP",
                                      bios.prepare, {"driveb.dsk", "drivec.dsk"})
            result.update(bios.observations(text, g, work / "disks"))
            runs[name]["bios"] = result
            print(name, "BIOS PASS", result["stack_free"])
        cards.update(bios.CARDS)
    counts = supplement(catalog, history, output, cards)
    report = dict(scope="Controlled protected Fn 27/31 supplement", baseline_sha256=sha(record),
                  probe_sha256=sha(PROBE), runner_sha256=sha(Path(__file__)),
                  simulator_sha256=sha(simulator), cards_sha256=sha(output / "cards.tsv"),
                  required=counts, controlled_phases=cards, runs=runs)
    if direct:
        report.update(scope="Controlled protected Fn 27/31 and BIOS disk setup",
                      bios_probe_sha256=sha(bios.PROBE), bios_verifier_sha256=sha(Path(bios.__file__)))
    path = output / ("rom-bios.json" if direct else "rom-tables.json")
    path.write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--bios", action="store_true", help="also run direct BIOS cases 0449 and 0450")
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve(), args.bios)
