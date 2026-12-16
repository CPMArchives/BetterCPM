"""Remove TEST first, then HELLO in the paired cpmsim --restore export."""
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

# Require a clean Function 182 miss. A failed call or corrupt registry
# must not pass simply because SVCTEST could no longer invoke TEST.
ABSENT = """        ORG 100H
        LD DE,REQUEST
        LD C,182
        CALL 5
        CP 1
        RET NZ
        LD A,H
        OR L
        RET NZ
        LD A,(REQUEST+19)
        CP 1
        RET NZ
        LD HL,(REQUEST+12)
        LD A,H
        OR L
        RET NZ
        LD DE,OK
        LD C,9
        JP 5
REQUEST: DB 1,20,0,0,'TEST',1,0
        DW 0,0FFFFH,0,0,0
OK:     DB 'TEST ABSENT',13,10,'$'
        END
"""
HELLO = 1024 + 1280  # shared manager plus HELLO including its footer page
PROOF = b"\r\nHello from HELLO.RSX\r\nHELLO 5253h\r\n\r"
COMMANDS = ["RSX LOAD TEST", "B:APPEND", "RSX LIST", "SVCTEST", "B:PROVE", "STAT MEM",
            "RSX UNLOAD TEST", "B:ABSENT", "B:PROVE", "RSX LIST", "STAT MEM",
            "RSX UNLOAD HELLO", "B:ABSENT", "RSX LIST", "STAT MEM"]
# The CCP prompt is back before each disk snapshot. Leave the simulator
# running with the same media and the same chain across both removals.
SNAPSHOTS = {"B:APPEND": "both.dsk", "RSX UNLOAD TEST": "hello.dsk"}
SCRIPT = ccp.START + "".join(chain.lines([cmd]) + (
    f"file copy disks/{A_DISK} {SNAPSHOTS[cmd]}\n" if cmd in SNAPSHOTS else "")
    for cmd in COMMANDS) + ccp.STOP.removeprefix("line A: A\n")


def cache_image(carrier, name, slot, original_size):
    # TEST comes from A0 and HELLO from B0. Each yields a five-record
    # carrier with a separate footer page charged in the cached header.
    if (len(carrier) != 640 or carrier[:5] != b"BRSX\x02" or carrier[8] & 4
            or carrier[32:40] != name or int.from_bytes(carrier[14:16], "little") != original_size):
        raise AssertionError(f"unexpected {name!r} carrier")
    payload = carrier[:14] + struct.pack("<H", original_size + 256) + carrier[16:]
    header = struct.pack("<HHBBBBH8s8sH", original_size, crc_hqx(payload, 0xffff), slot, 0, slot,
                         ord("D"), 5, b"BCPMRSC1", name, crc_hqx(payload[:512], 0xffff))
    return header.ljust(128, b"\0") + payload


