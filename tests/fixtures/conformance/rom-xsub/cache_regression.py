"""Replay six existing RSX cache cases on the private 332 KiB --restore export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cache_occupied as occupied
import cache_payload as payload
import cache_return as direct
import cache_reuse as reuse
import cache_slots_xsub as full
import cache_xsub as missing
from matrix import A_DISK, profiles, sha, tables


def read(path):
    return json.loads(path.read_text())


def compare(name, actual, expected):
    # The simulator includes elapsed time in the console transcript. Each
    # original runner still checks the guest's command responses directly.
    for field in (actual.keys() | expected.keys()) - {"transcript_sha256"}:
        if actual[field] != expected[field]:
            raise AssertionError(f"{name}: changed {field}")
    print(name, "PASS", flush=True)


def main(prototype, output):
    image, observer, base, reference = direct.inputs(prototype)
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if any(tables.digest(data) != reference["files"][k] for k, data in files.items()):
        raise ValueError("wrong DRI job utilities")

    # The local and merged probe revisions have distinct binaries and traces.
    evidence = payload.PREVIOUS.parents[1] / "2026-12-17-cpmsim-rom"
    controls = {rev: read(evidence / f"rom-xsub-payload-{rev}.json") for rev in ("c68a078b", "12979a1e")}
    matches = [rev for rev, r in controls.items() if r["inputs"][direct.SOURCE.name] == sha(direct.SOURCE)]
    if len(matches) != 1:
        raise ValueError("no unique control for cache_return.mac")
    revision = matches[0]
    prior = controls[revision]
    damaged = read(evidence / f"rom-xsub-occupied-payload-{revision}.json")
    native = read(payload.PREVIOUS)
    slots = read(full.NATIVE)["runs"]["pair"]
    if (any(r["system_disk_sha256"] != base["source_disks"][A_DISK] for r in (prior, damaged, native, slots))
            or any(r["observer_sha256"] != sha(observer) for r in (prior, damaged, native))):
        raise ValueError("wrong reference disk or observer")

    settings = {"".join(map(str, p[0])): p for p in profiles()}
    default, aligned = settings["200"], settings["001"]
    output.mkdir(parents=True)
    args = image, observer, base
    row = full.exercise(*args, files, output / "full", default, slots["profiles"]["200"])
    compare("full", row, read(full.NATIVE.with_name("rom-xsub-cache-slots-xsub.json"))["profiles"]["200"])

    # The merged helpers select the fault by name. Earlier helpers hide
    # the file unconditionally and use the native disk record for the job.
    named_fault = revision == "12979a1e"
    options = {"case": "retry"} if named_fault else {}
    row = direct.exercise(*args, output / "missing", default, **options)
    compare("missing", row, native["profiles"]["200"])
    fault = "retry" if named_fault else row["disks"]
    job = missing.exercise(*args, files, output / "missing-job", default, fault)
    compare("missing-job", job, read(payload.PREVIOUS.with_name("rom-xsub-cache-xsub.json"))["profiles"]["200"])

    row = occupied.exercise(*args, output / "damaged", aligned, prior["native"]["001"])
    compare("damaged", row, damaged["native"]["001"])
    job = occupied.exercise(*args, output / "damaged-job", aligned, prior["xsub"]["001"], files=files, native=row)
    compare("damaged-job", job, damaged["xsub"]["001"])

    # Layout 123 leaves only slots 00 and 04. The archived reuse record
    # aggregates 32 profiles, so verify this run directly against the media.
    work = output / "reuse"
    control = prior["native"]["200"]
    g, report = reuse.exercise(*args, work, default, "123", control)
    reuse.verify(g, work, default, "123", control, report)
    print("reuse PASS", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
