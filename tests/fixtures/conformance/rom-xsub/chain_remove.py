"""Remove TEST first, then HELLO in the paired cpmsim --restore export."""
from __future__ import annotations

import argparse
from binascii import crc_hqx
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import struct
from typing import NamedTuple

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
# Delete exactly B0:HELLO.RSX and require a failed reopen before returning
# to the CCP. Both probes execute on B, with A remaining the default drive.
DROPFILE = """        ORG 100H
        LD DE,FCB
        LD C,19
        CALL 5
        CP 255
        RET Z
        LD DE,FCB
        LD C,15
        CALL 5
        CP 255
        RET NZ
        LD DE,OK
        LD C,9
        JP 5
FCB:    DB 2,'HELLO   RSX'
        DS 24
OK:     DB 'B0 SOURCE REMOVED',13,10,'$'
        END
"""
# A two-record user file. The slot byte matches the filename, but
# the last byte of the manager signature differs. Cleanup must skip it.
FOREIGN_NAME = "$$RSX00.RSC"
FOREIGN = b"USER00\0DAT" + b"BCPMRSC0" + bytes(range(18, 256))
B_DISK = "driveb.dsk"
GREETING = b"Hello from HELLO.RSX"
TAGGED = b"Hello from B0 HELLO!"
HELLO = 1024 + 1280  # shared manager plus HELLO including its footer page
PROOF = b"\r\nHello from HELLO.RSX\r\nHELLO 5253h\r\n\r"
COMMANDS = ["RSX LOAD TEST", "B:APPEND", "RSX LIST", "SVCTEST", "B:PROVE", "STAT MEM",
            "RSX UNLOAD TEST", "B:ABSENT", "B:PROVE", "RSX LIST", "STAT MEM",
            "RSX UNLOAD HELLO", "B:ABSENT", "RSX LIST", "STAT MEM"]
# The CCP prompt is back before each disk snapshot. Leave the simulator
# running with the same media and the same chain across both removals.
SNAPSHOTS = {"B:APPEND": "both.dsk", "RSX UNLOAD TEST": "hello.dsk"}
EXTRA = ["B:DROPFILE", "B:PROVE"]
BEFORE_DROP = COMMANDS.index("RSX UNLOAD TEST")
# Repeat the same listing, service calls and memory map after rejection.
RETRY = ["RSX UNLOAD TEST", *COMMANDS[2:BEFORE_DROP], "B:RESTORE"]
SWAP = matrix.HERE / "cache_swap.mac"
EOF = matrix.HERE / "cache_eof.mac"


class Fault(NamedTuple):
    program: str
    stage: str
    changed: bytes
    restored: bytes


FAULTS = {"retry": Fault("HIDE", "hidden", b"RENAMED TMP", b"RENAMED RSC"),
          "corrupt": Fault("DAMAGE", "damaged", b"CACHE DAMAGED", b"CACHE RESTORED"),
          "header": Fault("HEADER", "header", b"HEADER DAMAGED", b"HEADER RESTORED"),
          "eof": Fault("SHORTEN", "short", b"CACHE EOF", b"PAYLOAD RESTORED"),
          "departing": Fault("DEPART", "departing", b"TEST SIZE CHANGED", b"TEST SIZE RESTORED")}


def rename_cache(src, dst):
    # Function 23 uses two 16-byte FCB halves. Target only A0 slot 01.
    return f"""        ORG 100H
        LD DE,FCB
        LD C,23
        CALL 5
        CP 255
        RET Z
        LD DE,OK
        LD C,9
        JP 5
FCB:    DB 1,'$$RSX01 {src}'
        DS 4
        DB 1,'$$RSX01 {dst}'
        DS 8
OK:     DB 'RENAMED {dst}',13,10,'$'
        END
"""


