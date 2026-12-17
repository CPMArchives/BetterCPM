#!/usr/bin/env python3
"""Check the same STAT transient under both cpmsim boot paths."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fdf_format import select_fdf
from system_layout import LAYOUT, PAIRED_XSUB
from test_z80pack_rom_boot import PROFILES, select_profile, verified_boot

# Independent acceptance fixture. Pin the measured ROM link and its writable
# reservations so a table-generation error cannot validate its own output.
ROM = (
    (0xFE40, "Unused ROM"),
    (0xFE1E, "ROM boot entry"),
    (0xFE0B, "ROM RSX trampolines"),
    (0xFDF2, "ROM cold initializer"),
    (0xF476, "ROM RAM initialization template"),
    (0xF409, "ROM file services"),
    (0xF1A9, "ROM BIOS"),
    (0xEE3B, "ROM disk services"),
    (0xEC9C, "ROM extension services"),
    (0xDF9E, "ROM BDOS"),
    (0xDF00, "ROM system gateway"),
    (0xDE7D, "Unused RAM below ROM"),
    (0xDA7D, "Shared physical/module buffers"),
    (0xD9FD, "Directory transfer buffer"),
    (0xD9D4, "Active RSX reconstruction table"),
    (0xD794, "Drive tables and disk workspace"),
    (0xD770, "File service FCB"),
    (0xD764, "BIOS disk state"),
    (0xD73E, "Drive profiles and disk state"),
    (0xD733, "Extension state and RSX targets"),
    (0xD6C8, "BDOS state and private stack"),
    (0xD69D, "Gateway tail reserve"),
    (0xD68D, "Monitor, COM result and PATH"),
    (0xD650, "ECB and CPX profile"),
    (0xD644, "Gateway handoff reserve"),
    (0xD624, "System stack"),
    (0xD5D0, "Gateway entry reserve"),
)
if PAIRED_XSUB:
    # The five reclaimed bytes move the upper ROM blocks down. Live RAM
    # moves up by five bytes. BDOS and the system gateway stay pinned.
    ROM = tuple((address + (5 if address < 0xDF00 else -5 if address >= 0xEC9C else 0), label)
                for address, label in ROM)
RAM = (
    (LAYOUT["CEILING"], "Platform-reserved memory"),
    (LAYOUT["MODULEBUF"], "Shared physical/module buffers"),
    (LAYOUT["DIRBUF"], "Directory transfer buffer"),
    (LAYOUT["RSX_STATE"], "Active RSX reconstruction table"),
    (LAYOUT["TABLES"], "Drive tables and disk workspace"),
    (LAYOUT["FILE"], "Protected file services"),
    (LAYOUT["BIOS"], "BIOS"),
    (LAYOUT["DISK"], "Disk and extension support"),
    (LAYOUT["EXTENSIONS"], "Protected loader/extension services"),
    (LAYOUT["BDOS"], "BDOS and private state"),
    (LAYOUT["SYSTEM"], "System gateway, ECB and CPX profile"),
)

SCRIPT = r'''set timeout 20
set send_slow {1 .01}
if {[lindex $argv 1] eq ""} {
 spawn [lindex $argv 0] -z -d disks
} else {
 spawn [lindex $argv 0] -z -x [lindex $argv 1] -d disks
}
expect_before timeout {exit 1} eof {exit 1}
expect -exact {A0> _ }
proc snapshot {} {
 set f [open disks/drivea.dsk rb]
 set data [read $f]
 close $f
 return $data
}
foreach cmd {"STAT MEM" "RSX LOAD TEST" "STAT MEM" "WARM" "STAT MEM"
             "RSX UNLOAD TEST" "STAT MEM" "CPX UNLOAD RCP" "STAT MEM"} {
 if {$cmd eq "STAT MEM"} {set before [snapshot]}
 send -s -- "$cmd\r"
 if {$cmd eq "STAT MEM"} {expect -exact "Maximum loadable COM:"}
 expect -exact {A0> _ }
 if {$cmd eq "STAT MEM" && $before ne [snapshot]} {error "STAT MEM changed drive A"}
}
expect_before
send -s -- "BYE /Y\r"
expect eof
exit [lindex [wait] 3]
'''


def check_map(block, fixed, lengths, maximum, rsx, cpx):
    # TEST takes 1536 bytes. RCP takes 8448 bytes. The CCP takes 8704 bytes.
    pds = LAYOUT["SYSTEM"] - 12 - sum(lengths)
    native_low = pds - rsx
    gap = 64 if PAIRED_XSUB and native_low & 255 == 0x49 else 0
    gateway = native_low - gap - 3
    ccp = gateway - cpx - 8704
    rows = [*fixed, (pds, "PDS (persistent command data)")]
    if rsx:
        rows.append((native_low, "Loaded RSX allocation"))
    if gap:
        rows.append((native_low - gap, "Gateway alignment gap"))
    rows.append((gateway, "Dynamic CP/M gateway"))
    if cpx:
        rows.append((gateway - cpx, "Loaded CPX allocation"))
    rows.extend(((ccp, "CCP image"), (256, "Transient area below CCP"), (0, "CP/M page zero")))
    expected = ["High-Low    Bytes Owner"]
    end = 65536
    for low, label in rows:
        if not low < end:
            raise AssertionError((low, end, label))
        expected.append(f"{end-1:04X}-{low:04X} {end-low:05d} {label}")
        end = low
    h, m, v = lengths
    expected.append(f"PDS bytes: total {12+h+m+v}; metadata 12; HISTORY {h}; MCL {m}; VAR {v}")
    expected.append(f"Maximum loadable COM: {maximum-rsx} bytes")
    actual = block.strip().splitlines()
    if actual != expected:
        raise AssertionError(f"STAT MEM mismatch\n{block}\nExpected:\n" + "\n".join(expected))


def qualify(image: Path, simulator: Path, boot_hex: bytes | None = None):
    if boot_hex is None:
        _, boot_hex = verified_boot(image)
    fmt = json.loads((image / "boot-format.json").read_text())
    geometry = select_fdf(Path(fmt["fdf"]), fmt["format"])
    slots = geometry.raw_record_map()
    result = {}
    stat = (image / "rom/STAT.COM").read_bytes()
    for mode, fixed in (("ram", RAM), ("rom", ROM)):
        source = image / ("rom-disks" if mode == "rom" else "disks")
        # The development builder allocates files sequentially. Undo the FDF
        # record permutation and require the exact linked COM on both disks.
        raw = (source / "drivea.dsk").read_bytes()
        logical = b"".join(raw[start:start+128] for start in
                           (track * geometry.raw_track_bytes + slot * 128
                            for track in range(geometry.raw_tracks) for slot in slots))
        if not stat or logical[geometry.reserved_records*128:].count(stat) != 1:
            raise AssertionError(f"{mode} disk does not contain the paired STAT.COM")
        env = dict(os.environ)
        # Use the cpmrecv built with this simulator, as in the ROM boot probe.
        env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
        env.pop("CPMSIM_ROM_START", None)
        if mode == "rom":
            env["CPMSIM_ROM_START"] = "DF00"
        counts = []
        for choices, lengths, maximum in PROFILES:
            with tempfile.TemporaryDirectory(prefix="bettercpm-stat-") as tmp:
                work = Path(tmp)
                entry = ""
                if mode == "rom":
                    entry = "rom-boot.hex"
                    (work / entry).write_bytes(boot_hex)
                shutil.copytree(source, work / "disks", ignore=shutil.ignore_patterns("library"))
                disk = work / "disks/drivea.dsk"
                select_profile(disk, slots, choices)
                (work / "check.exp").write_text(SCRIPT, encoding="ascii")
                run = subprocess.run(["expect", "check.exp", str(simulator), entry],
                                     cwd=work, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, timeout=90)
                text = run.stdout.decode("ascii", errors="replace").replace("\r", "")
                if run.returncode:
                    raise AssertionError(f"{mode} session failed\n{text[-1200:]}")
                if mode == "rom" and "ROM QUALIFICATION ACTIVE START=DF00 END=FFFF" not in text:
                    raise AssertionError("missing write protection")
                maps = re.findall(r"BetterCP/M Memory Map\n(.*?Maximum loadable COM: \d+ bytes)", text, re.S)
                states = [(0, 8448), (1536, 8448), (1536, 8448), (0, 8448), (0, 0)]
                if len(maps) != len(states):
                    raise AssertionError(f"{mode} missing maps\n{text[-1400:]}")
                for block, (rsx, cpx) in zip(maps, states):
                    check_map(block, fixed, lengths, maximum, rsx, cpx)
                counts.append(len(maps))
        result[mode] = dict(maps=sum(counts), profiles=len(counts), fixed_rows=len(fixed),
                            disk_sha256=hashlib.sha256(raw).hexdigest())
        print(f"PASS STAT MEM {mode.upper()} {sum(counts)} complete maps across {len(counts)} profiles")
    result["stat_sha256"] = hashlib.sha256(stat).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--simulator", type=Path, required=True)
    args = parser.parse_args()
    qualify(args.image_dir.resolve(), args.simulator.resolve())
