"""Positive control for the B0 HELLO append request used by chain.mac."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import chain
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, retry, sha, tables

APPEND = """        ORG 100H
        POP HL
        LD SP,STACK
        PUSH HL
        LD HL,(6)
        LD (REQUEST+16),HL
        LD DE,REQUEST
        LD C,177
        CALL 5
        OR A
        RET Z
        JP 0
REQUEST: DB 3,1,0,0,'HELLO   ',0,0
        DW STACK,0
        DB 1,0
        DS 256
STACK:
        END
"""
PROVE = """        ORG 100H
        LD C,198
        CALL 5
        LD DE,05253H
        OR A
        SBC HL,DE
        RET NZ
        LD DE,GOOD
        LD C,9
        JP 5
GOOD:   DB 'HELLO 5253h',13,10,'$'
        END
"""
COMMANDS = ["RSX LOAD TEST", "B:APPEND", "RSX LIST", "SVCTEST", "B:PROVE", "STAT MEM",
            "RSX UNLOAD HELLO", "SVCTEST", "STAT MEM", "RSX UNLOAD TEST", "RSX LIST", "STAT MEM"]
SCRIPT = ccp.START + chain.lines(COMMANDS) + ccp.STOP.removeprefix("line A: A\n")
BOTH = chain.TEST + 1280


def exercise(image, observer, base, work, profile):
    ids, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    bare = old - gap

    def install(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        disk = disks / "driveb.dsk"
        for name, data in (("HELLO.RSX", tables.readback(disks / A_DISK, "HELLO.RSX")),
                           ("PROVE.COM", capacity.assemble_probe(work, "PROVE", PROVE))):
            tables.put(disk, name, data)
            if tables.readback(disk, name) != data:
                raise AssertionError(f"wrong {name} control")
        return APPEND

    _, _, report = tables.session(image, observer, work, base, "APPEND", install,
                                  {A_DISK}, SCRIPT, install_drive="b")
    (load, append, listing, test, hello, both, drop, survivor, single,
     unload, empty, final) = ownership.frames(work, COMMANDS)
    if not (load == append == drop == unload == b"\r" and test == survivor == chain.SERVICE
            and hello == b"\r\nHello from HELLO.RSX\r\nHELLO 5253h\r\n\r"
            and listing == (f"\r\nTEST : BDOS 255\r\nHELLO : BDOS 198\r\n"
                            f"TPA available: {(maximum-BOTH)//1024}K\r\n\r").encode()
            and empty == f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()):
        raise AssertionError(f"wrong HELLO control at {work}: {listing!r} {hello!r}")
    for data, size in ((both, BOTH), (single, chain.TEST), (final, 0)):
        qualify.memory(data, capacity.ROM, False, size, lengths=lengths, gap=gap)
    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    gates = [bare, bare-chain.TEST] + [bare-BOTH]*5 + [bare-chain.TEST]*3 + [bare]*3
    vectors = [f"F1A7 {gate:04X}" for gate in gates]
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {g:04X} 00" for g in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"wrong append or unload sequence at {work}")
    return dict(transcript_sha256=report["transcript_sha256"], trace_sha256=sha(trace),
                stack_free=report["stack_free"])


def main(prototype, output):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]):
        raise ValueError("wrong simulator or export")
    output.mkdir(parents=True)
    sources = [Path(__file__), chain.REFERENCE, Path(chain.__file__), Path(matrix.__file__),
               Path(ownership.__file__), Path(qualify.__file__)]
    record = dict(inputs={p.name: sha(p) for p in sources}, runs={})
    for name in ("pair", "pair692", "full692"):
        image = prototype / "source/build" / name
        base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observer))
        if base["source_disks"][A_DISK] != reference["runs"][name]["system_disk_sha256"]:
            raise ValueError(f"wrong {name} image")

        def run(profile):
            label = "".join(map(str, profile[0]))
            result = exercise(image, observer, base, output / name / label, profile)
            print(name, label, "PASS", flush=True)
            return label, result

        profiles = list(matrix.profiles())
        if name != "pair":
            profiles = [profiles[i] for i in (0, 1, 16, 17, 31)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            record["runs"][name] = dict(pool.map(run, profiles))
    (output / "chain-control.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