def fault_probes(case):
    name, _, changed, restored = FAULTS[case]
    if case == "retry":
        return [(name, rename_cache("RSC", "TMP")), ("RESTORE", rename_cache("TMP", "RSC"))]

    if case == "eof":
        def resize(before, after, message):
            return (EOF.read_text().replace("@BEFORE@", str(before)).replace("@AFTER@", str(after))
                    .replace("@RESULT@", message.decode("ascii")))

        return [(name, resize(6, 5, changed)), ("RESTORE", resize(5, 6, restored))]

    # Record 0 is the descriptor, 1..4 the carrier header and 5 the payload.
    # Slot 00 holds the departing TEST. Its cached allocation includes
    # the extra footer page. Change the low byte of that word only.
    slot, record, field, original, damaged = {
        "header": (1, 4, 32, b"\0\0", b"\1\0"),
        "corrupt": (1, 5, 32, b"He", b"eH"),
        "departing": (0, 1, 14, b"\0\2", b"\1\2"),
    }[case]

    def swap(before, after, message):
        return (SWAP.read_text().replace("@SLOT@", str(slot))
                .replace("@RECORD@", str(record)).replace("@FIELD@", str(field))
                .replace("@BEFORE@", str(int.from_bytes(before, "little")))
                .replace("@AFTER@", str(int.from_bytes(after, "little")))
                .replace("@RESULT@", message.decode("ascii")))

    return [(name, swap(original, damaged, changed)), ("RESTORE", swap(damaged, original, restored))]


def damaged_record(data):
    # The carrier checksum is additive. Swapping greeting bytes preserves
    # it, the entire header and the separate four-record header CRC.
    payload = data[128:]
    size = int.from_bytes(payload[12:14], "little")
    if payload[544:544+len(TAGGED)] != TAGGED or size < 34:
        raise AssertionError("unexpected HELLO layout")
    bad = payload[:544] + b"eH" + payload[546:]
    if ((sum(bad[512:512+size]) & 0xffff) != int.from_bytes(payload[44:46], "little")
            or crc_hqx(bad[:512], 0xffff) != int.from_bytes(data[26:28], "little")
            or crc_hqx(bad, 0xffff) == int.from_bytes(data[2:4], "little")):
        raise AssertionError("failed to isolate the full cache CRC")
    return bad[512:]


def damaged_header(data):
    # Carrier offset 416 is clear padding after the relocation list.
    # The full CRC changes too. The observer checks the earlier branch.
    header = bytearray(data[128:640])
    if any(header[384:]):
        raise AssertionError("expected zero-filled last header record")
    header[416] = 1
    if crc_hqx(header, 0xffff) == int.from_bytes(data[26:28], "little"):
        raise AssertionError("header CRC unchanged")
    return header[384:]


def commands(case):
    extra = [] if case == "remove" else EXTRA
    if case in FAULTS:
        extra = extra + ["B:" + FAULTS[case].program] + RETRY
    return COMMANDS[:BEFORE_DROP] + extra + COMMANDS[BEFORE_DROP:]


def script(case):
    result = ccp.START
    pending = False
    for cmd in commands(case):
        result += chain.lines([cmd])
        if case == "occupied" and cmd == "RSX LOAD TEST":
            result += f"file copy disks/{A_DISK} test.dsk\n"
        elif case in FAULTS and cmd == "B:" + FAULTS[case].program:
            pending = True
            result += f"file copy disks/{A_DISK} {FAULTS[case].stage}.dsk\n"
        elif cmd == "B:RESTORE":
            pending = False
            result += f"file copy disks/{A_DISK} restored.dsk\n"
        elif pending and cmd == "RSX UNLOAD TEST":
            result += f"file copy disks/{A_DISK} rejected.dsk\nfile copy disks/{B_DISK} rejected-b.dsk\n"
        elif pending and cmd == "STAT MEM":
            result += f"file copy disks/{A_DISK} checked.dsk\n"
        elif cmd in SNAPSHOTS:
            result += f"file copy disks/{A_DISK} {SNAPSHOTS[cmd]}\n"
        if case != "remove" and cmd == "B:APPEND":
            result += f"file copy disks/{B_DISK} loaded-b.dsk\n"
        if cmd == "B:DROPFILE":
            result += f"file copy disks/{B_DISK} deleted-b.dsk\nfile copy disks/{A_DISK} deleted-a.dsk\n"
    return result + ccp.STOP.removeprefix("line A: A\n")


