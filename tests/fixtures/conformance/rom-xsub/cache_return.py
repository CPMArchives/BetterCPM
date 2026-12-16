"""Check a rejected two-provider unload before warm boot in the private cpmsim export."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import chain
import chain_control as control
import chain_remove as remove
import matrix
import ownership
from matrix import A_DISK, capacity, ccp, retry, sha, tables

SOURCE = matrix.HERE / "cache_return.mac"
# Each row gives a command and any A and B snapshots to take on return.
STEPS = [("RSX LOAD TEST",), ("B:APPEND", "both", "loaded-b"),
         ("B:DROPFILE", "deleted-a", "deleted-b"), ("B:HIDE", "hidden"),
         ("B:REJECT", "rejected", "rejected-b"), ("B:PROVE", "checked"),
         ("B:RESTORE", "restored"), ("RSX UNLOAD TEST", "hello"),
         ("B:PROVE",), ("RSX UNLOAD HELLO",)]
COMMANDS = [row[0] for row in STEPS]


def lines(steps):
    result = ""
    for cmd, *snapshots in steps:
        result += chain.lines([cmd])
        for disk, name in zip((A_DISK, remove.B_DISK), snapshots):
            result += f"file copy disks/{disk} {name}.dsk\n"
    return result


def script():
    return ccp.START + lines(STEPS) + ccp.STOP.removeprefix("line A: A\n")


def put_files(disk, files):
    for name, data in files.items():
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"wrong {name} on {disk}")


def prepare(g, disks, ids, *, hook):
    work = disks.parent
    capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
    shutil.copyfile(disks / A_DISK, work / "configured.dsk")
    disk = disks / remove.B_DISK
    files = {"HELLO.RSX": remove.tagged(tables.readback(disks / A_DISK, "HELLO.RSX"))}
    for name, code in (("DROPFILE", remove.DROPFILE), ("PROVE", control.PROVE),
                       ("HIDE", remove.rename_cache("RSC", "TMP")),
                       ("RESTORE", remove.rename_cache("TMP", "RSC")),
                       ("REJECT", SOURCE.read_text().replace("@HOOK@", str(int(hook))))):
        files[name + ".COM"] = capacity.assemble_probe(work, name, code)
    put_files(disk, files)


DIRECT = (b"\r\n" + remove.TAGGED + b"\r\n") * 2 + b"UNLOAD FFh TEST AND HELLO 5253h\r\n"
PROOF = remove.PROOF.replace(remove.GREETING, remove.TAGGED)


def exercise(image, observer, base, work, profile):
    ids, _, old, _ = profile
    bare = old - (64 if old & 255 == 0x46 else 0)

    def install(g, disks):
        prepare(g, disks, ids, hook=False)
        return control.APPEND

    g, _, report = tables.session(image, observer, work, base, "APPEND", install,
                                  {A_DISK, remove.B_DISK}, script(), install_drive="b")
    expected = [b"\r", b"\r", b"B0 SOURCE REMOVED\r\n\r", b"RENAMED TMP\r\n\r", DIRECT + b"\r",
                PROOF, b"RENAMED RSC\r\n\r", b"\r", PROOF, b"\r"]
    frames = ownership.frames(work, COMMANDS)
    if frames != expected:
        raise AssertionError(f"wrong return or retry in {work}: {frames!r}")
    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    gates = [bare, bare-chain.TEST] + [bare-control.BOTH]*6 + [bare-remove.HELLO]*2 + [bare]
    vectors = [f"F1A7 {v:04X}" for v in gates]
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"unexpected gateway or warm boot in {work}")
    disks = remove.check_cache(g, work, "retry")
    disks.update(remove.check_deletion(g, work, report["initial"][remove.B_DISK]))
    disks["hidden"] = sha(work / "hidden.dsk")
    return dict(trace_sha256=sha(trace), transcript_sha256=report["transcript_sha256"],
                stack_free=report["stack_free"], disks=disks)


def inputs(prototype):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    image = prototype / "source/build/pair"
    reference = json.loads(chain.REFERENCE.read_text())
    base = retry.inputs(image, simulator)
    prior = reference["runs"]["pair"]
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]
            or base["source_disks"][A_DISK] != prior["system_disk_sha256"]
            or base["image_sha256"] != prior["image_sha256"] or base["hex_sha256"] != prior["hex_sha256"]):
        raise ValueError("wrong simulator or --restore export")
    return image, observer, dict(base, simulator_sha256=sha(observer)), reference


def main(prototype, output):
    image, observer, base, _ = inputs(prototype)
    output.mkdir(parents=True)
    files = [Path(__file__), SOURCE, chain.REFERENCE, Path(remove.__file__), Path(control.__file__),
             Path(chain.__file__), Path(matrix.__file__), Path(ownership.__file__)]

    def run(profile):
        label = "".join(map(str, profile[0]))
        row = exercise(image, observer, base, output / label, profile)
        print(label, "PASS", flush=True)
        return label, row

    with ThreadPoolExecutor(max_workers=4) as pool:
        profiles = dict(pool.map(run, matrix.profiles()))
    if len(profiles) != 32:
        raise AssertionError("incomplete profile coverage")
    record = dict(inputs={p.name: sha(p) for p in files}, system_disk_sha256=base["source_disks"][A_DISK],
                  observer_sha256=sha(observer), profiles=profiles)
    (output / "cache-return.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
