"""Observe cache CRC decisions and premature EOF during failed and successful TEST unloads."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cache_return as direct
import cache_xsub as batch
import chain
import chain_control as control
import chain_remove as remove
import matrix
import ownership
import qualify
from matrix import A_DISK, ccp, sha, submit, tables

HEADER = matrix.HERE / "cache_trace.h"
EVIDENCE = matrix.HERE.parents[3] / "docs/engineering/evidence/2026-12-16-cpmsim-rom"
# Bind relative branch and data offsets to the private ROM helper.
WORKER = "4bae117884aadbcdf461c52a6cdbaec0b701f017a78775991dd433b7ad7f4cd1"

# Descriptor, four carrier header records, then (on a complete pass)
# the payload. Require the instruction following each conditional jump.
READS = [f"read {i}" for i in range(5)]
GOOD = READS + ["crc 01BB 4EE9 4EE9", "next 01BE"]
FULL = GOOD * 2 + ["read 5"]
REJECT = {
    "header": READS + ["crc 01BB 33D8 4EE9", "next 022E"],
    "corrupt": FULL + ["payload status 00", "crc 01D8 84DE 6C27", "next 022F"],
    "eof": FULL + ["payload status 01", "readerr 01", "cached 01", "next 0230"],
}
RETRY = ["unload TEST"] + FULL + ["payload status 00", "crc 01D8 6C27 6C27", "next 01DB", "return 00"]


def expected(case):
    return ["unload TEST"] + REJECT[case] + ["return FF"] + RETRY


def check_trace(work, case):
    path = work / "cache.trace"
    if path.read_text().splitlines() != expected(case):
        raise AssertionError(f"wrong cache reads, rejection path or Function 177 result in {path}")
    return sha(path)


def observe(image, simulator, output):
    fields = qualify.lookup.layout(image, image.parent / "ccp/ccp.lst")
    fields.update(ccp.boot.layout(image))
    if fields["BDOS"] != 0xdf9e or sha(image / "rom/rsx-overlays/R3CACHE.RSX") != WORKER:
        raise ValueError("wrong BDOS address or private cache worker")
    source = output / "combined.h"
    source.write_text(submit.HEADER.read_text() + "\n" + HEADER.read_text())
    return qualify.lookup.observer(simulator, output, fields, source=source, callback="observe_cache")


def main(prototype, simulator, output, include_eof):
    cases = tuple(REJECT) if include_eof else ("header", "corrupt")
    image, _, base, reference = direct.inputs(prototype)
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if any(tables.digest(data) != reference["files"][k] for k, data in files.items()):
        raise ValueError("wrong DRI utilities or input probe")
    output.mkdir(parents=True)
    observer = observe(image, simulator, output)
    base = dict(base, simulator_sha256=sha(observer))
    sources = [Path(__file__), HEADER, submit.HEADER, direct.SOURCE, remove.SWAP, chain.REFERENCE]
    if include_eof:
        sources.append(remove.EOF)
    sources.extend(Path(m.__file__) for m in (direct, batch, remove, control, chain, matrix, ownership, qualify))
    record = dict(observer_sha256=sha(observer), guard_sha256=sha(simulator), worker_sha256=WORKER,
                  system_disk_sha256=base["source_disks"][A_DISK], traces={case: expected(case) for case in cases},
                  runs={})
    for mode, count in (("return", 32), ("xsub", 16)):
        prior = EVIDENCE / f"rom-xsub-cache-{mode}-corrupt.json"
        sources.append(prior)
        controls = json.loads(prior.read_text())["profiles"]

        def run(profile):
            label = "".join(map(str, profile[0]))
            results_by_case = {}
            for case in cases:
                work = output / mode / label / case
                if mode == "xsub":
                    row = batch.exercise(image, observer, base, files, work, profile, case)
                else:
                    row = direct.exercise(image, observer, base, work, profile, case)
                if case == "corrupt":
                    # The extra observer must preserve the earlier gateway
                    # trace, disk images and stack high-water marks.
                    for key in ("trace_sha256", "stack_free", "disks"):
                        if row[key] != controls[label][key]:
                            raise AssertionError(f"changed {key} in {work}")
                row["cache_trace_sha256"] = check_trace(work, case)
                results_by_case[case] = row
            print(mode, label, "PASS", flush=True)
            return label, results_by_case

        profiles = [p for p in matrix.profiles() if mode == "return" or p[2] & 255 in (6, 0x46)]
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = dict(pool.map(run, profiles))
        if len(results) != count or set(results) != set(controls):
            raise AssertionError(f"incomplete {mode} coverage")
        record["runs"][mode] = results
    record["inputs"] = {p.name: sha(p) for p in sources}
    name = "cache-trace-eof.json" if include_eof else "cache-trace.json"
    (output / name).write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "simulator", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--cache-eof", action="store_true", help="also trace premature EOF and recovery")
    args = parser.parse_args()
    main(args.prototype.resolve(), args.simulator.resolve(), args.output.resolve(), args.cache_eof)
