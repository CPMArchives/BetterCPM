"""Check a surviving TEST provider after a failed append in the private --restore export."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

SOURCE = matrix.HERE / "chain.mac"
REFERENCE = matrix.RECORD.with_name("rom-xsub-restore-lifecycle.json")
TEST = 1536
SERVICE = b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r"
INTACT = b"TEST 5253h BEFORE AND AFTER\r\n"
COMMANDS = ["RSX LOAD TEST", "SVCTEST", "STAT MEM", "B:CHAIN", "SVCTEST", "STAT MEM",
            "RSX LIST", "RSX UNLOAD TEST", "SVCTEST", "RSX LIST", "STAT MEM"]


def lines(commands):
    return "".join("line {" + name + "} A\n" for name in commands)


def probe(disks, gate, low, case, hook=False):
    marker = 0
    if case == "rejected":
        # Use a different name from the running provider. A duplicate
        # TEST request would succeed without opening the damaged file.
        hello = bytearray(tables.readback(disks / A_DISK, "HELLO.RSX"))
        if hello[:5] != b"BRSX\x02" or hello[32:40] != b"HELLO   " or len(hello) <= 512:
            raise AssertionError("wrong HELLO carrier")
        hello[512] ^= 0x80
        marker = hello[512]
        disk = disks / "driveb.dsk"
        tables.put(disk, "HELLO.RSX", bytes(hello))
        if tables.readback(disk, "HELLO.RSX") != hello:
            raise AssertionError("wrong B0 rejection fixture")
    code = SOURCE.read_text()
    for key, value in (("GATE", gate), ("LOW", low), ("REJECT", case == "rejected"),
                       ("HOOK", hook), ("MARK", marker)):
        code = code.replace("@" + key + "@", str(int(value)))
    return code


def check(work, commands, lengths, maximum, gap, fixed):
    outputs = ownership.frames(work, commands)
    if "B:CHAIN" in commands and outputs.pop(3) != INTACT + b"\r":
        raise AssertionError(f"failed in-caller check in {work}")
    load, first, before, second, after, listing, unload, absent, empty, bare = outputs
    if not (load == unload == b"\r" and first == second == SERVICE and before == after
            and listing == f"\r\nTEST : BDOS 255\r\nTPA available: {(maximum-TEST)//1024}K\r\n\r".encode()
            and absent == b"Function 182 TEST failed\r\n\r"
            and empty == f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()):
        raise AssertionError(f"wrong provider or unload in {work}")
    qualify.memory(before, fixed, False, TEST, lengths=lengths, gap=gap)
    qualify.memory(bare, fixed, False, lengths=lengths, gap=gap)


def exercise(image, simulator, observer, base, root, profile, case):
    ids, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    bare = old - gap
    gate = bare - TEST
    commands = [c for c in COMMANDS if case != "control" or c != "B:CHAIN"]
    script = ccp.START + lines(commands) + ccp.STOP.removeprefix("line A: A\n")

    def prepare(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        return probe(disks, gate, old + 3 - TEST, case)

    def session(mode, binary):
        work = root / mode
        g, _, report = tables.session(image, binary, work, dict(base, simulator_sha256=sha(binary)),
                                      "CHAIN", prepare, {A_DISK}, script, install_drive="b")
        check(work, commands, lengths, maximum, gap, capacity.ROM)
        return g, report

    g, stock = session("protected", simulator)
    record = dict(probe_sha256=stock["program_sha256"], protected_sha256=stock["transcript_sha256"],
                  stack_free=stock["stack_free"])
    if case != "control":
        _, watched = session("observed", observer)
        if any(stock[k] != watched[k] for k in ("initial", "final", "program_sha256", "stack_free")):
            raise AssertionError(f"observer changed {root}")
        trace = root / "observed/submit.trace"
        rows = trace.read_text().splitlines()
        gates = [bare] + [gate] * commands.index("RSX UNLOAD TEST") + [bare] * 4
        vectors = [f"F1A7 {v:04X}" for v in gates]
        if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
                or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
            raise AssertionError(f"unexpected chain ownership in {root}")
        record.update(trace_sha256=sha(trace), observed_sha256=watched["transcript_sha256"])

    ram = root / "ram"
    disks = ram / "disks"
    shutil.copytree(root / "protected/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if submit.returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("wrong paired disk inputs")
    capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
    writes = {}

    def validate(_):
        check(ram, commands, lengths, maximum, gap, qualify.maps.RAM)
        writes[A_DISK] = sha(disks / A_DISK)

    control = submit.lookup.run_ram(simulator, ram, script, validate, expected_writes=writes)
    record["ram_sha256"] = control["transcript_sha256"]
    return record, dict(rom=stock["final"][A_DISK], ram=writes[A_DISK])


def main(prototype, output):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(REFERENCE.read_text())
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]):
        raise ValueError("wrong simulator or export")
    output.mkdir(parents=True)
    evidence = dict(inputs={p.name: sha(p) for p in (Path(__file__), SOURCE, REFERENCE,
                    matrix.HERE / "matrix.py", matrix.HERE / "ownership.py", matrix.HERE / "qualify.py")}, runs={})
    for name in ("pair", "pair692", "full692"):
        image = prototype / "source/build" / name
        base = retry.inputs(image, simulator)
        prior = reference["runs"][name]
        if (base["source_disks"][A_DISK] != prior["system_disk_sha256"]
                or base["image_sha256"] != prior["image_sha256"] or base["hex_sha256"] != prior["hex_sha256"]):
            raise ValueError(f"wrong --restore image for {name}")

        def run(profile):
            ids, _, old, _ = profile
            label = "".join(map(str, ids))
            result = {}
            for case in ("control", "missing", "rejected"):
                work = output / name / label / case
                report, final = exercise(image, simulator, observer, base, work, profile, case)
                if case == "control":
                    result["final_a"] = final
                elif final != result["final_a"]:
                    raise AssertionError(f"disk differs from clean unload in {work}")
                result[case] = report
            print(name, label, "PASS", flush=True)
            return label, result

        profiles = list(matrix.profiles())
        if name != "pair":
            # All four low-byte classes, including default and both PDS extremes.
            profiles = [profiles[i] for i in (0, 1, 16, 17, 31)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(pool.map(run, profiles))
        if len(results) != (32 if name == "pair" else 5):
            raise AssertionError("incomplete chain matrix")
        evidence["runs"][name] = dict(system_disk_sha256=base["source_disks"][A_DISK],
                                      ram_disk_sha256=base["ram"]["disks"][A_DISK], profiles=results)
    (output / "chain.json").write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
