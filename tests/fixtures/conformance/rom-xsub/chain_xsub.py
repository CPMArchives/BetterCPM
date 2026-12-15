"""Exercise failed second RSX loads while original XSUB owns CALL 5."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import chain
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

BEFORE = ["RSX LOAD TEST"]
ACTIVE = ["DIR $$$.SUB", "STAT MEM", "B:CHAIN", "SVCTEST", "STAT MEM"]
AFTER = ["SVCTEST", "STAT MEM", "RSX UNLOAD TEST", "STAT MEM"]
COMMANDS = BEFORE + ["B:SUBMIT B:RUN42"] + ACTIVE + ["B:IN42"] + AFTER + ["B:LAST42 CONSOLE"]
SCRIPT = matrix.POSITIVE.replace(ccp.START, ccp.START + chain.lines(BEFORE))
SCRIPT = SCRIPT.replace(chain.lines(ACTIVE[:1]), chain.lines(ACTIVE))
SCRIPT = SCRIPT.replace(chain.lines(COMMANDS[-1:]), chain.lines(AFTER + COMMANDS[-1:]))


def exercise(image, observer, base, files, work, profile, case):
    ids, lengths, old, _ = profile
    gap = 64 if old & 255 == 0x46 else 0
    bare = old - gap
    gate = bare - chain.TEST
    page = gate - 0xa06

    def install(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        shutil.copyfile(disks / A_DISK, work / "configured.dsk")
        source = chain.probe(disks, gate, old + 3 - chain.TEST, case, hook=True)
        data = capacity.assemble_probe(work, "CHAIN", source)
        disk = disks / "driveb.dsk"
        tables.put(disk, "CHAIN.COM", data)
        if tables.readback(disk, "CHAIN.COM") != data:
            raise AssertionError("wrong mixed probe")
        return submit.prepare(disks, "dri", files)

    g, _, report = tables.session(image, observer, work, base, "LAST42", install,
                                  {A_DISK}, SCRIPT, install_drive="b")
    (load, stream, search, first, result, service, second, manual, released,
     native, unload, final, console) = ownership.frames(work, COMMANDS)
    matrix.check_positive([stream, search, manual, console])
    if (load != b"\r" or unload != b"\r" or result != chain.INTACT + b"\r\n(xsub active)\r"
            or service != chain.SERVICE or released != chain.SERVICE or first != second):
        raise AssertionError(f"wrong mixed failure result in {work}: {result!r} {service!r}")
    for data, hooked, size in ((first, True, chain.TEST), (native, False, chain.TEST), (final, False, 0)):
        qualify.memory(data, capacity.ROM, hooked, size, lengths=lengths, gap=gap)
    submit.check_media(g, work / "configured.dsk", work / "disks" / A_DISK, "native")

    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    normal, test = f"owner {bare:04X} 00", f"owner {gate:04X} 00"
    active = f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {gate:04X}"
    # The submitted IN42 and FINAL both run under XSUB. DIR is built
    # into the CCP. The explicit IN42 is the last hooked transient.
    hooked = 2 + (len(ACTIVE) - 1) + 1
    owners = [normal] + [test]*3 + [active]*hooked + [test]*3 + [normal]*3
    vectors = {normal: f"F1A7 {bare:04X}", test: f"F1A7 {gate:04X}", active: f"{page+47:04X} {page+6:04X}"}
    entries = [vectors[o] for o in owners]
    warms = entries[1:]
    # DRI restores WBOOT first. The worker then restores the TEST gateway.
    warms[3 + hooked] = f"F1A7 {page+6:04X}"
    if (matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != entries
            or [r[5:] for r in rows if r.startswith("warm ")] != warms
            or [r for r in rows if r.startswith("returned ")] != ["returned 7 42415443483432", "returned 6 4D414E55414C"]):
        raise AssertionError(f"wrong mixed ownership or input in {work}")
    return dict(probe_sha256=sha(work / "CHAIN.COM"), transcript_sha256=report["transcript_sha256"],
                trace_sha256=sha(trace), stack_free=report["stack_free"])


def main(prototype, output):
    image = prototype / "source/build/pair"
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observer))
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]
            or reference["runs"]["pair"]["system_disk_sha256"] != base["source_disks"][A_DISK]
            or any(tables.digest(data) != reference["files"][k] for k, data in files.items())):
        raise ValueError("wrong --restore export or DRI utilities")
    output.mkdir(parents=True)

    def run(profile):
        label = "".join(map(str, profile[0]))
        result = {case: exercise(image, observer, base, files, output / label / case, profile, case)
                  for case in ("missing", "rejected")}
        print(label, "PASS", flush=True)
        return label, result

    profiles = [p for p in matrix.profiles() if p[2] & 255 in (6, 0x46)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run, profiles))
    if len(results) != 16:
        raise AssertionError("missing XSUB settings")
    sources = [Path(__file__), chain.SOURCE, chain.REFERENCE, Path(chain.__file__),
               Path(matrix.__file__), Path(ownership.__file__), Path(qualify.__file__)]
    record = dict(inputs={p.name: sha(p) for p in sources}, profiles=results)
    (output / "chain-xsub.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
