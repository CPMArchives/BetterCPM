"""Exhaust the private cpmsim RSX cache inside an original DRI XSUB job."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import cache_slots as slots
import chain
import chain_control as control
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

NATIVE = chain.REFERENCE.parent.parent / "2026-12-16-cpmsim-rom/rom-xsub-cache-slots.json"
QUEUE = submit.commands("dri")
QUEUE.insert(QUEUE.index("B:IN42"), "B:CHAIN")
BEFORE = [("RSX LOAD TEST", "test"), ("B:FILL", "full"), ("SVCTEST", None), ("STAT MEM", None),
          ("B:SUBMIT B:RUN42", "submitted"), ("DIR $$$.SUB", None), ("SVCTEST", None), ("STAT MEM", "active")]
AFTER = [("SVCTEST", None), ("STAT MEM", "released"), ("B:FREEONE", "free"), ("B:APPEND", "both"),
         ("SVCTEST", None), ("B:PROVE", None), ("STAT MEM", "proved"), ("RSX UNLOAD HELLO", "single"),
         ("SVCTEST", None), ("STAT MEM", None), ("RSX UNLOAD TEST", "empty"), ("STAT MEM", None),
         ("B:UNFILL", "restored"), ("B:LAST42 CONSOLE", None)]
MANUAL = matrix.POSITIVE[matrix.POSITIVE.index('send -s -- "B:IN42'):matrix.POSITIVE.index("line {B:LAST42 CONSOLE}")]


def lines(steps):
    text = ""
    for cmd, stage in steps:
        text += chain.lines([cmd])
        if stage:
            text += f"file copy disks/{A_DISK} {stage}.dsk\n"
    return text


SCRIPT = ccp.START + lines(BEFORE) + MANUAL + lines(AFTER) + ccp.STOP.removeprefix("line A: A\n")


def terminal(work, lengths, gap):
    commands = [c for c, _ in BEFORE] + ["B:IN42"] + [c for c, _ in AFTER]
    (load, fill, first, initial, stream, search, active, hooked, manual,
     released, native, free, append, both, proof, combined, drop, single, remaining,
     unload, final, restore, console) = ownership.frames(work, commands)
    prefix = b"A0> B:XSUB\r\n\r\n"
    reply = b"A0> B:CHAIN\r\n" + chain.INTACT + b"\r\n(xsub active)\r\n"
    if stream.count(prefix + reply) != 1:
        raise AssertionError(f"missing in-job TEST check in {work}: {stream!r}")
    matrix.check_positive([stream.replace(prefix + reply, prefix), search, manual, console])
    if not (load == append == drop == unload == b"\r"
            and fill == free == restore == b"RENAMED\r\n\r"
            and first == active == released == both == single == chain.SERVICE
            and proof == b"\r\nHello from HELLO.RSX\r\nHELLO 5253h\r\n\r"
            and initial == native == remaining):
        raise AssertionError(f"wrong provider or memory map in {work}")
    for frame, hook, size in ((initial, False, chain.TEST), (hooked, True, chain.TEST),
                              (combined, False, control.BOTH), (final, False, 0)):
        qualify.memory(frame, capacity.ROM, hook, size, lengths=lengths, gap=gap)


def trace_check(work, bare):
    path = work / "submit.trace"
    rows = path.read_text().splitlines()
    test, both = bare - chain.TEST, bare - control.BOTH
    page = test - 0xa06
    # FILL, SVCTEST, STAT, SUBMIT, FIRST and XSUB follow the first load.
    start = [bare] + [test]*6
    # CHAIN, IN42, FINAL, SVCTEST, STAT and the manual IN42. DIR is resident.
    active = 6
    end = [test]*4 + [both]*4 + [test]*3 + [bare]*4
    owner = f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {test:04X}"
    owners = [f"owner {v:04X} 00" for v in start] + [owner]*active + [f"owner {v:04X} 00" for v in end]
    entries = ([f"F1A7 {v:04X}" for v in start] + [f"{page+47:04X} {page+6:04X}"]*active
               + [f"F1A7 {v:04X}" for v in end])
    warms = entries[1:]
    warms[len(start)+active-1] = f"F1A7 {page+6:04X}"
    if (matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != entries
            or [r[5:] for r in rows if r.startswith("warm ")] != warms
            or [r for r in rows if r.startswith("returned ")] != ["returned 7 42415443483432", "returned 6 4D414E55414C"]):
        raise AssertionError(f"unexpected XSUB lifecycle in {work}")
    return sha(path)


def media(g, work, native):
    control_disk = native["rom"]
    if sha(work / "APPEND.COM") != native["probe_sha256"]:
        raise AssertionError("native retry program changed")
    stages = ["configured", *(stage for _, stage in BEFORE + AFTER if stage)]
    hashes = {name: sha(work / f"{name}.dsk") for name in stages}
    for name in ("configured", "test", "full", "both", "proved", "single", "empty", "restored"):
        if hashes[name] != control_disk[name]:
            raise AssertionError(f"native disk mismatch at {name} in {work}")
    # Until retry the only extra writes are the retired submission.
    # Verify its allocation, counted records and exact lifetime.
    full = (work / "full.dsk").read_bytes()
    submitted = (work / "submitted.dsk").read_bytes()
    used = set(range(g.directory_blocks))
    width = 1 if g.dsm < 256 else 2
    positions = []
    for i in range(g.drm + 1):
        p = submit.resident.offset(g, i // 4) + i % 4 * 32
        if full[p] != 0xe5:
            used.update(int.from_bytes(full[j:j+width], "little") for j in range(p+16, p+32, width))
        elif submitted[p:p+12] == b"\xe5" + submit.QUEUE and full[p:p+32] != submitted[p:p+32]:
            positions.append(p)
    pos, = positions
    block = int.from_bytes(submitted[pos+16:pos+16+width], "little")
    entry = b"\xe5" + submit.QUEUE + bytes((0, 0, 0, 1)) + block.to_bytes(width, "little")
    if (submitted[pos:pos+32] != entry.ljust(32, b"\0") or block in used or block > g.dsm
            or len(QUEUE)*128 > g.block_bytes):
        raise AssertionError("wrong queue extent")
    ranges = [(pos, pos+32)]
    for i, command in enumerate(reversed(QUEUE)):
        p = submit.resident.offset(g, block * (g.block_bytes // 128) + i)
        counted = bytes([len(command)]) + command.encode() + b"\0"
        if submitted[p:p+len(counted)] != counted:
            raise AssertionError(f"wrong submission record {i}")
        ranges.append((p, p+128))
    for name in ("submitted", "active", "released", "free"):
        image = bytearray((work / f"{name}.dsk").read_bytes())
        for lo, hi in ranges:
            if image[lo:hi] != submitted[lo:hi]:
                raise AssertionError(f"queue changed at {name}")
            image[lo:hi] = full[lo:hi]
        if tables.digest(image) != control_disk["free" if name == "free" else "full"]:
            raise AssertionError(f"unrelated disk change at {name}")
    both = (work / "both.dsk").read_bytes()
    if both[pos:pos+16+width] != b"\0$$RSX04 RSC" + bytes((0, 0, 0, 6)) + block.to_bytes(width, "little"):
        raise AssertionError("retry did not reuse the released queue extent and block")
    disk = work / "disks" / A_DISK
    if sha(disk) != hashes["restored"]:
        raise AssertionError("unexpected final disk")
    for slot, data in slots.FILES.items():
        if tables.readback(disk, f"$$RSX0{slot}.SAV") != data:
            raise AssertionError(f"user file {slot} changed")
    return hashes


def exercise(image, observer, base, files, work, profile, native):
    ids, lengths, old, _ = profile
    gap = 64 if old & 255 == 0x46 else 0
    bare = old - gap

    def install(g, disks):
        disk = disks / A_DISK
        capacity.select_profile(disk, g.raw_record_map(), ids)
        for slot, data in slots.FILES.items():
            tables.put(disk, f"$$RSX0{slot}.SAV", data)
        shutil.copyfile(disk, work / "configured.dsk")
        hello = tables.readback(disk, "HELLO.RSX")
        # Reuse the explicit B0 request and scratch check with an intact carrier.
        code = chain.SOURCE.read_text()
        for key, value in (("REJECT", 1), ("HOOK", 1), ("MARK", hello[512]),
                           ("GATE", bare-chain.TEST), ("LOW", old+3-chain.TEST)):
            code = code.replace("@" + key + "@", str(value))
        job = ("\r\n".join(QUEUE) + "\r\n").encode().ljust(128, b"\x1a")
        payloads = {**files, "HELLO.RSX": hello, "RUN42.SUB": job}
        for name, source in (("CHAIN", code), ("APPEND", slots.SOURCE.read_text()), ("PROVE", control.PROVE),
                             ("FILL", slots.rename(slots.FILES, "SAV", "RSC")),
                             ("FREEONE", slots.rename([4], "RSC", "SAV")),
                             ("UNFILL", slots.rename([1, 2, 3], "RSC", "SAV"))):
            payloads[name + ".COM"] = capacity.assemble_probe(work, name, source)
        for name, data in payloads.items():
            tables.put(disks / slots.B_DISK, name, data)
            if tables.readback(disks / slots.B_DISK, name) != data:
                raise AssertionError(f"wrong B0:{name}")
        return ccp.MARKER.read_text().replace("@ID@", "LAST42")

    g, _, report = tables.session(image, observer, work, base, "LAST42", install, {A_DISK}, SCRIPT, install_drive="b")
    terminal(work, lengths, gap)
    return dict(trace_sha256=trace_check(work, bare), probe_sha256=sha(work / "CHAIN.COM"),
                transcript_sha256=report["transcript_sha256"], stack_free=report["stack_free"],
                disks=media(g, work, native))


def main(prototype, output):
    image = prototype / "source/build/pair"
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(observer))
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    native = json.loads(NATIVE.read_text())["runs"]["pair"]
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]
            or native["system_disk_sha256"] != base["source_disks"][A_DISK]
            or reference["runs"]["pair"]["system_disk_sha256"] != base["source_disks"][A_DISK]
            or any(tables.digest(data) != reference["files"][k] for k, data in files.items())):
        raise ValueError("wrong export, control image or DRI utilities")
    output.mkdir(parents=True)

    def run(profile):
        label = "".join(map(str, profile[0]))
        row = exercise(image, observer, base, files, output / label, profile, native["profiles"][label])
        print(label, "PASS", flush=True)
        return label, row

    profiles = [p for p in matrix.profiles() if p[2] & 255 in (6, 0x46)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(run, profiles))
    if len(results) != 16:
        raise AssertionError("missing XSUB settings")
    sources = [Path(__file__), chain.SOURCE, slots.SOURCE, chain.REFERENCE, NATIVE,
               *(Path(m.__file__) for m in (slots, chain, control, matrix, ownership, qualify))]
    record = dict(inputs={p.name: sha(p) for p in sources}, profiles=results)
    (output / "cache-slots-xsub.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
