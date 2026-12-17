"""Check one damaged HELLO payload record in the private cpmsim --restore export."""
from __future__ import annotations

import argparse
from binascii import crc_hqx
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
from pathlib import Path

import cache_return as direct
import cache_xsub as hooked
import chain
import chain_control as control
import chain_remove as remove
import matrix
import ownership
import qualify
from matrix import A_DISK, capacity, ccp, sha, submit, tables

# Stop at a CCP prompt after the marked B0 source has been deleted. Locate
# its unique greeting on the private A disk and save the entire host record.
# The host checks the raw position independently using the cache extent.
DAMAGE = r'''set fd [open disks/drivea.dsk r+]
fconfigure $fd -translation binary
set data [read $fd]
set tag {Hello from B0 HELLO!}
set at [string first $tag $data]
if {$at < 0 || $at != [string last $tag $data]} {exit 4}
set pos [expr {($at / 128) * 128}]
set record [string range $data $pos [expr {$pos+127}]]
seek $fd [expr {$at+[string length $tag]-1}]
puts -nonewline $fd " "
close $fd
file copy disks/drivea.dsk damaged.dsk
'''
REPAIR = r'''set fd [open disks/drivea.dsk r+]
fconfigure $fd -translation binary
seek $fd $pos
puts -nonewline $fd $record
close $fd
file copy disks/drivea.dsk restored.dsk
'''
# Match the earlier six-record DRI job. No cache rename commands are
# installed. Only the host changes the greeting while the CCP is idle.
BEFORE = [("RSX LOAD TEST",), ("B:APPEND", "both", "loaded-b"),
          ("B:DROPFILE", "deleted-a", "deleted-b")]
REJECT = [("B:REJECT", "rejected", "rejected-b"), ("B:PROVE", "checked")]
RETRY = [("RSX UNLOAD TEST", "hello"), ("B:PROVE",), ("RSX UNLOAD HELLO",)]
ACTIVE = [("B:SUBMIT B:RUN42", "submitted", "submitted-b"), ("DIR $$$.SUB",),
          ("SVCTEST",), ("B:PROVE",), ("STAT MEM", "active")]
RELEASE = [("SVCTEST",), ("B:PROVE",), ("STAT MEM", "released")]
CLEANUP = [RETRY[0], ("B:ABSENT",), RETRY[1], ("STAT MEM",), RETRY[2],
           ("STAT MEM",), ("B:LAST42 CONSOLE",)]


def lines(steps):
    result = ""
    for cmd, *snapshots in steps:
        result += chain.lines([cmd])
        for disk, stage in zip((A_DISK, remove.B_DISK), snapshots):
            result += f"file copy disks/{disk} {stage}.dsk\n"
    return result


START = ccp.START + lines(BEFORE) + DAMAGE
STOP = ccp.STOP.removeprefix("line A: A\n")
NATIVE = START + lines(REJECT) + REPAIR + lines(RETRY) + STOP
JOB = START + lines(ACTIVE) + hooked.MANUAL + lines(RELEASE) + REPAIR + lines(CLEANUP) + STOP


def prepare(g, disks, ids, files=None):
    work = disks.parent
    capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
    shutil.copyfile(disks / A_DISK, work / "configured.dsk")
    disk = disks / remove.B_DISK
    payloads = {"HELLO.RSX": remove.tagged(tables.readback(disks / A_DISK, "HELLO.RSX"))}
    programs = {"DROPFILE": remove.DROPFILE, "PROVE": control.PROVE,
                "REJECT": direct.SOURCE.read_text().replace("@HOOK@", str(int(bool(files))))}
    if files:
        payloads.update(files)
        payloads["RUN42.SUB"] = ("\r\n".join(hooked.QUEUE) + "\r\n").encode().ljust(128, b"\x1a")
        programs.update(APPEND=control.APPEND, ABSENT=remove.ABSENT)
    for name, source in programs.items():
        payloads[name + ".COM"] = capacity.assemble_probe(work, name, source)
    for name, data in payloads.items():
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"wrong B0:{name}")
    return ccp.MARKER.read_text().replace("@ID@", "LAST42") if files else control.APPEND


