"""Compare the public BDOS vector immediately after a failed first Function 177 load."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
from pathlib import Path

import matrix
import ownership
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

COMMANDS = ["B:RETRY", "SVCTEST", "RSX UNLOAD TEST", "RSX LIST"]
SCRIPT = (ccp.START + "".join("line {" + name + "} A\n" for name in COMMANDS)
          + ccp.STOP.removeprefix("line A: A\n"))


def active_failure(image, observed, base, files, work, prepare, gate):
    # Exercise the same failure while a foreign hook owns CALL 5.
    def install(g, disks):
        code = capacity.assemble_probe(work, "HOLD", prepare(g, disks, hook=True))
        tables.put(disks / "driveb.dsk", "HOLD.COM", code)
        shutil.copyfile(disks / A_DISK, work / "configured.dsk")
        return submit.prepare(disks, "dri", files)

    commands = ["B:SUBMIT B:RUN42", "DIR $$$.SUB", "B:HOLD", "B:IN42", "B:LAST42 CONSOLE"]
    script = matrix.POSITIVE.replace("line {DIR $$$.SUB} A", "line {DIR $$$.SUB} A\nline {B:HOLD} A")
    g, _, report = tables.session(image, observed, work, base, "LAST42", install,
                                  {A_DISK}, script, install_drive="b")
    stream, search, hold, manual, console = ownership.frames(work, commands)
    matrix.check_positive([stream, search, manual, console])
    if hold != b"GATEWAY INTACT\r\n\r\n(xsub active)\r":
        raise AssertionError(f"lost XSUB or native gateway: {hold!r}")
    submit.check_media(g, work / "configured.dsk", work / "disks" / A_DISK, "dri")
    trace = work / "submit.trace"
    matrix.check_trace(trace.read_text().splitlines(), gate, extra_active=1)
    return dict(trace_sha256=sha(trace), transcript_sha256=report["transcript_sha256"])


def main(prototype, output, *, restore=False):
    original = matrix.HERE / "retry.mac"
    source = matrix.HERE / "restore.mac"
    prior = matrix.RECORD.with_name("rom-xsub-load-retry.json")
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
    if restore:
        previous = json.loads(prior.read_text())["profiles"]
        files = {name: (prototype / "pair/observed" / name).read_bytes()
                 for name in ("SUBMIT.COM", "XSUB.COM", "IN42.COM")}
        if any(tables.digest(data) != lifecycle["files"][name] for name, data in files.items()):
            raise ValueError("wrong DRI files")

    def run(job):
        case, profile = job
        ids, _, old, maximum = profile
        label = "".join(map(str, ids))
        work = output / case / label if restore else output / label
        reject = case == "rejected"
        replay = case == "original"

        def prepare(g, disks, *, hook=False):
            capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
            if replay:
                return original.read_text()
            code = source.read_text()
            code = code.replace("@REJECT@", str(int(reject))).replace("@HOOK@", str(int(hook)))
            marker = 0
            if reject:
                # Request B0 explicitly, then retry the intact A0 carrier.
                test = bytearray(tables.readback(disks / A_DISK, "TEST.RSX"))
                if test[:5] != b"BRSX\x02" or test[32:40] != b"TEST    " or len(test) <= 512:
                    raise AssertionError("unexpected TEST carrier")
                test[512] ^= 0x80
                marker = test[512]
                disk = disks / "driveb.dsk"
                tables.put(disk, "TEST.RSX", bytes(test))
                if tables.readback(disk, "TEST.RSX") != test:
                    raise AssertionError("damaged TEST fixture was not installed")
            code = code.replace("@MARK@", str(marker))
            return code

        g, _, report = tables.session(image, observed, work, base, "RETRY", prepare,
                                      {A_DISK}, SCRIPT, install_drive="b")
        delta = 64 if old & 255 == 0x46 else 0
        gate = old - delta
        first = b"UNCHANGED" if replay else b"GATEWAY INTACT"
        if not restore and delta:
            first = b"PLUS 64"
        expected = [
            first + b"\r\n\r", b"Function 182 found TEST\r\nTEST service returned 5253h\r\n\r",
            b"\r", f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()]
        if ownership.frames(work, COMMANDS) != expected:
            raise AssertionError(f"unexpected {case} retry result for {label}")
        trace = work / "submit.trace"
        rows = trace.read_text().splitlines()
        gates = [gate, gate-1536, gate-1536, gate, gate]
        if (matrix.entry_vectors(rows) != [f"F1A7 {g:04X}" for g in gates]
                or matrix.owner_rows(rows) != [f"owner {g:04X} 00" for g in gates]):
            raise AssertionError(f"wrong retry ownership for {label}")
        record = dict(entry=f"{gate:04X}", failed_return=f"{gate if restore else old:04X}",
                      retry=f"{gate-1536:04X}", program_sha256=report["program_sha256"],
                      transcript_sha256=report["transcript_sha256"], trace_sha256=sha(trace))
        if restore and replay:
            # Identical caller and entry sequence. The original probe reports
            # the return-time change through its console frame.
            for key in ("program_sha256", "entry", "retry", "trace_sha256"):
                if record[key] != previous[label][key]:
                    raise AssertionError(f"changed control {key} for {label}")
        if not replay:
            # Repeat without tracing and require identical disk and stack results.
            plain = work / "protected"
            _, _, stock = tables.session(image, simulator, plain, dict(base, simulator_sha256=sha(simulator)),
                                         "RETRY", prepare, {A_DISK}, SCRIPT, install_drive="b")
            if (ownership.frames(plain, COMMANDS) != expected
                    or any(stock[k] != report[k] for k in ("program_sha256", "initial", "final", "stack_free"))):
                raise AssertionError(f"observer changed {case} retry for {label}")
            ram = work / "ram"
            disks = ram / "disks"
            shutil.copytree(work / "disks", disks)
            shutil.copyfile(image / "diskdefs", ram / "diskdefs")
            shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
            if submit.returning.disks_at(disks) != {**report["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
                raise AssertionError("wrong retry control disks")
            capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
            writes = {}

            def validate(_):
                if ownership.frames(ram, COMMANDS) != expected:
                    raise AssertionError(f"wrong RAM {case} retry for {label}")
                writes[A_DISK] = sha(disks / A_DISK)

            control = submit.lookup.run_ram(simulator, ram, SCRIPT, validate, expected_writes=writes)
            record.update(stack_free=stock["stack_free"], protected_sha256=stock["transcript_sha256"],
                          ram_sha256=control["transcript_sha256"], initial_b=stock["initial"]["driveb.dsk"])
            if gate & 255 == 6:
                record["xsub"] = active_failure(image, observed, base, files, work / "xsub", prepare, gate)
        return label, record

    results = {}
    cases = ("original", "missing", "rejected") if restore else ("original",)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for case in cases:
            group = dict(pool.map(run, ((case, profile) for profile in matrix.profiles())))
            if len(group) != 32 or len({row["program_sha256"] for row in group.values()}) != 1:
                raise AssertionError("incomplete retry matrix")
            if case != "original" and sum("xsub" in row for row in group.values()) != 16:
                raise AssertionError(f"incomplete XSUB coverage for {case}")
            results[case] = group
            print(case, "PASS immediate retry in 32 profiles", flush=True)
    inputs = [Path(__file__), original, matrix.HERE / "matrix.py", matrix.HERE / "ownership.py"]
    if restore:
        inputs.extend([source, prior, matrix.HERE / "restore.patch"])
    evidence = dict(lifecycle_sha256=sha(receipt), inputs={p.name: sha(p) for p in inputs},
                    profiles=results if restore else results["original"])
    (output / "load-retry.json").write_text(json.dumps(evidence, indent=2) + "\n")
    if not restore:
        print("Reproduced the temporary 64-byte change in 12 profiles")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), restore=args.restore)
