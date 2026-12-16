"""Exhaust all five RSX cache names, then retry on the same private cpmsim boot."""
from __future__ import annotations

import argparse
from binascii import crc_hqx
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import struct

import chain
import chain_control as control
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, retry, sha, submit, tables

SOURCE = matrix.HERE / "cache_slots.mac"
B_DISK = "driveb.dsk"
# Distinct two-record files. Each matches the slot number and all but
# the last byte of the cache signature, as in the occupied-name control.
FILES = {i: f"USER0{i}".encode() + bytes([i]) + b"DATBCPMRSC0" + bytes(range(18, 256))
         for i in range(1, 5)}
# Command, optional A disk snapshot, resident RSX allocation on return.
STEPS = [
    ("RSX LOAD TEST", "test", chain.TEST), ("B:FILL", "full", chain.TEST),
    ("SVCTEST", None, chain.TEST), ("RSX LIST", None, chain.TEST), ("STAT MEM", None, chain.TEST),
    ("B:APPEND", "rejected", chain.TEST), ("SVCTEST", None, chain.TEST),
    ("RSX LIST", None, chain.TEST), ("STAT MEM", "checked", chain.TEST),
    ("B:FREEONE", "free", chain.TEST), ("B:APPEND", "both", control.BOTH),
    ("RSX LIST", None, control.BOTH), ("SVCTEST", None, control.BOTH),
    ("B:PROVE", None, control.BOTH), ("STAT MEM", "proved", control.BOTH),
    ("RSX UNLOAD HELLO", "single", chain.TEST), ("SVCTEST", None, chain.TEST),
    ("RSX LIST", None, chain.TEST), ("STAT MEM", None, chain.TEST),
    ("RSX UNLOAD TEST", "empty", 0), ("RSX LIST", None, 0), ("STAT MEM", None, 0),
    ("B:UNFILL", "restored", 0),
]


def rename(slots, src, dst):
    code = "        ORG 100H\n"
    fcbs = ""
    for slot in slots:
        code += f"""        LD DE,F{slot}
        LD C,23
        CALL 5
        CP 255
        RET Z
"""
        fcbs += f"""F{slot}:     DB 1,'$$RSX0{slot} {src}'
        DS 4
        DB 1,'$$RSX0{slot} {dst}'
        DS 8
"""
    return code + """        LD DE,OK
        LD C,9
        JP 5
OK:     DB 'RENAMED',13,10,'$'
""" + fcbs + "        END\n"


def script():
    result = ccp.START
    for command, name, _ in STEPS:
        result += chain.lines([command])
        if name:
            result += f"file copy disks/{A_DISK} {name}.dsk\n"
    return result + ccp.STOP.removeprefix("line A: A\n")


def terminal(work, fixed, profile):
    _, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    frames = ownership.frames(work, [row[0] for row in STEPS])
    if len(frames) != len(STEPS):
        raise AssertionError(f"missing command in {work}")
    maps = {}
    for (cmd, name, size), out in zip(STEPS, frames):
        expected = b"\r"
        if cmd == "STAT MEM":
            qualify.memory(out, fixed, False, size, lengths=lengths, gap=gap)
            expected = maps.setdefault(size, out)
        elif cmd == "RSX LIST":
            listing = {0: "No RSXs loaded\r\n", chain.TEST: "TEST : BDOS 255",
                       control.BOTH: "TEST : BDOS 255\r\nHELLO : BDOS 198"}[size]
            expected = f"\r\n{listing}\r\nTPA available: {(maximum-size)//1024}K\r\n\r".encode()
        elif cmd == "SVCTEST":
            expected = chain.SERVICE
        elif cmd == "B:PROVE":
            expected = b"\r\nHello from HELLO.RSX\r\nHELLO 5253h\r\n\r"
        elif cmd == "B:APPEND":
            expected = (b"APPEND FFh TEST 5253h BEFORE AND AFTER\r\n\r" if name == "rejected"
                        else b"\r")
        elif cmd in ("B:FILL", "B:FREEONE", "B:UNFILL"):
            expected = b"RENAMED\r\n\r"
        if out != expected:
            raise AssertionError(f"{work} {cmd} {name}: {out!r}")


