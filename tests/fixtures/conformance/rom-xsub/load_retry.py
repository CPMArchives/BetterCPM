"""Compare the public BDOS vector immediately after a failed first Function 177 load."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import matrix
import ownership
from matrix import A_DISK, capacity, ccp, retry, sha, tables

SOURCE = matrix.HERE / "retry.mac"
COMMANDS = ["B:RETRY", "SVCTEST", "RSX UNLOAD TEST", "RSX LIST"]
SCRIPT = (ccp.START + "".join("line {" + name + "} A\n" for name in COMMANDS)
          + ccp.STOP.removeprefix("line A: A\n"))


def main(prototype, output):
    image = prototype / "source/build/pair"
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observed = prototype / "observer/cpmsim/cpmsim"
    receipt = prototype / "rom-xsub.json"
    lifecycle = json.loads(receipt.read_text())
    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observed))
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or base["source_disks"][A_DISK] != lifecycle["runs"]["pair"]["system_disk_sha256"]
            or sha(observed) != lifecycle["observed_sha256"]):
        raise ValueError("wrong retry export")
    output.mkdir(parents=True)

    def run(profile):
        ids, _, old, maximum = profile
        label = "".join(map(str, ids))
        work = output / label

        def install(g, disks):
            capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
            return SOURCE.read_text()

        _, _, report = tables.session(image, observed, work, base, "RETRY", install,
                                      {A_DISK}, SCRIPT, install_drive="b")
        delta = 64 if old & 255 == 0x46 else 0
        gate = old - delta
        first = b"PLUS 64" if delta else b"UNCHANGED"
        if ownership.frames(work, COMMANDS) != [
                first + b"\r\n\r", b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r",
                b"\r", f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()]:
            raise AssertionError(f"unexpected retry result for {label}")
        trace = work / "submit.trace"
        rows = trace.read_text().splitlines()
        gates = [gate, gate-1536, gate-1536, gate, gate]
        if (matrix.entry_vectors(rows) != [f"F1A7 {g:04X}" for g in gates]
                or matrix.owner_rows(rows) != [f"owner {g:04X} 00" for g in gates]):
            raise AssertionError(f"wrong retry ownership for {label}")
        return label, dict(entry=f"{gate:04X}", failed_return=f"{old:04X}", retry=f"{gate-1536:04X}",
                           program_sha256=report["program_sha256"], transcript_sha256=report["transcript_sha256"],
                           trace_sha256=sha(trace))

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run, matrix.profiles()))
    if len(results) != 32 or len({row["program_sha256"] for row in results.values()}) != 1:
        raise AssertionError("incomplete retry matrix")
    evidence = dict(lifecycle_sha256=sha(receipt), inputs={p.name: sha(p) for p in
                    (Path(__file__), SOURCE, matrix.HERE / "matrix.py", matrix.HERE / "ownership.py")},
                    profiles=results)
    (output / "load-retry.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print("PASS immediate retry in 32 profiles, temporary 64-byte change in 12")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
