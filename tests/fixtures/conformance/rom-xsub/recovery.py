"""Verify D506h warm reconstruction in a private cpmsim recovery export."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import matrix
import ownership
from matrix import A_DISK, capacity, ccp, retry, sha, tables

# The original stale probe sets a mismatched saved WBOOT. Also make
# it equal the real WBOOT, with a stale BDOS and a stale saved ceiling.
MATCHING = ownership.STALE.replace("LD HL,0\n", """LD HL,0D006H
        LD (0050H),HL
        LD HL,(1)
""")


def stale(image, binary, work, base, case):
    loaded = case == "loaded"
    flag = int(case != "inactive")
    code = MATCHING if case == "matching" else ownership.STALE
    commands = ["B:STALE", "RSX LIST", "STAT MEM", "STAT MEM"]
    if loaded:
        commands = ["RSX LOAD TEST"] + commands + ["SVCTEST", "RSX UNLOAD TEST", "STAT MEM"]
    script = ccp.START + "".join("line {" + cmd + "} A\n" for cmd in commands)
    script += ccp.STOP.removeprefix("line A: A\n")
    _, _, report = tables.session(image, binary, work, base, "STALE",
                                  lambda g, d: code.replace("@FLAG@", str(flag)),
                                  {A_DISK} if loaded else set(), script, install_drive="b")
    outputs = ownership.frames(work, commands)
    if loaded:
        load, probe, listing, first, second, service, unload, final = outputs
        if (load != b"\r" or unload != b"\r" or
                service != b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r"):
            raise AssertionError("lost native TEST service")
        ownership.memory(final, 0)
        expected = b"\r\nTEST : BDOS 255\r\nTPA available: 51K\r\n\r"
        owners = [ownership.NORMAL] + [ownership.TEST]*6 + [ownership.NORMAL]*2
    else:
        probe, listing, first, second = outputs
        expected = b"\r\nNo RSXs loaded\r\n\r\nTPA available: 53K\r\n\r"
        owners = [ownership.NORMAL]*5
    if probe != b"\r" or listing != expected or first != second:
        raise AssertionError(f"unexpected stale-state response: {probe!r} {listing!r}")
    ownership.memory(first, 1536 if loaded else 0)
    return report, owners


def probes(disks):
    source = (matrix.HERE / "mixed.mac").read_text()
    code = capacity.assemble_probe(disks.parent, "MIXED", source)
    if len(code) > 256:
        raise AssertionError("first page overflow")
    data = code.ljust(256, b"\0") + bytes((i >> 8) ^ (i & 255) for i in range(512, 0xc500))
    disk = disks / "driveb.dsk"
    for name, size in (("MIXED.COM", 50176), ("EXCESS.COM", 50304)):
        content = data.ljust(size, b"\xa5")
        tables.put(disk, name, content)
        if len(content) != size or tables.readback(disk, name) != content:
            raise AssertionError("incorrect mixed boundary media")


def check(image, simulator, observed, files, output, *, direct=False):
    base = retry.inputs(image, simulator)
    cases = {}
    for case in ("inactive", "stale", "matching", "loaded", "mixed"):
        reports = []
        for mode, binary in (("protected", simulator), ("observed", observed)):
            work = output / case / mode
            args = image, binary, work, dict(base, simulator_sha256=sha(binary))
            if case == "mixed":
                report, owners = ownership.mixed(*args, files, probes=probes, direct=direct)
            else:
                report, owners = stale(*args, case)
            reports.append(report)
        stock, watched = reports
        for key in ("initial", "final", "stack_free", "program_sha256"):
            if stock[key] != watched[key]:
                raise AssertionError(f"observer changed {case} {key}")
        trace = work / "submit.trace"
        rows = trace.read_text().splitlines()
        vectors = {ownership.NORMAL: "F1A7 D506", ownership.TEST: "F1A7 CF06", ownership.ACTIVE: "C52F C506"}
        if matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != [vectors[o] for o in owners]:
            raise AssertionError(f"wrong {case} owner or vector sequence: {matrix.owner_rows(rows)}")
        cases[case] = dict(program_sha256=stock["program_sha256"], initial_a=stock["initial"][A_DISK],
                           final_a=stock["final"][A_DISK], stack_free=stock["stack_free"], owners=owners,
                           trace_sha256=sha(trace), transcript_sha256=stock["transcript_sha256"],
                           observed_transcript_sha256=watched["transcript_sha256"])
        print(image.name, case, "PASS", flush=True)
    return cases


def compare_profile(image, simulator, observed, files, root, previous, profile):
    ids, lengths, gate, maximum = profile
    label = "".join(map(str, ids))
    dest = root / label
    if list(lengths) != previous["lengths"] or list(ids) != previous["choices"]:
        raise AssertionError("profile mismatch")
    logs = {}
    for name, size in (("bare", 0), ("test_rsx", 1536)):
        result = matrix.boundary(image, simulator, dest / name, ids, lengths, gate, maximum, size)
        logs[name] = result.pop("log_sha256")
        if result != {k: v for k, v in previous[name].items() if k != "log_sha256"}:
            raise AssertionError(f"{label}: changed {name} capacity, gateway bytes or stack margins")
    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observed))
    result = matrix.installation(image, observed, dest / "dri", ids, gate, files, base)
    if result["outcome"] != previous["dri"]["outcome"]:
        raise AssertionError(f"{label}: changed DRI installation decision")
    print(label, result["outcome"], flush=True)
    return label, dict(logs, **result)


def main(prototype, output, *, alignment=None, restore=False):
    previous = json.loads(matrix.RECORD.read_text())
    prior_matrix = matrix.RECORD.with_name("rom-xsub-matrix.json")
    prior_owners = matrix.RECORD.with_name("rom-xsub-ownership.json")
    prior_list = matrix.RECORD.with_name("rom-xsub-list.json")
    baseline = json.loads(prior_matrix.read_text())
    original = json.loads(prior_owners.read_text())["cases"]["stale"]
    diagnostic = json.loads(prior_list.read_text())
    receipt = prototype / "rom-xsub.json"
    lifecycle = json.loads(receipt.read_text())
    build = prototype / "source/build"
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observed = prototype / "observer/cpmsim/cpmsim"
    files = {name: (prototype / "pair/observed" / name).read_bytes()
             for name in ("SUBMIT.COM", "XSUB.COM", "IN42.COM")}
    if (Path(capacity.__file__).resolve().parent != (prototype / "source/tools").resolve()
            or diagnostic["ownership_sha256"] != sha(prior_owners)
            or baseline["prototype_sha256"] != sha(matrix.RECORD)
            or previous["revision"] != lifecycle["revision"]
            or sha(simulator) != lifecycle["simulator_sha256"]
            or sha(observed) != lifecycle["observed_sha256"]
            or any(tables.digest(data) != previous["files"][name] for name, data in files.items())):
        raise ValueError("wrong recovery export or reference files")
    inputs = [matrix.HERE / name for name in ("matrix.py", "ownership.py", "qualify.py", "mixed.mac",
                                               "recovery.py", "recovery.patch")]
    inputs += [prior_matrix, prior_owners, prior_list]
    scope = "Private D506h recovery experiment only"
    if alignment:
        inputs += [matrix.HERE / "alignment.py", matrix.HERE / "alignment.patch"]
        scope = "Private alignment experiment, no complete record sacrificed"
    if restore:
        sizes = {name: (build / "system" / (name + ".bin")).stat().st_size
                 for name in ("rsxloader", "r3cache", "r3commit")}
        if sizes != {"rsxloader": 1000, "r3cache": 2886, "r3commit": 1011}:
            raise ValueError(f"unexpected transaction build {sizes}")
        inputs.append(matrix.HERE / "restore.patch")
        scope = "Private cpmsim export with failed first-load gateway restoration"
    report = dict(scope=scope, source=previous["revision"],
                  inputs={p.name: sha(p) for p in inputs}, lifecycle_sha256=sha(receipt),
                  stale_script_sha256=diagnostic["script_sha256"], images={})
    if restore:
        report["transaction_bytes"] = sizes
    output.mkdir(parents=True)
    for name in ("pair", "pair692", "full692"):
        image = build / name
        evidence = lifecycle["runs"][name]
        base = retry.inputs(image, simulator)
        if (base["source_disks"][A_DISK] != evidence["system_disk_sha256"]
                or base["source_disks"][A_DISK] == previous["runs"][name]["system_disk_sha256"]
                or base["image_sha256"] != previous["runs"][name]["image_sha256"]
                or evidence["pds_bytes"] != (1726 if alignment else 1712) or evidence["ccp_bytes"] != 6630):
            raise ValueError("unexpected image or component size")
        cases = check(image, simulator, observed, files, output / name)
        if (cases["stale"]["program_sha256"] != original["program_sha256"]
                or sha(output / name / "stale/protected/test.exp") != diagnostic["script_sha256"]):
            raise ValueError("wrong stale-state reproducer")
        report["images"][name] = dict(cases=cases, worker_sha256=sha(image / "rom/rom-pds.bin"),
                                      stat_sha256=sha(image / "rom/STAT.COM"))
    profiles = list(matrix.profiles())
    if len(profiles) != 32 or len(baseline["runs"]) != 32:
        raise ValueError("missing PDS profiles")
    # Each independent boot has its own disk copies, assembler and trace directory.
    def compare(pair):
        run = alignment or compare_profile
        kwargs = {"restore": restore} if alignment else {}
        return run(build / "pair", simulator, observed, files, output / "profiles", *pair, **kwargs)

    with ThreadPoolExecutor(max_workers=3) as pool:
        report["profiles"] = dict(pool.map(compare, zip(baseline["runs"], profiles)))
    results = report["profiles"]
    accepted = sum(row["outcome"] == "BATCH42 and release" for row in results.values())
    moved = sum("gap" in row for row in results.values())
    if (len(results), accepted, moved) != ((32, 16, 12) if alignment else (32, 4, 0)):
        raise AssertionError("unexpected profile coverage")
    name = "alignment.json" if alignment else "recovery.json"
    (output / name).write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS three disk sets, 32 profiles, {moved} moved, {accepted} XSUB installations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
