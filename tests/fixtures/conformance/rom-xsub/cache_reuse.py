"""Check repeated TEST slot reuse with a surviving B0 HELLO on private cpmsim."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cache_gaps as gaps
import cache_occupied as occupied
from cache_occupied import A_DISK, ccp, chain, direct, matrix, payload, remove, sha, tables
from matrix import capacity

# The ten full layouts leave exactly two provider names. Also leave a spare
# above HELLO in 02 and two spares above HELLO in 0.
LAYOUTS = {**gaps.LAYOUTS, "234": (0, 1), "034": (1, 2), "014": (2, 3), "012": (3, 4), "0": (1, 2)}
BOTH = payload.control.BOTH
ABSENT = b"Function 182 TEST failed\r\n\r"

# Command, allocation on entry, expected console frame, optional A/B snapshots.
# Exercise removal of both the newest and the oldest provider after reuse.
def sequence(maximum):
    ordered = (f"\r\nHELLO : BDOS 198\r\nTEST : BDOS 255\r\n"
               f"TPA available: {(maximum-BOTH)//1024}K\r\n\r").encode()
    empty = f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()
    return [
        ("RSX LOAD TEST", 0, b"\r", "test"),
        ("B:APPEND", chain.TEST, b"\r", "both", "loaded-b"),
        ("B:DROPFILE", BOTH, b"B0 SOURCE REMOVED\r\n\r", "deleted-a", "deleted-b"),
        ("SVCTEST", BOTH, chain.SERVICE),
        ("B:PROVE", BOTH, direct.PROOF),
        ("RSX UNLOAD TEST", BOTH, b"\r", "hello"),
        ("SVCTEST", remove.HELLO, ABSENT),
        ("B:PROVE", remove.HELLO, direct.PROOF, "survivor"),
        ("RSX LOAD TEST", remove.HELLO, b"\r", "reloaded"),
        ("RSX LIST", BOTH, ordered),
        ("SVCTEST", BOTH, chain.SERVICE),
        ("B:PROVE", BOTH, direct.PROOF, "proved"),
        ("RSX UNLOAD TEST", BOTH, b"\r", "again"),
        ("SVCTEST", remove.HELLO, ABSENT),
        ("B:PROVE", remove.HELLO, direct.PROOF),
        ("RSX LOAD TEST", remove.HELLO, b"\r", "second"),
        ("RSX LIST", BOTH, ordered),
        ("SVCTEST", BOTH, chain.SERVICE),
        ("B:PROVE", BOTH, direct.PROOF),
        ("RSX UNLOAD HELLO", BOTH, b"\r", "solo"),
        ("SVCTEST", chain.TEST, chain.SERVICE),
        ("RSX UNLOAD TEST", chain.TEST, b"\r", "bare"),
        ("SVCTEST", 0, ABSENT),
        ("RSX LIST", 0, empty),
        ("STAT MEM", 0, None),
    ]


def exercise(image, observer, base, work, profile, key, control):
    ids, _, _, maximum = profile
    users = tuple(map(int, key))
    steps = [(cmd, *snapshots) for cmd, _, _, *snapshots in sequence(maximum)]
    script = ccp.START + payload.lines(steps) + payload.STOP
    g, _, report = tables.session(image, observer, work, base, "APPEND",
                                  lambda g, d: occupied.prepare(g, d, ids, None, control["disks"], users),
                                  {A_DISK, remove.B_DISK}, script, install_drive="b")
    return g, report


def check_execution(work, profile):
    _, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    steps = sequence(maximum)
    outputs = payload.ownership.frames(work, [s[0] for s in steps])
    if len(steps) != len(outputs):
        raise AssertionError(f"wrong frame count in {work}")
    for (cmd, _, expected, *_), frame in zip(steps, outputs):
        if cmd == "STAT MEM":
            payload.qualify.memory(frame, capacity.ROM, False, lengths=lengths, gap=gap)
        elif frame != expected:
            raise AssertionError(f"wrong {cmd} output in {work}: {frame!r}")

    # BYE enters through the bare gateway after the final warm boot.
    gates = [old-gap-s[1] for s in steps] + [old-gap]
    vectors = [f"F1A7 {v:04X}" for v in gates]
    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"wrong gateway, owner or warm boot in {work}")
    return sha(trace)


def check_media(g, work, key, initial, baseline):
    users = tuple(map(int, key))
    slots = LAYOUTS[key]
    if tuple(i for i in range(5) if i not in users)[:2] != slots:
        raise ValueError("wrong provider slots")
    # This verifies the initial allocation, both descriptors and carriers,
    # first TEST retirement and final disk independently of later reloads.
    _, hello_pos = occupied.allocation_positions(g, work, slots)
    disks = remove.check_deletion(g, work, initial[remove.B_DISK])
    if (any(disks[k] != baseline[k] for k in disks) or sha(work / "configured.dsk") != initial[A_DISK]):
        raise AssertionError(f"wrong starting image or B0 source in {work}")
    final = work / "disks" / A_DISK
    both = (work / "both.dsk").read_bytes()
    solo = bytearray(both)
    solo[hello_pos] = 0xe5
    hello = (work / "hello.dsk").read_bytes()
    expected = {"survivor": hello, "reloaded": both, "proved": both, "again": hello,
                "second": both, "solo": solo, "bare": final.read_bytes()}
    for stage, data in expected.items():
        if (work / (stage + ".dsk")).read_bytes() != data:
            raise AssertionError(f"wrong disk after {stage} in {work}")

    ranges = gaps.user_ranges(g, (work / "configured.dsk").read_bytes(), users)
    stages = ["configured", "test", "both", "deleted-a", "hello", *expected]
    paths = [work / (s + ".dsk") for s in stages] + [final]
    for path in paths:
        disk = path.read_bytes()
        for slot, parts in ranges.items():
            if any(disk[p:p+len(data)] != data for p, data in parts):
                raise AssertionError(f"user slot {slot} changed in {path}")
        disks[path.stem] = tables.digest(disk)
    for name, data in occupied.user_files(users).items():
        if tables.readback(final, name) != data:
            raise AssertionError(f"wrong final file {name} in {work}")
    return disks


def verify(g, work, profile, key, control, report):
    return dict(trace_sha256=check_execution(work, profile), stack_free=report["stack_free"],
                disks=check_media(g, work, key, report["initial"], control["disks"]))


def main(prototype, output, baseline, workers):
    image, observer, base, _ = direct.inputs(prototype)
    prior = json.loads(baseline.read_text())
    helpers = [direct.SOURCE, chain.REFERENCE, payload.PREVIOUS, *(Path(m.__file__) for m in
               (direct, payload.hooked, chain, payload.control, remove, matrix, payload.ownership, payload.qualify))]
    profiles = {"".join(map(str, p[0])): p for p in matrix.profiles()}
    if (any(sha(p) != prior["inputs"][p.name] for p in helpers)
            or prior["system_disk_sha256"] != base["source_disks"][A_DISK]
            or prior["observer_sha256"] != sha(observer)
            or len(profiles) != 32 or set(profiles) != set(prior["native"])):
        raise ValueError("wrong helpers, image, observer or PDS matrix")
    sources = [Path(__file__), Path(gaps.__file__), Path(occupied.__file__), Path(payload.__file__), baseline, *helpers]
    layouts = {}
    traces = {}
    output.mkdir(parents=True)

    def run(label):
        profile = profiles[label]
        control = prior["native"][label]
        work = output / key / label
        g, report = exercise(image, observer, base, work, profile, key, control)
        row = verify(g, work, profile, key, control, report)
        (work / "result.json").write_text(json.dumps(dict(row, transcript_sha256=report["transcript_sha256"]),
                                                     indent=2) + "\n")
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for key, (test, hello) in LAYOUTS.items():
            rows = dict(zip(profiles, pool.map(run, profiles)))
            for label, row in rows.items():
                if traces.setdefault(label, row["trace_sha256"]) != row["trace_sha256"]:
                    raise AssertionError(f"slot layout changed execution for {label} in {key}")
            margins = {k: min(r["stack_free"][k] for r in rows.values()) for k in ("loader", "system", "bdos")}
            layouts[key] = dict(test_slot=test, hello_slot=hello, passed=len(rows), stack_free=margins,
                                stable_sha256=tables.digest(json.dumps(rows, sort_keys=True).encode()))
            print(key, "PASS", flush=True)
    summary = dict(inputs={p.name: sha(p) for p in sources}, system_disk_sha256=prior["system_disk_sha256"],
                   observer_sha256=sha(observer), layouts=layouts)
    (output / "cache-reuse.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "output", "baseline"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.baseline.resolve(), args.workers)
