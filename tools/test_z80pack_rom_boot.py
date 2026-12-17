#!/usr/bin/env python3
"""Boot the integrated z80pack ROM profile through its relocated cold path."""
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

from build_z80pack_rom_boot import intel_hex
from test_cpmsim_rom_guard import ROM_START
from system_layout import LAYOUT, PAIRED_XSUB
from fdf_format import select_fdf
from startup_record import build as startup_record

ROOT = Path(__file__).resolve().parents[1]


# Exercise the default window and both ends of the 1.x PDS range.
# (HISTORY, MCL, VAR choices), owner lengths, maximum whole-record COM.
PROFILES = (
    ((2, 0, 0), (192, 0, 0), 54272),
    ((0, 0, 0), (0, 0, 0), 54400),
    ((3, 1, 3), (384, 128, 512), 53376),
)


def select_profile(disk, slots, choices):
    raw = bytearray(disk.read_bytes())
    default = startup_record(system_base=LAYOUT["SYSTEM"])
    h, m, v = choices
    saved = startup_record(system_base=LAYOUT["SYSTEM"], history=h, mcl=m, variables=v)
    for i in range(2):
        start = slots[i+1]*128
        part = slice(i*128, (i+1)*128)
        if raw[start:start+128] != default[part]:
            raise AssertionError("expected fresh BCST on qualification copy")
        raw[start:start+128] = saved[part]
    disk.write_bytes(raw)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image-dir", type=Path,
                        default=ROOT / "build/z80pack")
    parser.add_argument("--simulator", type=Path,
                        default=Path.home() / "projects/git/z80pack/cpmsim/cpmsim")
    parser.add_argument("--rom-start")
    parser.add_argument("--stack-report", type=Path)
    args = parser.parse_args()
    image = args.image_dir.resolve()
    _, boot_hex = verified_boot(image)
    qualify(image, args.simulator.expanduser().resolve(), boot_hex,
            args.rom_start, args.stack_report)


def verified_boot(image: Path) -> tuple[dict, bytes]:
    """Bind cpmsim's exact launch bytes, including its start record, to the ROM."""
    manifest = json.loads(
        (image / "rom/rom-boot.json").read_text(encoding="ascii"))
    if (manifest["boot_integrated"] is not True or
            manifest["protected_xip_qualified"] is not False):
        raise AssertionError("ROM boot manifest overclaims or omits boot status")
    payload = (image / "rom/rom-boot.bin").read_bytes()
    # Keep earlier campaign images replayable with their own reloader layout.
    reference_counts = {
        bytes.fromhex("2a 01 00 e5 c3 00 01"): 47,  # save WBOOT and jump
        bytes.fromhex("cd 00 01 b7 c3 b0 f3"): 51,  # call and resume
    }
    if PAIRED_XSUB:
        reference_counts = {bytes.fromhex("cd 00 01 b7 c3 ab f3"): 51}
    if (payload[0x19:0x20] not in reference_counts or
            manifest["entry"] != (0xFE19 if PAIRED_XSUB else 0xFE1E) or manifest["stub_bytes"] != 34 or
            manifest["reloader_reference_count"] != reference_counts[payload[0x19:0x20]] or
            manifest["ccp_external_reference_count"] != 89 or
            manifest["spare_bytes"] != (453 if PAIRED_XSUB else 448)):
        raise AssertionError("accepted ROM boot layout changed")
    base = int(ROM_START, 16)
    if (manifest["base"] != base or manifest["end"] != 0x10000 or
            manifest["bytes"] != len(payload) or base + len(payload) != 0x10000):
        raise AssertionError("ROM boot payload does not span the protected region")
    if hashlib.sha256(payload).hexdigest() != manifest["sha256"]:
        raise AssertionError("ROM boot payload does not match its manifest")
    boot_hex = (image / "rom/rom-boot.hex").read_bytes()
    if boot_hex != intel_hex(payload, base, manifest["entry"]):
        raise AssertionError("ROM boot HEX does not match the verified payload and entry")
    return manifest, boot_hex


