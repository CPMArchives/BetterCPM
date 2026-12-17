"""Verify TEST and HELLO recovery across all nonconsecutive slot pairs on private cpmsim."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cache_occupied as occupied
from matrix import A_DISK, capacity, sha, submit, tables

# Keys are the slot numbers occupied by unrelated users' files.
# Keep one spare name in the first case. Fill all five names in the other six.
LAYOUTS = {"02": (1, 3), "134": (0, 2), "124": (0, 3), "123": (0, 4),
           "024": (1, 3), "023": (1, 4), "013": (2, 4)}
COMMON = ("configured", "test", "both", "deleted-a", "damaged", "restored", "hello")
STAGES = {"native": COMMON + ("rejected", "checked"), "xsub": COMMON + ("submitted", "active", "released")}


def user_ranges(g, original, slots):
    """Resolve each user's actual directory entry and two logical records."""
    if g.dsm >= 256:
        raise ValueError("expected one-byte allocation entries")
    found, used = {}, set(range(g.directory_blocks))
    names = {f"$$RSX{i:02d} RSC".encode(): i for i in slots}
    for n in range(g.drm + 1):
        pos = submit.resident.offset(g, n // 4) + (n % 4) * 32
        entry = original[pos:pos+32]
        if entry[0] != 0 or entry[1:12] not in names:
            continue
        i = names[entry[1:12]]
        block = entry[16]
        if i in found or block in used or block > g.dsm or entry[15] != 2 or any(entry[17:]):
            raise AssertionError(f"unexpected extent for user file {i}")
        used.add(block)
        data = occupied.USER_FILES[i]
        first = block * (g.block_bytes // 128)
        found[i] = [(pos, entry)] + [(submit.resident.offset(g, first+j), data[128*j:128*(j+1)])
                                     for j in range(2)]
    if set(found) != set(slots):
        raise AssertionError("missing user file")
    return found


def verify_snapshots(g, work, family, slots):
    paths = [work / (stage + ".dsk") for stage in STAGES[family]] + [work / "disks" / A_DISK]
    ranges = user_ranges(g, paths[0].read_bytes(), slots)
    for path in paths:
        disk = path.read_bytes()
        for slot, parts in ranges.items():
            if any(disk[p:p+len(data)] != data for p, data in parts):
                raise AssertionError(f"slot {slot} changed in {path}")
    return len(paths)


def summarize(g, work, key, record):
    slots = tuple(map(int, key))
    test, hello = LAYOUTS[key]
    if [i for i in range(5) if i not in slots][:2] != [test, hello]:
        raise ValueError("incorrect expected provider slots")
    summary = dict(test_slot=test, hello_slot=hello, user_files=record["user_files"])
    for family in STAGES:
        rows = record[family]
        count = sum(verify_snapshots(g, work / family / label, family, slots) for label in rows)
        # Keep reproducible hashes independent of the emulator timing footer.
        stable = {label: {k: v for k, v in row.items() if k != "transcript_sha256"}
                  for label, row in rows.items()}
        margins = {k: min(row["stack_free"][k] for row in rows.values()) for k in ("loader", "system", "bdos")}
        summary[family] = dict(passed=len(rows), snapshots=count, user_file_checks=count * len(slots),
                               stack_free=margins, stable_sha256=tables.digest(json.dumps(stable, sort_keys=True).encode()))
    damage = [row["damage"] for row in record["native"].values()]
    if any(row != damage[0] for row in damage):
        raise AssertionError("inconsistent damage location or CRC")
    summary["damage"] = damage[0]
    return summary


def main(prototype, output, baseline, workers):
    fmt = json.loads((prototype / "source/build/pair/boot-format.json").read_text())
    g = capacity.select_fdf(Path(fmt["fdf"]), fmt["format"])
    output.mkdir(parents=True)
    layouts = {}
    for key in LAYOUTS:
        work = output / key
        record = occupied.main(prototype, work, baseline, occupied=tuple(map(int, key)), workers=workers)
        layouts[key] = summarize(g, work, key, record)
        print(key, "PASS", flush=True)
    report = {k: record[k] for k in ("inputs", "system_disk_sha256", "observer_sha256", "probe_sha256")}
    report["inputs"][Path(__file__).name] = sha(Path(__file__))
    report["layouts"] = layouts
    (output / "cache-gaps.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "output", "baseline"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.baseline.resolve(), args.workers)