def check_damage(g, work, *, slot=1):
    both = (work / "both.dsk").read_bytes()
    entries = []
    name = f"\0$$RSX{slot:02d} RSC".encode()
    for i in range(g.drm + 1):
        p = submit.resident.offset(g, i // 4) + 32 * (i % 4)
        if both[p:p+12] == name:
            entries.append(both[p:p+32])
    if len(entries) != 1 or g.dsm >= 256 or entries[0][15] != 6:
        raise AssertionError("expected one six-record HELLO cache")
    first = entries[0][16] * (g.block_bytes // 128)
    offsets = [submit.resident.offset(g, first+i) for i in range(6)]
    header = both[offsets[0]:offsets[0]+128]
    carrier = b"".join(both[p:p+128] for p in offsets[1:])
    stored = int.from_bytes(header[2:4], "little")
    if (header[10:26] != b"BCPMRSC1HELLO   " or crc_hqx(carrier, 0xffff) != stored
            or carrier[512:].count(remove.TAGGED) != 1):
        raise AssertionError("wrong starting HELLO cache")
    index = carrier[512:].index(remove.TAGGED) + len(remove.TAGGED) - 1
    altered = bytearray(carrier)
    altered[512+index] ^= 1  # final '!' becomes a space
    damaged_crc = crc_hqx(altered, 0xffff)
    if damaged_crc == stored:
        raise AssertionError("damage must change the payload CRC")
    expected = bytearray(both)
    expected[offsets[-1]+index] ^= 1
    for stage in ("damaged", "rejected", "checked"):
        if (work / (stage + ".dsk")).read_bytes() != expected:
            raise AssertionError(f"wrong damaged payload at {stage} in {work}")
    if ((work / "restored.dsk").read_bytes() != both
            or (work / "rejected-b.dsk").read_bytes() != (work / "deleted-b.dsk").read_bytes()):
        raise AssertionError("repair failed or B0 changed during rejection")
    return dict(raw_offset=offsets[-1]+index, carrier_offset=512+index,
                stored_crc=stored, damaged_crc=damaged_crc)


def check_native(work, bare):
    commands = [step[0] for step in BEFORE + REJECT + RETRY]
    if ownership.frames(work, commands) != [
            b"\r", b"\r", b"B0 SOURCE REMOVED\r\n\r", direct.DIRECT + b"\r", direct.PROOF,
            b"\r", direct.PROOF, b"\r"]:
        raise AssertionError(f"incorrect rejection or retry in {work}")
    trace = work / "submit.trace"
    rows = trace.read_text().splitlines()
    gates = [bare, bare-chain.TEST] + [bare-control.BOTH]*4 + [bare-remove.HELLO]*2 + [bare]
    vectors = [f"F1A7 {v:04X}" for v in gates]
    probe = (work / "REJECT.COM").read_bytes()[:16].hex().upper()
    if (matrix.entry_vectors(rows) != vectors or matrix.owner_rows(rows) != [f"owner {v:04X} 00" for v in gates]
            or [r[5:] for r in rows if r.startswith("warm ")] != vectors[1:]
            or [r for r in rows if r.startswith("entry ")][3] != f"entry {vectors[3]} {probe}"):
        raise AssertionError(f"wrong direct caller, gateway or warm boot in {work}")
    return sha(trace)


def native(image, observer, base, work, profile, previous):
    ids, _, old, _ = profile
    bare = old - (64 if old & 255 == 0x46 else 0)

    def install(g, disks):
        return prepare(g, disks, ids)

    g, _, report = tables.session(image, observer, work, base, "APPEND", install,
                                  {A_DISK, remove.B_DISK}, NATIVE, install_drive="b")
    trace_sha256 = check_native(work, bare)
    disks = remove.check_cache(g, work, "source")
    if any(value != previous[key] for key, value in disks.items()):
        raise AssertionError("undamaged checkpoints differ from native control")
    disks.update(remove.check_deletion(g, work, report["initial"][remove.B_DISK]))
    damage = check_damage(g, work)
    disks["damaged"] = sha(work / "damaged.dsk")
    return dict(damage=damage, disks=disks, trace_sha256=trace_sha256,
                transcript_sha256=report["transcript_sha256"], stack_free=report["stack_free"])


def check_job(work, lengths, gap, bare):
    steps = BEFORE + ACTIVE + [("B:IN42",)] + RELEASE + CLEANUP
    (load, append, drop, stream, search, test, hello, active, manual, released, survivor,
     native_map, retry, absent, proof, single, unload, final, console) = ownership.frames(work, [r[0] for r in steps])
    prefix = b"A0> B:XSUB\r\n\r\n"
    reply = prefix + b"A0> B:REJECT\r\n" + direct.DIRECT + b"\r\n(xsub active)\r\n"
    if stream.count(reply) != 1:
        raise AssertionError(f"missing immediate rejection proof in {work}")
    matrix.check_positive([stream.replace(reply, prefix), search, manual, console])
    if not (load == append == retry == unload == b"\r" and drop == b"B0 SOURCE REMOVED\r\n\r"
            and test == released == chain.SERVICE and survivor == proof == direct.PROOF
            and hello == direct.PROOF + b"\n(xsub active)\r" and absent == b"TEST ABSENT\r\n\r"):
        raise AssertionError(f"unexpected provider output in {work}")
    for data, hook, size in ((active, True, control.BOTH), (native_map, False, control.BOTH),
                             (single, False, remove.HELLO), (final, False, 0)):
        qualify.memory(data, capacity.ROM, hook, size, lengths=lengths, gap=gap)

    gate = bare - control.BOTH
    page = gate - 0xa06
    rows = (work / "submit.trace").read_text().splitlines()
    before = [bare, bare-chain.TEST] + [gate]*4
    after = [gate]*4 + [bare-remove.HELLO]*4 + [bare]*3
    hooks = f"{page+47:04X} {page+6:04X}"
    owner = f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {gate:04X}"
    owners = [f"owner {v:04X} 00" for v in before] + [owner]*7 + [f"owner {v:04X} 00" for v in after]
    entries = [f"F1A7 {v:04X}" for v in before] + [hooks]*7 + [f"F1A7 {v:04X}" for v in after]
    warms = entries[1:]
    warms[len(before)+6] = f"F1A7 {page+6:04X}"  # WBOOT returns before BDOS
    reads = [f"input {hooks} 20", "returned 7 42415443483432", f"input {hooks} 20", "returned 6 4D414E55414C"]
    probe = (work / "REJECT.COM").read_bytes()[:16].hex().upper()
    if (matrix.owner_rows(rows) != owners or matrix.entry_vectors(rows) != entries
            or [r for r in rows if r.startswith("entry ")][len(before)] != f"entry {hooks} {probe}"
            or [r[5:] for r in rows if r.startswith("warm ")] != warms
            or [r for r in rows if r.startswith(("input ", "returned "))] != reads):
        raise AssertionError(f"incorrect owner, entry, restart or buffered input in {work}")


def media(g, work, initial_b, native):
    disks = remove.check_deletion(g, work, initial_b)
    if sha(work / "submitted-b.dsk") != disks["deleted_b"]:
        raise AssertionError("B0 changed during submission")
    for key, name in (("initial", "configured"), ("both", "both"), ("damaged", "damaged")):
        disks[key] = sha(work / (name + ".dsk"))
        if disks[key] != native[key]:
            raise AssertionError(f"wrong pre-submit {key} disk")
    # Isolate the one deleted $$$.SUB extent and its six counted records.
    # Check allocation against the still-live caches, including the unavailable one.
    unavailable = (work / "damaged.dsk").read_bytes()
    submitted = (work / "submitted.dsk").read_bytes()
    used = set(range(g.directory_blocks))
    slots = []
    if g.dsm >= 256:
        raise ValueError("expected focused image with byte allocation entries")
    for slot in range(g.drm + 1):
        pos = submit.resident.offset(g, slot // 4) + slot % 4 * 32
        old, new = unavailable[pos:pos+32], submitted[pos:pos+32]
        if old[0] != 0xe5:
            used.update(old[16:])
        elif old != new:
            slots.append((pos, new))
    if len(slots) != 1:
        raise AssertionError("expected one queue extent")
    pos, entry = slots[0]
    block = entry[16]
    if (entry != (b"\xe5" + submit.QUEUE + bytes((0, 0, 0, 1, block))).ljust(32, b"\0")
            or block in used or block > g.dsm or len(hooked.QUEUE)*128 > g.block_bytes):
        raise AssertionError("invalid queue entry or block collision")
    ranges = [(pos, pos+32)]
    for index, command in enumerate(reversed(hooked.QUEUE)):
        p = submit.resident.offset(g, block * (g.block_bytes // 128) + index)
        if submitted[p:p+len(command)+2] != bytes([len(command)]) + command.encode() + b"\0":
            raise AssertionError("wrong counted submission record")
        ranges.append((p, p+128))
    # The queue must stay deleted and unchanged through release and both
    # unloads. Outside it, every byte must match the corresponding native run.
    for name, key in (("submitted", "damaged"), ("active", "damaged"), ("released", "damaged"),
                      ("restored", "both"), ("hello", "hello"), ("bare", "bare")):
        path = work / ("disks/" + A_DISK if name == "bare" else name + ".dsk")
        data = bytearray(path.read_bytes())
        disks[name] = tables.digest(data)
        for lo, hi in ranges:
            if data[lo:hi] != submitted[lo:hi]:
                raise AssertionError(f"queue changed at {name}")
            data[lo:hi] = unavailable[lo:hi]
        if tables.digest(data) != native[key]:
            raise AssertionError(f"unexpected disk change at {name} in {work}")
    return disks


PREVIOUS = matrix.RECORD.parent.parent / "2026-12-16-cpmsim-rom/rom-xsub-cache-return.json"


def main(prototype, output):
    image, observer, base, reference = direct.inputs(prototype)
    previous = json.loads(PREVIOUS.read_text())
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    if (any(tables.digest(data) != reference["files"][k] for k, data in files.items())
            or previous["system_disk_sha256"] != base["source_disks"][A_DISK]
            or previous["observer_sha256"] != sha(observer)):
        raise ValueError("unexpected original utilities, image or observer")
    output.mkdir(parents=True)
    profiles = list(matrix.profiles())

    def exercise(profile):
        label = "".join(map(str, profile[0]))
        row = native(image, observer, base, output / "native" / label, profile, previous["profiles"][label]["disks"])
        print(label, "native PASS", flush=True)
        return label, row

    def job(profile):
        label = "".join(map(str, profile[0]))
        ids, lengths, old, _ = profile
        gap = 64 if old & 255 == 0x46 else 0
        work = output / "xsub" / label
        g, _, report = tables.session(image, observer, work, base, "LAST42",
                                      lambda g, disks: prepare(g, disks, ids, files),
                                      {A_DISK, remove.B_DISK}, JOB, install_drive="b")
        check_job(work, lengths, gap, old-gap)
        row = dict(trace_sha256=sha(work / "submit.trace"), transcript_sha256=report["transcript_sha256"],
                   stack_free=report["stack_free"],
                   disks=media(g, work, report["initial"][remove.B_DISK], results[label]["disks"]))
        print(label, "XSUB PASS", flush=True)
        return label, row

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(exercise, profiles))
        jobs = dict(pool.map(job, [p for p in profiles if p[2] & 255 in (6, 0x46)]))
    if len(results) != 32 or len(jobs) != 16:
        raise AssertionError("incomplete profile matrix")
    probes = {}
    for family, rows in (("native", results), ("xsub", jobs)):
        hashes = {sha(output / family / key / "REJECT.COM") for key in rows}
        if len(hashes) != 1:
            raise AssertionError("caller differs between settings")
        probes[family] = hashes.pop()
    sources = [Path(__file__), direct.SOURCE, chain.REFERENCE, PREVIOUS,
               *(Path(m.__file__) for m in (direct, hooked, chain, control, remove, matrix, ownership, qualify))]
    record = dict(inputs={p.name: sha(p) for p in sources}, system_disk_sha256=base["source_disks"][A_DISK],
                  observer_sha256=sha(observer), probe_sha256=probes, native=results, xsub=jobs)
    (output / "cache-payload.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