def stack_measurements(transcript: str) -> dict:
    """Apply the same protected stack bounds to boot and guest I/O runs."""
    pattern = re.compile(
        r"ROM STACK HIGH-WATER NAME=(\w+) LOW=([0-9A-F]{4}) "
        r"TOP=([0-9A-F]{4}) USED=(\d+) CAPACITY=(\d+) MARGIN=(\d+)")
    stacks = {
        match.group(1): {
            "low": int(match.group(2), 16),
            "top": int(match.group(3), 16),
            "used": int(match.group(4)),
            "capacity": int(match.group(5)),
            "margin": int(match.group(6)),
        }
        for match in pattern.finditer(transcript)
    }
    bias = 5 if PAIRED_XSUB else 0
    expected = {
        "loader": (LAYOUT["STACK_LOW"], LAYOUT["STACK_TOP"],
                   LAYOUT["STACK_TOP"] - LAYOUT["STACK_LOW"]),
        "system": (0xD624 + bias, 0xD644 + bias, 32),
        "bdos": (0xD70B + bias, 0xD733 + bias, 40),
    }
    if set(stacks) != set(expected):
        raise AssertionError(f"incomplete stack measurement: {stacks}")
    for label, (low, top, capacity) in expected.items():
        measured = stacks[label]
        if (measured["low"], measured["top"], measured["capacity"]) != (
                low, top, capacity):
            raise AssertionError(f"{label} stack layout changed: {measured}")
        if measured["used"] + measured["margin"] != capacity:
            raise AssertionError(f"{label} inconsistent stack measurement: {measured}")
        if measured["used"] <= 0 or measured["margin"] < 8:
            raise AssertionError(f"{label} stack lacks measured reserve: {measured}")
    return stacks