def tagged(carrier):
    # Change only the greeting and the BRSX v2 payload checksum. Keep
    # the same service, relocation sites and allocation as the A0 file.
    size = int.from_bytes(carrier[12:14], "little")
    code = carrier[512:512+size]
    if len(GREETING) != len(TAGGED) or code.count(GREETING) != 1:
        raise AssertionError("unexpected HELLO greeting")
    result = bytearray(carrier)
    result[512:512+size] = code.replace(GREETING, TAGGED)
    struct.pack_into("<H", result, 44, sum(result[512:512+size]) & 0xffff)
    return bytes(result)


def check_deletion(g, work, initial_b):
    loaded = work / "loaded-b.dsk"
    if sha(loaded) != initial_b or (work / "deleted-a.dsk").read_bytes() != (work / "both.dsk").read_bytes():
        raise AssertionError(f"unexpected changes during load or source deletion in {work}")
    expected = bytearray(loaded.read_bytes())
    matches = []
    for slot in range(g.drm + 1):
        pos = submit.resident.offset(g, slot // 4) + slot % 4 * 32
        if expected[pos:pos+12] == b"\0HELLO   RSX":
            matches.append(pos)
    if len(matches) != 1:
        raise AssertionError(f"expected one B0 HELLO extent in {work}")
    expected[matches[0]] = 0xe5
    for disk in (work / "deleted-b.dsk", work / "disks" / B_DISK):
        if disk.read_bytes() != expected:
            raise AssertionError(f"wrong B0 deletion in {disk}")
    return dict(loaded_b=initial_b, deleted_b=sha(work / "deleted-b.dsk"))


def cache_image(carrier, name, drive, original_size, *, slot):
    # TEST comes from A0 and HELLO from B0. Each yields a five-record
    # carrier with a separate footer page charged in the cached header.
    if (len(carrier) != 640 or carrier[:5] != b"BRSX\x02" or carrier[8] & 4
            or carrier[32:40] != name or int.from_bytes(carrier[14:16], "little") != original_size):
        raise AssertionError(f"unexpected {name!r} carrier")
    payload = carrier[:14] + struct.pack("<H", original_size + 256) + carrier[16:]
    header = struct.pack("<HHBBBBH8s8sH", original_size, crc_hqx(payload, 0xffff), drive, 0, slot,
                         ord("D"), 5, b"BCPMRSC1", name, crc_hqx(payload[:512], 0xffff))
    return header.ljust(128, b"\0") + payload


def add_submission(g, expected, submitted, used, queue):
    # DRI SUBMIT leaves a deleted $$$.SUB extent and its records in
    # reverse order. Allow only that scratch space on the test disk.
    width = 1 if g.dsm < 256 else 2
    for slot in range(g.drm + 1):
        pos = submit.resident.offset(g, slot // 4) + slot % 4 * 32
        entry = submitted[pos:pos+32]
        if expected[pos] == 0xe5 and entry[:12] == b"\xe5" + submit.QUEUE and entry != expected[pos:pos+32]:
            break
    else:
        raise AssertionError("missing retired submission")
    block = int.from_bytes(entry[16:16+width], "little")
    if (block in used or block > g.dsm or len(queue) * 128 > g.block_bytes
            or entry[12:16] != bytes((0, 0, 0, 1)) or any(entry[16+width:])):
        raise AssertionError("wrong submission allocation")
    expected[pos:pos+32] = entry
    for i, command in enumerate(reversed(queue)):
        start = submit.resident.offset(g, block * (g.block_bytes // 128) + i)
        record = submitted[start:start+128]
        if not record.startswith(bytes([len(command)]) + command.encode("ascii") + b"\0"):
            raise AssertionError(f"wrong submission record {i}")
        expected[start:start+128] = record


def check_cache(g, work, case="remove", *, queue=()):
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
    records = {}
    for drive, (name, size) in enumerate(((b"TEST    ", 256), (b"HELLO   ", 1024))):
        # Source drive and cache slot are independent in the descriptor.
        slot = drive + 1 if case == "occupied" else drive
        filename = f"$$RSX0{slot} RSC".encode()
        pos, block = entries[filename]
        if block in used or block > g.dsm:
            raise AssertionError(f"cache block collision at {block}")
        used.add(block)
        positions.append(pos)
        entry = b"\0" + filename + bytes((0, 0, 0, 6)) + block.to_bytes(width, "little")
        expected[pos:pos+32] = entry.ljust(32, b"\0")
        carrier = tables.readback(work / "disks" / A_DISK, name.decode().strip() + ".RSX")
        if case != "remove" and name == b"HELLO   ":
            carrier = tagged(carrier)
        data = cache_image(carrier, name, drive, size, slot=slot)
        for i in range(6):
            offset = submit.resident.offset(g, block * (g.block_bytes // 128) + i)
            expected[offset:offset+128] = data[i*128:i*128+128]
        records[name] = (block, data)
        if case == "occupied" and drive == 0 and (work / "test.dsk").read_bytes() != expected:
            raise AssertionError(f"wrong first cache or modified user file in {work}")
    if both != expected:
        raise AssertionError(f"wrong cache data or unrelated disk changes in {work}")
    if case in FAULTS:
        stage = FAULTS[case].stage
        altered = expected.copy()
        if case in ("corrupt", "header"):
            block, data = records[b"HELLO   "]
            index, edit = (4, damaged_header) if case == "header" else (5, damaged_record)
            start = submit.resident.offset(g, block * (g.block_bytes // 128) + index)
            altered[start:start+128] = edit(data)
        elif case == "departing":
            block, data = records[b"TEST    "]
            if int.from_bytes(data[142:144], "little") != 512:
                raise AssertionError("unexpected TEST allocation")
            start = submit.resident.offset(g, block * (g.block_bytes // 128) + 1)
            altered[start+14] ^= 1
        elif case == "eof":
            # Change only the CP/M directory record count, not the
            # descriptor, allocation or bytes beyond logical EOF.
            altered[positions[1] + 15] = 5
        else:
            ext = positions[1] + 9
            altered[ext:ext+3] = b"TMP"
        if (work / f"{stage}.dsk").read_bytes() != altered:
            raise AssertionError(f"wrong {stage} cache in {work}")
        rejected = (work / "rejected.dsk").read_bytes()
        if queue:
            add_submission(g, altered, rejected, used, queue)
            add_submission(g, expected, rejected, used, queue)
        if rejected != altered or (work / "checked.dsk").read_bytes() != altered:
            raise AssertionError(f"unexpected changes during rejection in {work}")
        if ((work / "restored.dsk").read_bytes() != expected
                or (work / "rejected-b.dsk").read_bytes() != (work / "deleted-b.dsk").read_bytes()):
            raise AssertionError(f"cache restoration or B0 source changed in {work}")
    # Each removal may change exactly one directory user byte to E5h.
    for pos, disk in zip(positions, (work / "hello.dsk", work / "disks" / A_DISK)):
        expected[pos] = 0xe5
        if disk.read_bytes() != expected:
            raise AssertionError(f"incorrect cache retirement in {disk}")
    return {name: sha(work / path) for name, path in (
        ("initial", "configured.dsk"), ("both", "both.dsk"),
        ("hello", "hello.dsk"), ("bare", "disks/" + A_DISK))}


def check(work, g, profile, fixed, case, initial_b):
    _, lengths, old, maximum = profile
    gap = 64 if old & 255 == 0x46 else 0
    outputs = ownership.frames(work, commands(case))
    proof = PROOF
    if case in FAULTS:
        _, _, changed, restored = FAULTS[case]
        start = BEFORE_DROP + len(EXTRA)
        attempt = slice(start, start + 1 + len(RETRY))
        expected = [changed + b"\r\n\r", b"\r\nRSX module or profile error\r\n\r",
                    *outputs[2:BEFORE_DROP], restored + b"\r\n\r"]
        if outputs[attempt] != expected:
            raise AssertionError(f"unload failed to preserve both providers or memory map in {work}")
        del outputs[attempt]
    if case != "remove":
        proof = PROOF.replace(GREETING, TAGGED)
        extra = slice(BEFORE_DROP, BEFORE_DROP + len(EXTRA))
        if outputs[extra] != [b"B0 SOURCE REMOVED\r\n\r", proof]:
            raise AssertionError(f"wrong source deletion or provider in {work}: {outputs[extra]!r}")
        del outputs[extra]
    (load, append, listing, test, hello, both, drop, absent, survivor, remaining,
     single, unload, gone, empty, final) = outputs
    if not (load == append == drop == unload == b"\r" and test == chain.SERVICE
            and hello == survivor == proof and absent == gone == b"TEST ABSENT\r\n\r"
            and listing == (f"\r\nTEST : BDOS 255\r\nHELLO : BDOS 198\r\n"
                            f"TPA available: {(maximum-control.BOTH)//1024}K\r\n\r").encode()
            and remaining == f"\r\nHELLO : BDOS 198\r\nTPA available: {(maximum-HELLO)//1024}K\r\n\r".encode()
            and empty == f"\r\nNo RSXs loaded\r\n\r\nTPA available: {maximum//1024}K\r\n\r".encode()):
        raise AssertionError(f"wrong provider sequence in {work}: {absent!r} {survivor!r} {remaining!r} {gone!r}")
    for data, size in ((both, control.BOTH), (single, HELLO), (final, 0)):
        qualify.memory(data, fixed, False, size, lengths=lengths, gap=gap)
    hashes = check_cache(g, work, case)
    if case == "occupied":
        hashes["test"] = sha(work / "test.dsk")
        if tables.readback(work / "disks" / A_DISK, FOREIGN_NAME) != FOREIGN:
            raise AssertionError(f"lost user file in {work}")
    if case in FAULTS:
        stage = FAULTS[case].stage
        hashes[stage] = sha(work / f"{stage}.dsk")
    if case != "remove":
        hashes.update(check_deletion(g, work, initial_b))
    return hashes


def exercise(image, simulator, observer, base, root, profile, case="remove"):
    ids, _, old, _ = profile
    bare = old - (64 if old & 255 == 0x46 else 0)

    source_loss = case != "remove"
    session_script = script(case)
    writable = {A_DISK, B_DISK} if source_loss else {A_DISK}

    def configure(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        if case == "occupied":
            tables.put(disks / A_DISK, FOREIGN_NAME, FOREIGN)
            if tables.readback(disks / A_DISK, FOREIGN_NAME) != FOREIGN:
                raise AssertionError("wrong user file before boot")
        shutil.copyfile(disks / A_DISK, disks.parent / "configured.dsk")

    def install(g, disks):
        configure(g, disks)
        disk = disks / B_DISK
        hello = tables.readback(disks / A_DISK, "HELLO.RSX")
        fixtures = {"HELLO.RSX": tagged(hello) if source_loss else hello,
                    "PROVE.COM": capacity.assemble_probe(disks.parent, "PROVE", control.PROVE),
                    "ABSENT.COM": capacity.assemble_probe(disks.parent, "ABSENT", ABSENT)}
        if source_loss:
            fixtures["DROPFILE.COM"] = capacity.assemble_probe(disks.parent, "DROPFILE", DROPFILE)
        if case in FAULTS:
            for name, code in fault_probes(case):
                fixtures[name + ".COM"] = capacity.assemble_probe(disks.parent, name, code)
        for name, data in fixtures.items():
            tables.put(disk, name, data)
            if tables.readback(disk, name) != data:
                raise AssertionError(f"wrong fixture {name}")
        return control.APPEND

    def session(mode, binary):
        work = root / mode
        g, _, report = tables.session(image, binary, work, dict(base, simulator_sha256=sha(binary)),
                                      "APPEND", install, writable, session_script, install_drive="b")
        report["cache"] = check(work, g, profile, capacity.ROM, case, report["initial"][B_DISK])
        return g, report

    g, stock = session("protected", simulator)
    _, watched = session("observed", observer)
    if any(stock[k] != watched[k] for k in ("initial", "final", "program_sha256", "stack_free", "cache")):
        raise AssertionError(f"observer changed {root}")
    trace = root / "observed/submit.trace"
    rows = trace.read_text().splitlines()
    count = 5 + len(commands(case)) - len(COMMANDS)
    gates = [bare, bare-chain.TEST] + [bare-control.BOTH]*count + [bare-HELLO]*5 + [bare]*4
    vectors = [f"F1A7 {gate:04X}" for gate in gates]
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]):
        raise AssertionError(f"wrong vector or owner after removal in {root}")

    ram = root / "ram"
    disks = ram / "disks"
    shutil.copytree(root / "protected/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if source_loss:
        shutil.copyfile(root / "protected/loaded-b.dsk", disks / B_DISK)
    if submit.returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("wrong paired disk inputs")
    configure(g, disks)
    writes = {}
    ram_cache = {}

    def validate(_):
        ram_cache.update(check(ram, g, profile, qualify.maps.RAM, case, stock["initial"][B_DISK]))
        if source_loss:
            writes[B_DISK] = ram_cache["deleted_b"]
        writes[A_DISK] = ram_cache["bare"]

    paired = submit.lookup.run_ram(simulator, ram, session_script, validate, expected_writes=writes)
    return dict(hello_gate=f"{bare-HELLO:04X}", bare_gate=f"{bare:04X}", stack_free=stock["stack_free"],
                trace_sha256=sha(trace), protected_sha256=stock["transcript_sha256"],
                observed_sha256=watched["transcript_sha256"], ram_sha256=paired["transcript_sha256"],
                rom_disk_sha256=stock["cache"], ram_disk_sha256=ram_cache)


def main(prototype, output, case="remove", jobs=4):
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observer = prototype / "observer/cpmsim/cpmsim"
    reference = json.loads(chain.REFERENCE.read_text())
    if (Path(capacity.__file__).resolve().parent != prototype / "source/tools"
            or sha(observer) != reference["observed_sha256"] or sha(simulator) != reference["simulator_sha256"]):
        raise ValueError("wrong simulator or export")
    output.mkdir(parents=True)
    inputs = [Path(__file__), chain.REFERENCE, Path(control.__file__), Path(chain.__file__),
              Path(matrix.__file__), Path(ownership.__file__), Path(qualify.__file__)]
    if case in ("corrupt", "header", "departing"):
        inputs.append(SWAP)
    elif case == "eof":
        inputs.append(EOF)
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
            result = exercise(image, simulator, observer, base, output / name / label, profile, case)
            print(name, label, "PASS", flush=True)
            return label, result

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            profiles = dict(pool.map(run, matrix.profiles()))
        if len(profiles) != 32:
            raise AssertionError(f"incomplete reverse removal matrix on {name}")
        record["runs"][name] = dict(system_disk_sha256=base["source_disks"][A_DISK],
                                    ram_disk_sha256=base["ram"]["disks"][A_DISK], profiles=profiles)
    filename = f"chain-{case}.json"
    (output / filename).write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4, help="concurrent simulator sessions")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--source-loss", dest="case", action="store_const", const="source",
                       help="delete the marked B0 source before unloading TEST")
    modes.add_argument("--cache-retry", dest="case", action="store_const", const="retry",
                       help="delete the B0 source, hide HELLO's cache, then restore and retry")
    modes.add_argument("--cache-corrupt", dest="case", action="store_const", const="corrupt",
                       help="swap two bytes in HELLO's cache, then restore and retry")
    modes.add_argument("--cache-header", dest="case", action="store_const", const="header",
                       help="damage one unused header byte in HELLO's cache, then restore and retry")
    modes.add_argument("--cache-eof", dest="case", action="store_const", const="eof",
                       help="shorten HELLO's cache by one record, restore its length and retry")
    modes.add_argument("--departing-header", dest="case", action="store_const", const="departing",
                       help="damage the cached allocation of TEST itself, then restore and retry")
    modes.add_argument("--occupied-cache", dest="case", action="store_const", const="occupied",
                       help="preserve an unrelated A0 slot 00 file while loading and removing TEST and HELLO")
    parser.set_defaults(case="remove")
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.case, args.jobs)
