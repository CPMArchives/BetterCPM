"""Test HELLO damage and retry with occupied A0 cache names. Default to slot 00."""
from __future__ import annotations

import argparse
from binascii import crc_hqx
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import struct

import cache_payload as payload
from cache_payload import A_DISK, ccp, chain, direct, hooked, matrix, remove, sha, submit, tables

# Match the slot byte and all but the last byte of the cache signature.
USER_FILES = {i: f"USER{i:02d}".encode() + bytes([i]) + b"DATBCPMRSC0" + bytes(n ^ i for n in range(18, 256))
              for i in range(5)}
START = ccp.START + payload.lines([("RSX LOAD TEST", "test"), *payload.BEFORE[1:]]) + payload.DAMAGE
NATIVE = START + payload.lines(payload.REJECT) + payload.REPAIR + payload.lines(payload.RETRY) + payload.STOP
JOB = (START + payload.lines(payload.ACTIVE) + hooked.MANUAL + payload.lines(payload.RELEASE)
       + payload.REPAIR + payload.lines(payload.CLEANUP) + payload.STOP)


def user_files(occupied):
    return {f"$$RSX{i:02d}.RSC": USER_FILES[i] for i in occupied}


def prepare(g, disks, ids, files, baseline, occupied):
    program = payload.prepare(g, disks, ids, files)
    disk = disks / A_DISK
    if sha(disk) != baseline["initial"]:
        raise AssertionError("wrong clean A image")
    for name, data in user_files(occupied).items():
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"wrong starting user file {name}")
    shutil.copyfile(disk, disks.parent / "configured.dsk")
    return program


