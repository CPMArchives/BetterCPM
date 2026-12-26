#!/usr/bin/env python3
"""Exercise CONFIG, saved settings and live disk bindings under the ROM guard."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from build_ccp import assemble
from fdf_format import select_fdf
from startup_record import build
from system_layout import LAYOUT
from test_cpmsim_rom_guard import ROM_START
from test_z80pack_rom_boot import stack_measurements, verified_boot
from test_z80pack_rom_storage import FIXTURES, digest, put

SCRIPT = r'''set timeout 12
set send_slow {1 .01}
set mode [lindex $argv 1]
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before {
 timeout {exit 1}
 eof {exit 1}
 -exact {ROM CONFIG 181 FAIL} {exit 1}
 -exact {WARM?} {exit 1}
 -exact {Restore PDSCONF.OVL} {exit 1}
}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
proc menu {} {
 expect -exact "Your choice: \[ \]\b\b"
}
proc back {} {
 # Let BDOS finish console output before sending the interrupt character.
 after 60
 send -- "\003"
 expect -exact {Configuration options:}
 menu
}
send -s -- "CONFIG\r"
expect -exact {Configuration options:}
menu
send -- F
if {[string match "bad-*" $mode]} {
 expect -exact {Pending startup command is invalid. Edit or clear it first.}
 expect -exact {Push ENTER for menu.}
 send -- "\r"
 expect -exact {Save pending cold-boot changes only}
 menu
 back
} else {
 if {$mode eq "reload"} {
  expect -exact {Active H/M/V bytes: 384 128 512 }
  expect -exact {Saved choices H/M/V: 3 1 3 }
 } else {
  expect -exact {Active H/M/V bytes: 192 0 0 }
  expect -exact {Saved choices H/M/V: 2 0 0 }
  expect -exact {Pending choices H/M/V: 2 0 0 }
  foreach op {A B C C C} {
   menu
   send -- $op
  }
  expect -exact {Active H/M/V bytes: 192 0 0 }
  expect -exact {Saved choices H/M/V: 2 0 0 }
 }
 expect -exact {Pending choices H/M/V: 3 1 3 }
 expect -exact {Pending PDS bytes (includes 12 metadata): 1036}
 expect -exact {Next cold boot maximum COM (no RSXs): 53376}
 menu
 back
 if {$mode ne "reload"} {
  send -- S
  expect -exact {Save pending cold-boot changes only}
  menu
  send -- A
  expect -exact {(Y/N)?}
  send -- Y
  if {$mode eq "denied"} {
   expect -exact {Save failed; restoration also failed.}
   expect -exact {Boot disk may be damaged. Use your backup.}
  } else {
   expect -exact {Pending cold-boot changes saved and verified.}
  }
  expect -exact {Push ENTER for menu.}
  send -- "\r"
  expect -exact {Save pending cold-boot changes only}
  menu
  back
  send -- F
  expect -exact {Active H/M/V bytes: 192 0 0 }
  if {$mode eq "denied"} {
   expect -exact {Saved choices H/M/V: 2 0 0 }
  } else {
   expect -exact {Saved choices H/M/V: 3 1 3 }
  }
  expect -exact {Pending choices H/M/V: 3 1 3 }
  menu
  back
 }
}
after 60
send -- "\003"
expect -exact [format {A0>  %cA0> } 13]
foreach step {current warm} {
 if {$step eq "warm"} {
  send -s -- "WARM\r"
  expect -exact [format {A0>  %cA0> } 13]
 }
 send -s -- "STAT MEM\r"
 if {$mode eq "reload"} {
  expect -exact {PDS bytes: total 1036; metadata 12; HISTORY 384; MCL 128; VAR 512}
  expect -exact {Maximum loadable COM: 53376 bytes}
 } else {
  expect -exact {PDS bytes: total 204; metadata 12; HISTORY 192; MCL 0; VAR 0}
  expect -exact {Maximum loadable COM: 54272 bytes}
 }
 expect -exact [format {A0>  %cA0> } 13]
}
if {$mode eq "reload"} {
 send -s -- "C:RDPH\r"
 expect -exact {ROM CONFIG 181 PASS}
 expect -exact [format {A0>  %cA0> } 13]
}
expect_before
send -s -- "BYE /Y\r"
expect {
 eof {}
 timeout {exit 1}
}
set result [wait]
if {[llength $result] != 4 || [lindex $result 2] != 0} {exit 1}
exit [lindex $result 3]
'''


def qualify(image: Path, simulator: Path, boot_hex: bytes, work: Path) -> dict:
    fmt = json.loads((image / "boot-format.json").read_text())
    geometry = select_fdf(Path(fmt["fdf"]), fmt["format"])
    (work / "rom-boot.hex").write_bytes(boot_hex)
    (work / "test.exp").write_text(SCRIPT)
    shutil.copyfile(image / "diskdefs", work / "diskdefs")
    disks = work / "disks"
    disks.mkdir()
    a, b, c, d = [disks / f"drive{x}.dsk" for x in "abcd"]
    for disk in (a, b, c, d):
        shutil.copyfile(image / "rom-disks" / disk.name, disk)
    original = a.read_bytes()
    source = (FIXTURES / "rom-config-dph.mac").read_text()
    binding = geometry.binding(1)
    rows = ["        DB " + ",".join(map(str, binding[i:i+16])) for i in range(0, 64, 16)]
    source = source.replace("        ; FDF_BINDING", "\n".join(rows))
    program = assemble(Path.home() / "bin/z80asm", source, work / "RDPH.COM",
                       work / "rdph.lst", 0x100)
    put(c, "RDPH.COM", program)
    fixed = {disk: disk.read_bytes() for disk in (b, c, d)}
    offsets = [128 * slot for slot in geometry.raw_record_map()[1:3]]
    results = {"format": geometry.name, "input_sha256": digest(original),
               "unchanged_sha256": {disk.name: digest(data) for disk, data in fixed.items()},
               "bcst_offsets": offsets, "probe_sha256": digest(program), "cases": {}}

    def seeded(record: bytes) -> bytes:
        raw = bytearray(original)
        for i, start in enumerate(offsets):
            raw[start:start+128] = record[i*128:(i+1)*128]
        return bytes(raw)

    def session(mode: str, expected: bytes, invalid: bool = False) -> None:
        before = a.read_bytes()
        env = dict(os.environ, CPMSIM_ROM_START=ROM_START)
        env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
        run = subprocess.run(["expect", "test.exp", str(simulator), mode], cwd=work,
                             env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             timeout=90)
        text = run.stdout.decode("ascii", errors="replace").replace("\r", "")
        if run.returncode or "System halted" not in text:
            raise AssertionError(f"CONFIG {mode}: cpmsim failed\n{text[-1300:]}")
        boot = text.split("A0>", 1)[0]
        ran_ver = any(line.startswith("BetterCP/M ") for line in boot.splitlines())
        if ("Invalid PDS; defaults." in boot) != invalid or ran_ver != (not invalid):
            raise AssertionError(f"CONFIG {mode}: unexpected startup\n{boot}")
        after = a.read_bytes()
        if after != expected or any(disk.read_bytes() != data for disk, data in fixed.items()):
            raise AssertionError(f"CONFIG {mode}: unexpected disk contents")
        stacks = stack_measurements(text)
        commands = ["CONFIG", "STAT MEM", "WARM", "STAT MEM"]
        if mode == "reload":
            commands.append("C:RDPH")
        results["cases"][mode] = {
            "before_sha256": digest(before), "after_sha256": digest(after),
            "changed_offsets": [i for i, (x, y) in enumerate(zip(before, after)) if x != y],
            "commands": commands + ["BYE /Y"],
            "messages": [line for line in text.splitlines() if line.startswith((
                "Invalid PDS", "BetterCP/M 1.", "Save failed", "Boot disk may",
                "Pending cold-boot changes saved", "Maximum loadable COM", "ROM CONFIG",
                "Pending startup command"))],
            "exit_status": run.returncode,
            "stack_free": {name: item["margin"] for name, item in stacks.items()},
        }
        print(f"PASS ROM CONFIG {mode}", flush=True)

    default = seeded(build("VER", system_base=LAYOUT["SYSTEM"]))
    saved = build("VER", system_base=LAYOUT["SYSTEM"], history=3, mcl=1, variables=3)
    expanded = seeded(saved)
    a.write_bytes(default)
    a.chmod(0o444)
    try:
        if os.access(a, os.W_OK):
            raise RuntimeError("run ROM CONFIG as a user subject to file write permissions")
        session("denied", default)
    finally:
        a.chmod(0o644)
    session("save", expanded)
    session("reload", expanded)
    for mode in ("bad-checksum", "bad-choice"):
        bad = bytearray(saved)
        if mode == "bad-checksum":
            bad[12] ^= 1
        else:
            bad[145] = 4
            bad[12:14] = bytes(2)
            struct.pack_into("<H", bad, 12, -sum(struct.unpack("<128H", bad)) & 0xffff)
        damaged = seeded(bad)
        a.write_bytes(damaged)
        session(mode, damaged, invalid=True)
    results["status"] = "PASS"
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--simulator", type=Path, required=True)
    args = parser.parse_args()
    image = args.image_dir.resolve()
    _, boot_hex = verified_boot(image)
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-config-") as tmp:
        qualify(image, args.simulator.resolve(), boot_hex, Path(tmp))