def qualify(image: Path, simulator: Path, boot_hex: bytes,
            rom_start: str | None, stack_report: Path | None) -> None:
    config_report = json.loads(
        (image / "rom/rom-config.json").read_text(encoding="ascii"))
    config_image = (image / "rom/rom-config.bin").read_bytes()
    config_source = (image / "config.bin").read_bytes()
    references = config_report["references"]
    if (config_report["bytes"] != 943 or
            config_report["relocation_words"] != len(references) or
            hashlib.sha256(config_source).hexdigest() !=
            config_report["source_sha256"] or
            hashlib.sha256(config_image).hexdigest() != config_report["sha256"]):
        raise AssertionError("ROM CONFIG relocation manifest changed")
    reproduced = bytearray(config_source)
    seen: set[int] = set()
    for reference in references:
        offset = reference["overlay_operand"]
        if offset in seen or offset + 1 in seen:
            raise AssertionError("ROM CONFIG relocation operands overlap")
        seen.update((offset, offset + 1))
        if int.from_bytes(config_source[offset:offset + 2], "little") != \
                reference["old_target"]:
            raise AssertionError("ROM CONFIG source operand changed")
        reproduced[offset:offset + 2] = \
            reference["new_target"].to_bytes(2, "little")
    if bytes(reproduced) != config_image:
        raise AssertionError("ROM CONFIG relocation is not reproducible")

    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-boot-") as temporary:
        work = Path(temporary)
        fmt = json.loads((image/"boot-format.json").read_text())
        slots = select_fdf(Path(fmt["fdf"]), fmt["format"]).raw_record_map()
        script = r'''set timeout 25
set send_slow {1 .02}
log_file -noappend [lindex $argv 3]
proc prompt {} {
 expect {
  -exact {A0>} {}
  timeout {puts "ROM PROMPT TIMEOUT"; exit 1}
  eof {puts "ROM UNEXPECTED EXIT"; exit 1}
 }
}
spawn [lindex $argv 0] -z -x [lindex $argv 1] -d [lindex $argv 2]
expect_before timeout {puts "ROM BOOT TIMEOUT"; exit 1}
if {[lindex $argv 4] ne ""} {
 expect -exact "ROM QUALIFICATION ACTIVE START=[lindex $argv 4] END=FFFF"
}
prompt
if {[lindex $argv 5] eq "default"} {
send -s -- "DIR\r"
expect -exact "RCP"
prompt
send -s -- "HELLO\r"
expect -exact "BetterCP/M on z80pack"
prompt
send -s -- "WARM\r"
prompt
send -s -- "DIR\r"
expect -exact "RCP"
prompt
send -s -- "CPX LIST\r"
expect -exact "RCP.CPX"
expect -exact "TPA available: 53K"
prompt
send -s -- "CPX LOAD HELLO\r"
prompt
send -s -- "CPX LIST\r"
expect -exact "RCP.CPX"
expect -exact "HELLO.CPX"
prompt
send -s -- "HELLO\r"
expect -exact "Hello from HELLO.CPX"
prompt
send -s -- "WARM\r"
prompt
send -s -- "HELLO\r"
expect -exact "Hello from HELLO.CPX"
prompt
send -s -- "CPX UNLOAD RCP\r"
prompt
send -s -- "HELLO\r"
expect -exact "Hello from HELLO.CPX"
prompt
send -s -- "CPX UNLOAD HELLO\r"
prompt
send -s -- "CPX LIST\r"
expect -exact "No CPXs loaded"
expect -exact "TPA available: 53K"
prompt
send -s -- "HELLO\r"
expect -exact "BetterCP/M on z80pack"
prompt
send -s -- "RSX LOAD ECHO\r"
prompt
send -s -- "RSX LIST\r"
expect -exact "ECHO : BDOS 199"
expect -exact "TPA available: 51K"
prompt
send -s -- "RSX UNLOAD ECHO\r"
prompt
send -s -- "RSX LIST\r"
expect -exact "No RSXs loaded"
expect -exact "TPA available: 53K"
prompt
}
proc memory {} {
 global argv
 send -s -- "STAT MEM\r"
 expect -exact [lindex $argv 6]
 expect -exact "Maximum loadable COM: [lindex $argv 7] bytes"
 prompt
}
memory
send -s -- "RSX LOAD TEST\r"
prompt
send -s -- "RSX LIST\r"
expect -exact "TEST : BDOS 255"
prompt
proc resolve {} {
 send -s -- "SVCTEST\r"
 expect -exact "Function 182 found TEST"
 expect -exact "TEST service returned 5253h"
 prompt
}
resolve
send -s -- "WARM\r"
prompt
resolve
send -s -- "RSX UNLOAD TEST\r"
prompt
send -s -- "RSX LIST\r"
expect -exact "No RSXs loaded"
prompt
memory
send -s -- "BYE /Y\r"
expect eof
exit [lindex [wait] 3]
'''
        test = work / "test.exp"
        test.write_text(script, encoding="ascii")
        launch = work / "rom-boot.hex"
        launch.write_bytes(boot_hex)
        env = dict(os.environ)
        env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
        if rom_start:
            env["CPMSIM_ROM_START"] = rom_start
        else:
            env.pop("CPMSIM_ROM_START", None)
        results = {}
        for name, (choices, lengths, maximum) in zip(("default", "minimum", "maximum"), PROFILES):
            disks = work / name
            shutil.copytree(image / "rom-disks", disks)
            select_profile(disks / "drivea.dsk", slots, choices)
            h, m, v = lengths
            owners = f"HISTORY {h}; MCL {m}; VAR {v}"
            report = work / (name+".txt")
            run = subprocess.run(
                ["expect", str(test), str(simulator),
                 str(launch), str(disks), str(report),
                 rom_start or "", name, owners, str(maximum)],
                cwd=work, env=env, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, timeout=90)
            if run.returncode:
                detail = report.read_text(errors="replace")[-1800:] if report.exists() else run.stdout[-1800:]
                raise AssertionError(f"ROM boot failed:\n{detail}")
            if stack_report:
                if not rom_start:
                    raise AssertionError("stack measurement requires protected ROM mode")
                transcript = report.read_text(errors="replace")
                stacks = stack_measurements(transcript)
                results[name] = dict(stacks=stacks, owners=lengths, maximum_com=maximum)
                stack_report.write_text(json.dumps(
                    {"stacks": results["default"]["stacks"], "profiles": results},
                    indent=2, sort_keys=True) + "\n", encoding="ascii")
            print(f"PASS {name} PDS, {maximum} COM bytes, Function 182 before and after WARM")
    protected = f" under enforced {rom_start}h protection" if rom_start else ""
    print("ROM cold entry verified" + protected + ": RAM initialized, relocated "
          "BIOS BOOT entered, relocated disk reloader reached A0>, DIR, "
          "transient execution, CPX load/list/reconstruction/unload, and "
          "dynamic RSX load/list/unload passed")


if __name__ == "__main__":
    main()
