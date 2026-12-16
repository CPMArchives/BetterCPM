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

DROP = "b45b63d568a1794af646b1280b9621c5b90dc5a196edcd9f8365d85f082458f0"

# R3DROP scans both headers before copying the survivor. Each scan must
# take RD_BAD or pass through RD_HEADER and supply a checked allocation.
TEST_READS = [f"TEST read {i}" for i in range(5)]
TEST_OK = TEST_READS + ["crc 01BB 7C99 7C99", "next 01BE", "scan 0", "drop 0154", "allocation 0 0200"]
HELLO_READS = [f"HELLO read {i}" for i in range(5)]
HELLO_OK = HELLO_READS + ["crc 01BB 4EE9 4EE9", "next 01BE"]
FULL = TEST_OK + HELLO_OK + ["scan 1", "drop 0154", "allocation 1 0500"] + HELLO_OK + ["HELLO read 5"]
REJECT = {
    "header": TEST_OK + HELLO_READS + ["crc 01BB 33D8 4EE9", "next 022E", "scan 1", "drop 038E"],
    "corrupt": FULL + ["payload status 00", "crc 01D8 84DE 6C27", "next 022F"],
    "eof": FULL + ["payload status 01", "readerr 01", "cached 01", "next 0230"],
    "departing": TEST_READS + ["crc 01BB 9318 7C99", "next 022E", "scan 0", "drop 038E"],
}
# Cleanup reads TEST's descriptor once more before retiring its cache.
RETRY = (["unload TEST"] + FULL + ["payload status 00", "crc 01D8 6C27 6C27",
                                  "next 01DB", "TEST read 0", "return 00"])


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
    if sha(image / "rom/rsx-overlays/R3DROP.RSX") != DROP:
        raise ValueError("wrong private removal helper")
    source = output / "combined.h"
    source.write_text(submit.HEADER.read_text() + "\n" + HEADER.read_text())
    return qualify.lookup.observer(simulator, output, fields, source=source, callback="observe_cache")


def main(prototype, simulator, output, include_eof, departing):
    cases = ("header", "corrupt")
    if include_eof or departing:
        cases += ("eof",)
    if departing:
        cases += ("departing",)
    image, _, base, reference = direct.inputs(prototype)
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if any(tables.digest(data) != reference["files"][k] for k, data in files.items()):
        raise ValueError("wrong DRI utilities or input probe")
    output.mkdir(parents=True)
    observer = observe(image, simulator, output)
    base = dict(base, simulator_sha256=sha(observer))
    sources = [Path(__file__), HEADER, submit.HEADER, direct.SOURCE, remove.SWAP, chain.REFERENCE]
    if "eof" in cases:
        sources.append(remove.EOF)
    sources.extend(Path(m.__file__) for m in (direct, batch, remove, control, chain, matrix, ownership, qualify))
    record = dict(observer_sha256=sha(observer), guard_sha256=sha(simulator), worker_sha256=WORKER, drop_sha256=DROP,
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
    if departing:
        name = "cache-trace-departing.json"
    (output / name).write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "simulator", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--cache-eof", action="store_true", help="also trace premature EOF and recovery")
    parser.add_argument("--departing-header", action="store_true",
                        help="trace TEST header damage alongside the three HELLO controls")
    args = parser.parse_args()
    main(args.prototype.resolve(), args.simulator.resolve(), args.output.resolve(), args.cache_eof, args.departing_header)
