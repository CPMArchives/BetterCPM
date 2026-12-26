#!/usr/bin/env python3
"""Exercise live BDOS writes and media changes under the cpmsim ROM guard."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_ccp import assemble
from fdf_format import select_fdf
from test_cpmsim_rom_guard import ROM_START
from test_z80pack_rom_boot import stack_measurements, verified_boot

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures/conformance"

SCRIPT = r'''set timeout 25
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before {
 timeout {exit 1}
 eof {exit 1}
 -exact {ROM FILE FAILED} {exit 1}
 -exact {WARM?} {exit 1}
 -exact {OR-0143 FAIL} {exit 1}
 -exact {OR-0143 FIXTURE} {exit 1}
}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
foreach op [lrange $argv 1 end] {
 if {$op eq "swap" || $op eq "reset"} {
  set mode [expr {$op eq "reset" ? "R" : "W"}]
  send -s -- "C:MEDIA $mode\r"
  expect -exact {OR-0143 SWAP LOGGED B NOW}
  # Replace the contents of the open private inode at the probe's CONIN gate.
  set src [open replacement.dsk rb]
  set dst [open disks/driveb.dsk r+]
  fconfigure $dst -translation binary
  fcopy $src $dst
  close $dst
  close $src
  send -- Y
  expect -exact {OR-0143 REPLACEMENT READ AND PROTECTED}
  if {$op eq "reset"} {
   expect -exact {OR-0143 RESET AND CREATE PASS}
  } else {
   expect -exact {Disk R/O}
  }
 } elseif {$op eq "readonly"} {
  send -s -- "C:ROMIO R0\r"
  expect -exact {File R/O}
 } elseif {$op eq "WARM"} {
  send -s -- "WARM\r"
 } else {
  send -s -- "C:ROMIO $op\r"
  expect -exact "ROM FILE PASS [string index $op 0]"
 }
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


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def put(disk: Path, name: str, data: bytes) -> None:
    """Use cpmtools as an independent writer for fixtures and expected images."""
    path = disk.parent.parent / name
    path.write_bytes(data)
    subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default", str(disk),
                    str(path), "0:" + name], cwd=path.parent, check=True)


def changed_records(before: bytes, after: bytes) -> list[int]:
    """Return raw 128-byte record indices, independent of the guest mapping."""
    return [i // 128 for i in range(0, len(before), 128)
            if before[i:i+128] != after[i:i+128]]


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
    blank = b.read_bytes()
    if blank != bytes([0xe5]) * geometry.image_bytes or c.read_bytes() != blank:
        raise AssertionError("expected blank B and C development media")

    # The existing media probe evicts B's directory with a lookup on A.
    # Use the shipped STAT.COM as its anchor so A can stay byte-identical.
    probe = (FIXTURES / "rom-file-io.mac").read_text()
    media = (FIXTURES / "media-change-probe.mac").read_text().replace(
        "'ANCHOR  DAT'", "'STAT    COM'")
    results = {"format": geometry.name, "sector_bytes": geometry.sector_bytes,
               "cases": {}}
    for name, source in (("ROMIO", probe), ("MEDIA", media)):
        program = assemble(Path.home() / "bin/z80asm", source, work / (name + ".COM"),
                           work / (name + ".lst"), 0x100)
        put(c, name + ".COM", program)
        results[name] = {"source_sha256": digest(source.encode("ascii")),
                         "com_sha256": digest(program)}
    fixed = {disk: disk.read_bytes() for disk in (a, c, d)}

    results["unchanged_sha256"] = {path.name: digest(data) for path, data in fixed.items()}

    def session(label, expected, *commands):
        # For the exchange cases measure guest changes against the replacement.
        before = b.read_bytes()
        baseline = before
        if label in ("swap", "reset"):
            baseline = (work / "replacement.dsk").read_bytes()
        env = dict(os.environ, CPMSIM_ROM_START=ROM_START)
        env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
        run = subprocess.run(["expect", "test.exp", str(simulator), *commands],
                             cwd=work, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=90)
        text = run.stdout.decode("ascii", errors="replace").replace("\r", "")
        if run.returncode or "System halted" not in text:
            raise AssertionError(f"{label}: cpmsim failed\n{text[-1200:]}")
        for disk, original in fixed.items():
            if disk.read_bytes() != original:
                raise AssertionError(f"{label}: {disk.name} changed")
        after = b.read_bytes()
        if after != expected:
            offset = next((i for i, (x, y) in enumerate(zip(after, expected)) if x != y),
                          min(len(after), len(expected)))
            raise AssertionError(f"{label}: B differs from the host image at offset {offset}")
        stacks = stack_measurements(text)
        results["cases"][label] = {
            "commands": list(commands),
            "messages": [line for line in text.splitlines()
                         if line.startswith(("ROM FILE PASS", "OR-0143", "Disk R/O", "File R/O"))],
            "exit_status": run.returncode,
            "stack_free": {name: item["margin"] for name, item in stacks.items()},
            "before_sha256": digest(before), "after_sha256": digest(after),
            "guest_changed_records": changed_records(baseline, after),
        }
        print(f"PASS ROM storage {label}", flush=True)

    ref = disks / "expected.dsk"
    guard = bytes(range(256)) * (geometry.block_bytes // 256)
    put(b, "GUARD.DAT", guard)
    original = bytes((n + i) & 255 for n in range(19) for i in range(128))
    ref.write_bytes(b.read_bytes())
    # cpmcp zero-pads allocated blocks. Supply the erased tail explicitly
    # and set the second entry's record count to the true EOF.
    allocated = ((len(original) + geometry.block_bytes - 1) // geometry.block_bytes
                 * geometry.block_bytes)
    put(ref, "PROBE.DAT", original.ljust(allocated, b"\xe5"))
    expected = bytearray(ref.read_bytes())
    entry = (geometry.reserved_records + geometry.raw_record_map()[0]) * 128 + 32
    if expected[entry:entry+12] != b"\0PROBE   DAT" or expected[entry+15] != allocated // 128:
        raise AssertionError("unexpected reference directory layout")
    expected[entry+15] = len(original) // 128
    session("create", expected, "W", "WARM", "V")

    # Locate the first data sector by its unique content in the host image.
    # Compare the *whole disk* after changing each individual subrecord.
    first = original[:geometry.sector_bytes]
    if expected.count(first) != 1:
        raise AssertionError("cannot locate unique probe sector")
    start = expected.index(first)
    if start % geometry.sector_bytes:
        raise AssertionError("probe is not physical-sector aligned")
    verify = "V"
    for n in range(geometry.sector_bytes // 128):
        pos = start + n * 128
        expected[pos:pos+128] = bytes(x ^ 128 for x in expected[pos:pos+128])
        session(f"overwrite_{n}", expected, verify, f"R{n}", "WARM", f"P{n}")
        verify = f"P{n}"
    session("cold", expected, verify)
    recovered = work / "recovered.dat"
    subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default", str(b),
                    "0:PROBE.DAT", str(recovered)], cwd=work, check=True)
    wanted = bytes(x ^ 128 for x in first) + original[len(first):]
    if recovered.read_bytes() != wanted:
        raise AssertionError("host extraction after cold boot differs from guest data")
    results["recovered_file_sha256"] = digest(wanted)
    expected[entry+9] |= 0x80  # file R/O
    b.write_bytes(expected)
    session("readonly", expected, "readonly")

    b.write_bytes(blank)
    put(b, "PROBE.DAT", b"")
    free = geometry.dsm + 1 - geometry.directory_blocks
    put(b, "FILL.DAT", bytes(free * geometry.block_bytes))
    session("full", b.read_bytes(), "F")

    for label in ("swap", "reset"):
        b.write_bytes(blank)
        put(b, "OLD.TXT", b"ORIGINAL SENTINEL\r\n\x1a")
        ref.write_bytes(blank)
        put(ref, "NEW.TXT", b"REPLACEMENT SENTINEL\r\n\x1a")
        (work / "replacement.dsk").write_bytes(ref.read_bytes())
        results["replacement_sha256"] = digest(ref.read_bytes())
        if label == "reset":
            put(ref, "CREATED.TXT", b"")
        session(label, ref.read_bytes(), label)
    results["status"] = "PASS"
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--simulator", type=Path, required=True)
    args = parser.parse_args()
    image = args.image_dir.resolve()
    _, boot_hex = verified_boot(image)
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-storage-") as tmp:
        qualify(image, args.simulator.resolve(), boot_hex, Path(tmp))