def allocation_positions(g, work, slots):
    """Derive both descriptors, all cache records and each retirement independently."""
    if g.dsm >= 256 or g.block_bytes < 768:
        raise ValueError("expected focused 332 KiB disk")
    expected = bytearray((work / "configured.dsk").read_bytes())
    both = (work / "both.dsk").read_bytes()
    used = set(range(g.directory_blocks))
    entries = {}
    for i in range(g.drm + 1):
        p = submit.resident.offset(g, i // 4) + 32 * (i % 4)
        old, new = expected[p:p+32], both[p:p+32]
        if old[0] != 0xe5:
            used.update(old[16:])
        elif old != new:
            entries[bytes(new[1:12])] = (p, new[16])
    positions = []
    for drive, (name, size, stage) in enumerate((("TEST", 256, "test"), ("HELLO", 1024, "both"))):
        slot = slots[drive]
        filename = f"$$RSX{slot:02d} RSC".encode()
        if filename not in entries:
            raise AssertionError(f"missing expected slot {slot} for {name}")
        pos, block = entries[filename]
        if block in used or block > g.dsm:
            raise AssertionError("cache overlaps another file")
        used.add(block)
        positions.append(pos)
        expected[pos:pos+32] = (b"\0" + filename + bytes((0, 0, 0, 6, block))).ljust(32, b"\0")
        source = tables.readback(work / "disks" / A_DISK, name + ".RSX")
        if drive:
            source = remove.tagged(source)
        carrier = source[:14] + struct.pack("<H", size + 256) + source[16:]
        header = struct.pack("<HHBBBBH8s8sH", size, crc_hqx(carrier, 0xffff), drive, 0, slot,
                             ord("D"), 5, b"BCPMRSC1", name.encode().ljust(8), crc_hqx(carrier[:512], 0xffff))
        data = header.ljust(128, b"\0") + carrier
        if len(data) != 768:
            raise AssertionError("wrong carrier length")
        for n in range(6):
            p = submit.resident.offset(g, block * (g.block_bytes // 128) + n)
            expected[p:p+128] = data[128*n:128*(n+1)]
        if (work / (stage + ".dsk")).read_bytes() != expected:
            raise AssertionError(f"unexpected cache or user file change at {stage}")
    for pos, disk in zip(positions, (work / "hello.dsk", work / "disks" / A_DISK)):
        expected[pos] = 0xe5
        if disk.read_bytes() != expected:
            raise AssertionError(f"wrong cache retirement in {disk}")
    return positions


def check_allocation(g, work, slots=(1, 2)):
    allocation_positions(g, work, slots)
    return {key: sha(work / path) for key, path in (
        ("initial", "configured.dsk"), ("test", "test.dsk"), ("both", "both.dsk"),
        ("hello", "hello.dsk"), ("bare", "disks/" + A_DISK), ("damaged", "damaged.dsk"))}


def exercise(image, observer, base, work, profile, control, *, occupied=(0,), files=None, native=None):
    ids, lengths, old, _ = profile
    gap = 64 if old & 255 == 0x46 else 0
    slots = [i for i in range(5) if i not in occupied][:2]
    if len(slots) != 2:
        raise ValueError("need two free cache names")
    baseline = control["disks"]
    g, _, report = tables.session(image, observer, work, base, "LAST42" if files else "APPEND",
                                  lambda g, disks: prepare(g, disks, ids, files, baseline, occupied),
                                  {A_DISK, remove.B_DISK}, JOB if files else NATIVE, install_drive="b")
    initial_b = report["initial"][remove.B_DISK]
    row = dict(transcript_sha256=report["transcript_sha256"], stack_free=report["stack_free"])
    if files:
        payload.check_job(work, lengths, gap, old-gap)
        row["trace_sha256"] = sha(work / "submit.trace")
        disks = payload.media(g, work, initial_b, native["disks"])
        disks["test"] = sha(work / "test.dsk")
        if disks["test"] != native["disks"]["test"]:
            raise AssertionError("wrong TEST cache before submission")
    else:
        row["trace_sha256"] = payload.check_native(work, old-gap)
        disks = check_allocation(g, work, slots)
        disks.update(remove.check_deletion(g, work, initial_b))
        row["damage"] = payload.check_damage(g, work, slot=slots[1])
        for key in ("carrier_offset", "stored_crc", "damaged_crc"):
            if row["damage"][key] != control["damage"][key]:
                raise AssertionError(f"changed HELLO payload at {key}")
    if (any(disks[k] != baseline[k] for k in ("loaded_b", "deleted_b"))
            or any(row[k] != control[k] for k in ("trace_sha256", "stack_free"))
            or report["initial"][A_DISK] != disks["initial"]):
        raise AssertionError("occupied slot changed execution or B media")
    for name, data in user_files(occupied).items():
        if tables.readback(work / "disks" / A_DISK, name) != data:
            raise AssertionError(f"user file {name} changed")
    return dict(row, disks=disks)


def main(prototype, output, baseline, *, occupied=(0,), workers=4):
    image, observer, base, reference = direct.inputs(prototype)
    prior = json.loads(baseline.read_text())
    files = {k: (prototype / "pair/observed" / k).read_bytes() for k in ("XSUB.COM", "SUBMIT.COM", "IN42.COM")}
    helpers = [direct.SOURCE, chain.REFERENCE, payload.PREVIOUS, *(Path(m.__file__) for m in
               (direct, hooked, chain, payload.control, remove, matrix, payload.ownership, payload.qualify))]
    if (any(sha(p) != prior["inputs"][p.name] for p in helpers)
            or prior["system_disk_sha256"] != base["source_disks"][A_DISK]
            or prior["observer_sha256"] != sha(observer)
            or any(tables.digest(data) != reference["files"][k] for k, data in files.items())):
        raise ValueError("control record does not match these helpers, utilities or image")
    output.mkdir(parents=True)
    runs = {}
    profiles = list(matrix.profiles())
    for family in ("native", "xsub"):
        def run(profile):
            label = "".join(map(str, profile[0]))
            work = output / family / label
            options = {} if family == "native" else dict(files=files, native=runs["native"][label])
            result = exercise(image, observer, base, work, profile, prior[family][label], occupied=occupied, **options)
            if sha(work / "REJECT.COM") != prior["probe_sha256"][family]:
                raise AssertionError("changed direct caller")
            print(family, label, "PASS", flush=True)
            return label, result

        selected = [p for p in profiles if family == "native" or p[2] & 255 in (6, 0x46)]
        with ThreadPoolExecutor(max_workers=workers) as pool:
            runs[family] = dict(pool.map(run, selected))
        if set(runs[family]) != set(prior[family]) or len(runs[family]) != (32 if family == "native" else 16):
            raise AssertionError("incomplete PDS matrix")
    sources = [Path(__file__), Path(payload.__file__), baseline, *helpers]
    record = dict(inputs={p.name: sha(p) for p in sources}, system_disk_sha256=base["source_disks"][A_DISK],
                  observer_sha256=sha(observer), probe_sha256=prior["probe_sha256"],
                  **runs)
    if occupied == (0,):
        record["user_file_sha256"] = tables.digest(USER_FILES[0])
    else:
        record["user_files"] = {name: tables.digest(data) for name, data in user_files(occupied).items()}
    (output / "cache-occupied.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prototype", "output", "baseline"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve(), args.baseline.resolve())