def media(g, work):
    disk = work / "disks" / A_DISK
    expected = bytearray((work / "configured.dsk").read_bytes())
    width = 1 if g.dsm < 256 else 2
    directory = [submit.resident.offset(g, i // 4) + i % 4 * 32 for i in range(g.drm + 1)]
    used = set(range(g.directory_blocks))
    for pos in directory:
        if expected[pos] != 0xe5:
            used.update(int.from_bytes(expected[p:p+width], "little") for p in range(pos+16, pos+32, width))
    hashes = {"configured": tables.digest(expected)}

    def checkpoint(name):
        if (work / f"{name}.dsk").read_bytes() != expected:
            raise AssertionError(f"unexpected disk change at {name} in {work}")
        hashes[name] = tables.digest(expected)

    def change(slots, src, dst):
        for slot in slots:
            key = b"\0" + f"$$RSX0{slot} {src}".encode()
            pos, = [p for p in directory if expected[p:p+12] == key]
            expected[pos+9:pos+12] = dst

    def cache(stage, slot, name, drive, size):
        # Accept the allocator's choice of free block and extent only.
        actual = (work / f"{stage}.dsk").read_bytes()
        key = b"\0" + f"$$RSX0{slot} RSC".encode()
        pos, = [p for p in directory if actual[p:p+12] == key]
        block = int.from_bytes(actual[pos+16:pos+16+width], "little")
        if expected[pos] != 0xe5 or block in used or block > g.dsm:
            raise AssertionError(f"cache collision in {work}")
        used.add(block)
        entry = key + bytes((0, 0, 0, 6)) + block.to_bytes(width, "little")
        expected[pos:pos+32] = entry.ljust(32, b"\0")
        carrier = bytearray(tables.readback(disk, name + ".RSX"))
        if len(carrier) != 640 or int.from_bytes(carrier[14:16], "little") != size:
            raise AssertionError(f"wrong {name} carrier")
        struct.pack_into("<H", carrier, 14, size + 256)
        header = struct.pack("<HHBBBBH8s8sH", size, crc_hqx(carrier, 0xffff), drive, 0, slot,
                             ord("D"), 5, b"BCPMRSC1", name.encode().ljust(8), crc_hqx(carrier[:512], 0xffff))
        data = header.ljust(128, b"\0") + carrier
        for i in range(6):
            start = submit.resident.offset(g, block * (g.block_bytes // 128) + i)
            expected[start:start+128] = data[i*128:i*128+128]
        checkpoint(stage)
        return pos

    test = cache("test", 0, "TEST", 0, 256)
    change(FILES, "SAV", b"RSC")
    for stage in ("full", "rejected", "checked"):
        checkpoint(stage)
    change([4], "RSC", b"SAV")
    checkpoint("free")
    hello = cache("both", 4, "HELLO", 1, 1024)
    checkpoint("proved")
    expected[hello] = 0xe5
    checkpoint("single")
    expected[test] = 0xe5
    checkpoint("empty")
    change([1, 2, 3], "RSC", b"SAV")
    checkpoint("restored")
    if disk.read_bytes() != expected:
        raise AssertionError(f"unexpected final disk in {work}")
    for slot, data in FILES.items():
        if tables.readback(disk, f"$$RSX0{slot}.SAV") != data:
            raise AssertionError(f"user file {slot} changed in {work}")
    return hashes


def exercise(image, simulator, observer, base, root, profile):
    ids, _, old, _ = profile
    bare = old - (64 if old & 255 == 0x46 else 0)

    def configure(g, disks):
        disk = disks / A_DISK
        capacity.select_profile(disk, g.raw_record_map(), ids)
        for slot, data in FILES.items():
            tables.put(disk, f"$$RSX0{slot}.SAV", data)
        shutil.copyfile(disk, disks.parent / "configured.dsk")

    def install(g, disks):
        configure(g, disks)
        files = {"HELLO.RSX": tables.readback(disks / A_DISK, "HELLO.RSX")}
        for name, code in (("PROVE", control.PROVE), ("FILL", rename(FILES, "SAV", "RSC")),
                           ("FREEONE", rename([4], "RSC", "SAV")), ("UNFILL", rename([1, 2, 3], "RSC", "SAV"))):
            files[name + ".COM"] = capacity.assemble_probe(disks.parent, name, code)
        for name, data in files.items():
            tables.put(disks / B_DISK, name, data)
            if tables.readback(disks / B_DISK, name) != data:
                raise AssertionError(f"wrong B0:{name}")
        return SOURCE.read_text()

    def session(mode, binary):
        work = root / mode
        g, _, report = tables.session(image, binary, work, dict(base, simulator_sha256=sha(binary)),
                                      "APPEND", install, {A_DISK}, script(), install_drive="b")
        terminal(work, capacity.ROM, profile)
        report["cache"] = media(g, work)
        return g, report

    g, stock = session("protected", simulator)
    _, watched = session("observed", observer)
    if any(stock[k] != watched[k] for k in ("initial", "final", "program_sha256", "stack_free", "cache")):
        raise AssertionError(f"observer changed {root}")
    trace = root / "observed/submit.trace"
    rows = trace.read_text().splitlines()
    gates = [bare] + [bare - size for _, _, size in STEPS]
    vectors = [f"F1A7 {v:04X}" for v in gates]
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {g:04X} 00" for g in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"wrong gateway or owner in {root}")

    ram = root / "ram"
    disks = ram / "disks"
    shutil.copytree(root / "protected/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if submit.returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("wrong paired disk inputs")
    configure(g, disks)
    writes, ram_cache = {}, {}

    def validate(_):
        terminal(ram, qualify.maps.RAM, profile)
        ram_cache.update(media(g, ram))
        writes[A_DISK] = ram_cache["restored"]

    paired = submit.lookup.run_ram(simulator, ram, script(), validate, expected_writes=writes)
    return dict(stack_free=stock["stack_free"], trace_sha256=sha(trace), probe_sha256=stock["program_sha256"],
                protected_sha256=stock["transcript_sha256"], observed_sha256=watched["transcript_sha256"],
                ram_sha256=paired["transcript_sha256"], rom=stock["cache"], ram=ram_cache)


def main(prototype, output, jobs):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]):
        raise ValueError("wrong simulator or export")
    output.mkdir(parents=True)
    inputs = [Path(__file__), SOURCE, chain.REFERENCE,
              *(Path(m.__file__) for m in (chain, control, matrix, ownership, qualify))]
    record = dict(inputs={p.name: sha(p) for p in inputs}, runs={})
    for name in ("pair", "pair692", "full692"):
        image = prototype / "source/build" / name
        base = retry.inputs(image, simulator)
        prior = reference["runs"][name]
        if (base["source_disks"][A_DISK] != prior["system_disk_sha256"]
                or base["image_sha256"] != prior["image_sha256"] or base["hex_sha256"] != prior["hex_sha256"]):
            raise ValueError(f"wrong --restore image for {name}")

        def run(profile):
            label = "".join(map(str, profile[0]))
            result = exercise(image, simulator, observer, base, output / name / label, profile)
            print(name, label, "PASS", flush=True)
            return label, result

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            profiles = dict(pool.map(run, matrix.profiles()))
        if len(profiles) != 32:
            raise AssertionError(f"incomplete matrix on {name}")
        record["runs"][name] = dict(system_disk_sha256=base["source_disks"][A_DISK],
                                    ram_disk_sha256=base["ram"]["disks"][A_DISK], profiles=profiles)
    (output / "cache-slots.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.jobs)