def check_cache(g, work):
    original = (work / "configured.dsk").read_bytes()
    both = (work / "both.dsk").read_bytes()
    expected = bytearray(original)
    width = 1 if g.dsm < 256 else 2
    used = set(range(g.directory_blocks))
    entries = {}
    for slot in range(g.drm + 1):
        pos = submit.resident.offset(g, slot // 4) + slot % 4 * 32
        old, new = original[pos:pos+32], both[pos:pos+32]
        if old[0] != 0xe5:
            used.update(int.from_bytes(old[i:i+width], "little") for i in range(16, 32, width))
        elif old != new:
            if new[1:12] in entries:
                raise AssertionError("duplicate cache extent")
            entries[new[1:12]] = (pos, int.from_bytes(new[16:16+width], "little"))
    positions = []
    for slot, (name, size) in enumerate(((b"TEST    ", 256), (b"HELLO   ", 1024))):
        filename = f"$$RSX0{slot} RSC".encode()
        pos, block = entries[filename]
        if block in used or block > g.dsm:
            raise AssertionError(f"cache block collision at {block}")
        used.add(block)
        positions.append(pos)
        entry = b"\0" + filename + bytes((0, 0, 0, 6)) + block.to_bytes(width, "little")
        expected[pos:pos+32] = entry.ljust(32, b"\0")
        carrier = tables.readback(work / "disks" / A_DISK, name.decode().strip() + ".RSX")
        data = cache_image(carrier, name, slot, size)
        for i in range(6):
            offset = submit.resident.offset(g, block * (g.block_bytes // 128) + i)
            expected[offset:offset+128] = data[i*128:i*128+128]
    if both != expected:
        raise AssertionError(f"wrong cache data or unrelated disk changes in {work}")
    # Each removal may change exactly one directory user byte to E5h.
    for pos, disk in zip(positions, (work / "hello.dsk", work / "disks" / A_DISK)):
        expected[pos] = 0xe5
        if disk.read_bytes() != expected:
            raise AssertionError(f"incorrect cache retirement in {disk}")
    return {name: sha(work / path) for name, path in (
        ("initial", "configured.dsk"), ("both", "both.dsk"),
        ("hello", "hello.dsk"), ("bare", "disks/" + A_DISK))}


def check(work, g, profile, fixed):
    _, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    (load, append, listing, test, hello, both, drop, absent, survivor, remaining,
     single, unload, gone, empty, final) = ownership.frames(work, COMMANDS)
    if not (load == append == drop == unload == b"\r" and test == chain.SERVICE
            and hello == survivor == PROOF and absent == gone == b"TEST ABSENT\r\n\r"
            and listing == (f"\r\nTEST : BDOS 255\r\nHELLO : BDOS 198\r\n"
                            f"TPA available: {(maximum-control.BOTH)//1024}K\r\n\r").encode()
            and remaining == f"\r\nHELLO : BDOS 198\r\nTPA available: {(maximum-HELLO)//1024}K\r\n\r".encode()
            and empty == f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()):
        raise AssertionError(f"wrong provider sequence in {work}: {absent!r} {survivor!r} {remaining!r} {gone!r}")
    for data, size in ((both, control.BOTH), (single, HELLO), (final, 0)):
        qualify.memory(data, fixed, False, size, lengths=lengths, gap=gap)
    return check_cache(g, work)


def exercise(image, simulator, observer, base, root, profile):
    ids, _, old, _ = profile
    bare = old - (64 if old & 255 == 0x46 else 0)

    def configure(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        shutil.copyfile(disks / A_DISK, disks.parent / "configured.dsk")

    def install(g, disks):
        configure(g, disks)
        disk = disks / "driveb.dsk"
        for name, data in (("HELLO.RSX", tables.readback(disks / A_DISK, "HELLO.RSX")),
                           ("PROVE.COM", capacity.assemble_probe(disks.parent, "PROVE", control.PROVE)),
                           ("ABSENT.COM", capacity.assemble_probe(disks.parent, "ABSENT", ABSENT))):
            tables.put(disk, name, data)
            if tables.readback(disk, name) != data:
                raise AssertionError(f"wrong fixture {name}")
        return control.APPEND

    def session(mode, binary):
        work = root / mode
        g, _, report = tables.session(image, binary, work, dict(base, simulator_sha256=sha(binary)),
                                      "APPEND", install, {A_DISK}, SCRIPT, install_drive="b")
        report["cache"] = check(work, g, profile, capacity.ROM)
        return g, report

    g, stock = session("protected", simulator)
    _, watched = session("observed", observer)
    if any(stock[k] != watched[k] for k in ("initial", "final", "program_sha256", "stack_free", "cache")):
        raise AssertionError(f"observer changed {root}")
    trace = root / "observed/submit.trace"
    rows = trace.read_text().splitlines()
    gates = [bare, bare-chain.TEST] + [bare-control.BOTH]*5 + [bare-HELLO]*5 + [bare]*4
    vectors = [f"F1A7 {gate:04X}" for gate in gates]
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"wrong vector or owner after removal in {root}")

    ram = root / "ram"
    disks = ram / "disks"
    shutil.copytree(root / "protected/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if submit.returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("wrong paired disk inputs")
    configure(g, disks)
    writes = {}
    ram_cache = {}

    def validate(_):
        ram_cache.update(check(ram, g, profile, qualify.maps.RAM))
        writes[A_DISK] = ram_cache["bare"]

    paired = submit.lookup.run_ram(simulator, ram, SCRIPT, validate, expected_writes=writes)
    return dict(hello_gate=f"{bare-HELLO:04X}", bare_gate=f"{bare:04X}", stack_free=stock["stack_free"],
                trace_sha256=sha(trace), protected_sha256=stock["transcript_sha256"],
                observed_sha256=watched["transcript_sha256"], ram_sha256=paired["transcript_sha256"],
                rom_disk_sha256=stock["cache"], ram_disk_sha256=ram_cache)


def main(prototype, output):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]):
        raise ValueError("wrong simulator or export")
    output.mkdir(parents=True)
    inputs = [Path(__file__), chain.REFERENCE, Path(control.__file__), Path(chain.__file__),
              Path(matrix.__file__), Path(ownership.__file__), Path(qualify.__file__)]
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

        with ThreadPoolExecutor(max_workers=4) as pool:
            profiles = dict(pool.map(run, matrix.profiles()))
        if len(profiles) != 32:
            raise AssertionError(f"incomplete reverse removal matrix on {name}")
        record["runs"][name] = dict(system_disk_sha256=base["source_disks"][A_DISK],
                                    ram_disk_sha256=base["ram"]["disks"][A_DISK], profiles=profiles)
    (output / "chain-remove.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
