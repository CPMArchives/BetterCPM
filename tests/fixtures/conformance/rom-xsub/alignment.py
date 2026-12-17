"""Measure no-record-loss alignment in the isolated cpmsim XSUB export."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

import matrix
import ownership
import qualify
import recovery
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

GAP = 64
TEST = 1536


def transitions(image, simulator, observed, work, ids, lengths, gate, maximum, files, base, *, restore, direct=False, gap=GAP, temporary=False):
    configured = work / "configured.dsk"

    def install(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        shutil.copyfile(disks / A_DISK, configured)
        return submit.prepare(disks, "dri", files)

    def lines(commands):
        return "".join("line {" + name + "} A\n" for name in commands)

    before = ["RSX LIST", "RSX LOAD MISSING", "RSX LIST", "RSX LOAD TEST", "RSX LIST", "SVCTEST", "STAT MEM"]
    during = ["DIR $$$.SUB", "STAT MEM", "SVCTEST"]
    after = ["STAT MEM", "RSX LIST", "SVCTEST", "RSX UNLOAD TEST", "RSX LIST", "STAT MEM"]
    script = matrix.POSITIVE.replace(ccp.START, ccp.START + lines(before))
    script = script.replace(lines(during[:1]), lines(during))
    script = script.replace("line {B:LAST42 CONSOLE}", lines(after) + "line {B:LAST42 CONSOLE}")
    g, _, report = tables.session(image, observed, work, base, "LAST42", install, {A_DISK},
                                  script, install_drive="b")
    commands = before + ["B:SUBMIT B:RUN42"] + during + ["B:IN42"] + after + ["B:LAST42 CONSOLE"]

    def check(directory, fixed):
        (empty, missing, again, load, listing, service, native, stream, search, active, hooked, manual,
         restored, listed, released, unload, final, bare, console) = ownership.frames(directory, commands)
        matrix.check_positive([stream, search, manual, console], direct=direct)
        if not (empty == again == final == f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()
                and missing == b"\r\nRSX module or profile error\r\n\r" and load == unload == b"\r"
                and listing == listed == f"\r\nTEST : BDOS 255\r\nTPA available: {(maximum-TEST)//1024}K\r\n\r".encode()
                and service == hooked == released == b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r"
                and restored == native):
            raise AssertionError(f"wrong RSX transition for {ids}: {empty!r} {missing!r} {listing!r}")
        for data, installed, size in ((native, False, TEST), (active, True, TEST), (bare, False, 0)):
            qualify.memory(data, fixed, installed, rsx=size, lengths=lengths, gap=gap)

        # TEST retires a native cache alongside the same five DRI queue records.
        return submit.check_media(g, directory / "configured.dsk", directory / "disks" / A_DISK, "native")

    media = check(work, capacity.ROM)
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if submit.returning.disks_at(disks) != {**report["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("wrong RAM control disks")
    capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
    shutil.copyfile(disks / A_DISK, ram / "configured.dsk")
    writes = {}

    def validate(_):
        check(ram, qualify.maps.RAM)
        writes[A_DISK] = sha(disks / A_DISK)

    control = submit.lookup.run_ram(simulator, ram, script, validate, expected_writes=writes)
    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    loaded = gate - TEST
    installer = (loaded & 0xff00) + 6 if temporary else loaded
    page = installer - 0xa06
    normal, test = f"owner {gate:04X} 00", f"owner {loaded:04X} 00"
    xsub = f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {loaded:04X}"
    owners = [normal]*4 + [test]*6 + [xsub]*5 + [test]*4 + [normal]*4
    vectors = {normal: f"F1A7 {gate:04X}", test: f"F1A7 {loaded:04X}", xsub: f"{page+47:04X} {page+6:04X}"}
    entries = [vectors[key] for key in owners]
    warms = entries[1:]
    # The preceding warm return still has the normal public target.
    owners[9] = f"owner {installer:04X} 00"
    entries[9] = f"F1A7 {installer:04X}"
    if not restore:
        # Reproduce the original temporary switch to the private tail.
        warms[1] = f"F1A7 {gate+GAP:04X}"
    # DRI releases WBOOT before the worker restores BDOS.
    release = len(owners) - owners[::-1].index(xsub) - 1
    warms[release] = f"F1A7 {page+6:04X}"
    inputs = [r for r in rows if r.startswith("returned ")]
    if (inputs != ["returned 7 42415443483432", "returned 6 4D414E55414C"]
            or matrix.owner_rows(rows, verify_chain=direct) != owners or matrix.entry_vectors(rows) != entries
            or [r.split(" ", 1)[1] for r in rows if r.startswith(("warm ", "ret "))] != warms):
        raise AssertionError(f"unexpected owner or vector after transition for {ids}")
    return dict(media=media, ram_transcript_sha256=control["transcript_sha256"],
                failed_load_warm=warms[1], next_entry=entries[2], trace_sha256=sha(trace),
                transcript_sha256=report["transcript_sha256"], stack_free=report["stack_free"])


def compare_profile(image, simulator, observed, files, root, previous, profile, *, restore=False):
    ids, lengths, old, maximum = profile
    if old & 255 != 0x46:
        return recovery.compare_profile(image, simulator, observed, files, root, previous, profile)
    if (list(lengths) != previous["lengths"] or list(ids) != previous["choices"]
            or previous["dri"]["outcome"] != "already present at 0179h"):
        raise AssertionError("wrong alignment control")
    label = "".join(map(str, ids))
    dest = root / label
    gate = old - GAP
    record = dict(gap=GAP, original=f"{old:04X}")
    for name, size in (("bare", 0), ("test_rsx", TEST)):
        result = matrix.boundary(image, simulator, dest / name, ids, lengths, old, maximum, size, gap=GAP)
        control = previous[name]
        if (int(result["gateway"], 16) != int(control["gateway"], 16) - GAP
                or result["gateway_and_next"][:6] != control["gateway_and_next"][:6]
                or any(result[key] != control[key] for key in ("accepted", "rejected", "stack_free"))):
            raise AssertionError(f"{label}: changed {name} jump target, capacity or stack margin")
        record[name] = result
    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observed))
    record.update(matrix.installation(image, observed, dest / "dri", ids, gate, files, base))
    record["transitions"] = transitions(image, simulator, observed, dest / "mixed", ids, lengths,
                                        gate, maximum, files, base, restore=restore)
    print(label, record["outcome"], "RSX transitions PASS", flush=True)
    return label, record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    recovery.main(args.prototype.resolve(), args.output.resolve(), alignment=compare_profile, restore=args.restore)
