#!/usr/bin/env python3
"""Check protected cpmsim COM boundaries and recovery on disposable media."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_ccp import assemble
from build_cpx_module import make_module
from fdf_format import select_fdf
from pds_layout import header, layout
from system_layout import LAYOUT
from test_cpmsim_rom_guard import ROM_START
from test_cpmsim_stat_maps import ROM, check_map
from test_z80pack_rom_boot import PROFILES, select_profile, stack_measurements, verified_boot
from test_z80pack_rom_storage import FIXTURES, digest, put

SCRIPT = r'''set timeout 15
set send_slow {1 .01}
spawn -noecho [lindex $argv 0] -z -x rom-boot.hex -d disks
expect_before {
 timeout {exit 1}
 eof {exit 1}
 -exact {ROM LIMIT FAIL} {exit 1}
 -exact {ROM HISTORY FAIL} {exit 1}
 -exact {WARM?} {exit 1}
}
expect -exact {ROM QUALIFICATION ACTIVE START=DF00 END=FFFF}
expect -exact [format {A0>  %cA0> } 13]
foreach cmd [lrange $argv 1 end] {
 send -s -- "$cmd\r"
 expect -exact [format {A0>  %cA0> } 13]
 if {$cmd eq "RSX LOAD TEST"} {
  file copy -force disks/drivea.dsk cached.dsk
 }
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


def assemble_probe(work, name, source):
    return assemble(Path.home() / "bin/z80asm", source, work / (name + ".COM"),
                    work / (name + ".lst"), 0x100)


def limits(work, b, choices, maximum, rsx):
    directory = header(*choices)
    plan = layout(directory, LAYOUT["SYSTEM"])
    owner = plan["low"]
    gate = owner - rsx - 3
    limit = maximum - rsx + 0x100
    if not 0 <= gate - limit < 128:
        raise AssertionError("unexpected COM record boundary")
    source = (FIXTURES / "rom-com-limit.mac").read_text()
    source = (f"LIMIT EQU {limit}\nGATE EQU {gate}\nOWNER EQU {owner}\n" + source)
    sign = b"BH\x01" if choices[0] else directory[:3]
    source = source.replace("@HEADER@", ",".join(map(str, directory)))
    source = source.replace("@SIGN@", ",".join(map(str, sign)))
    snap = assemble_probe(work, "SNAP", source.replace("@FULL@", "0"))
    fit = assemble_probe(work, "FIT", source.replace("@FULL@", "1"))
    if len(fit) > 256 or snap == fit:
        raise AssertionError("invalid first page")
    fit = fit.ljust(256, b"\0") + bytes((i >> 8) ^ (i & 255) for i in range(512, limit))
    # A distinct entry point makes accidental execution unambiguous.
    trap = bytes.fromhex("110b010e09cd0500c30000") + b"ROM LIMIT FAIL$"
    over = trap + fit[len(trap):] + bytes([0xa5]) * 128
    for name, data in (("SNAP", snap), ("FIT", fit), ("OVER", over)):
        put(b, name + ".COM", data)
    return gate, limit


SERVICE = "Function 182 found TEST\nTEST service returned 5253h"
TRANSIENT = "BetterCP/M on z80pack"
HELLO = "Hello from HELLO.CPX"
UP = "\x0b"


def session(work, simulator, label, steps, lengths, maximum, rsx, cpx):
    commands = [cmd for cmd, _ in steps]
    disks = work / "disks"
    fixed = {disk: disk.read_bytes() for disk in disks.glob("drive?.dsk")}
    env = dict(os.environ, CPMSIM_ROM_START=ROM_START)
    env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
    run = subprocess.run(["expect", "test.exp", str(simulator), *commands], cwd=work,
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
    text = run.stdout.decode("ascii", errors="replace").replace("\r", "")
    (work / (label + ".log")).write_text(text)
    if run.returncode or "System halted" not in text:
        raise AssertionError(f"{label}: cpmsim failed\n{text[-1400:]}")
    initial = digest(fixed[disks / "drivea.dsk"])
    # TEST creates an A0 reconstruction cache. Freeze the private image at
    # the first prompt after installation, before exercising any failures.
    if "RSX LOAD TEST" in commands:
        fixed[disks / "drivea.dsk"] = (work / "cached.dsk").read_bytes()
    if any(disk.read_bytes() != data for disk, data in fixed.items()):
        raise AssertionError(f"{label}: disk changed")
    stacks = stack_measurements(text)
    # Delimit by a fresh empty prompt. Ignore editor redraws on the first
    # line, and remove the extra prompt printed between queued commands.
    replies = text.split("\rA0>  \rA0> ")[1:-1]
    if len(replies) != len(steps):
        raise AssertionError(f"{label}: missing command prompt")
    evidence = []
    edge = None
    for (cmd, expected), reply in zip(steps, replies):
        output = reply.partition("\n")[2].replace("A0> ", "").replace("A0>", "").strip()
        output = "\n".join(line for line in output.splitlines() if line)
        if cmd == "STAT MEM":
            check_map(output.removeprefix("BetterCP/M Memory Map\n"), ROM, lengths, maximum, rsx, cpx)
            output = output.splitlines()[-1]
        elif cmd in ("B:SNAP", "B:FIT"):
            marker, sep, data = output.rpartition("ROM EDGE ")
            if not sep or marker.strip() != expected:
                raise AssertionError(f"{label}: bad {cmd} result: {output}")
            current = bytes.fromhex(data)
            if edge is None:
                edge = current
            if current != edge:
                raise AssertionError(f"{label}: boundary bytes changed at {cmd}")
            output = (marker + "ROM EDGE verified").strip()
        elif output != expected:
            raise AssertionError(f"{label}: {cmd!r} returned {output!r}, expected {expected!r}")
        evidence.append(["Up x " + str(len(cmd)) if cmd.startswith(UP) else cmd, output])
    result = {"steps": evidence, "exit_status": run.returncode, "initial_a_sha256": initial,
              "disk_sha256": {disk.name: digest(data) for disk, data in fixed.items()},
              "stack_free": {name: item["margin"] for name, item in stacks.items()}}
    return result, edge


def recovery(work, simulator, a, b, lengths, maximum):
    for suffix in ("CPX", "RSX"):
        put(a, "BROKEN." + suffix, b"!" * 128)
    # A relocated CPX descriptor, a decline entry and an init returning A=1.
    module = make_module(name="BADINIT", version=(1, 0), commands=["BADINIT"],
                         linked_base=0x8000, code=bytes.fromhex("000008800a800000afc93e01c9"),
                         relocations=[2, 4], init_offset=10)
    put(a, "BADINIT.CPX", module)
    source = (FIXTURES / "rom-history-reset.mac").read_text()
    put(b, "HIST.COM", assemble_probe(work, "HIST", source))
    tpa = f"TPA available: {(maximum - 1536) // 1024}K"
    cpx = "RCP.CPX\nHELLO.CPX\n"
    steps = [
        ("RSX LOAD TEST", ""), ("CPX LOAD HELLO", ""), ("STAT MEM", None),
        ("VAR KEEP=SAVED;HELLO %KEEP%", HELLO + " SAVED"), ("WARM", ""),
        (UP * 2, HELLO + " SAVED"), ("B:HIST BAD", "History reset."),
        ("B:HIST", "ROM HISTORY PASS"),
        ("HELLO %KEEP%;SVCTEST", HELLO + " SAVED\n" + SERVICE),
        # An invalid optional carrier remains requested but is skipped.
        ("CPX LOAD BROKEN", "CPX?"),
        ("CPX LIST", cpx + "BROKEN.CPX\n" + tpa + "\nCPX?"),
        ("HELLO", HELLO), ("CPX UNLOAD BROKEN", ""),
        # A failing initializer leaves the whole chain unpublished.
        ("CPX LOAD BADINIT", ""), ("HELLO", TRANSIENT),
        ("CPX UNLOAD BADINIT", ""), ("HELLO", HELLO),
        ("RSX LOAD BROKEN", "RSX module or profile error"), ("WARM", ""),
        ("CPX LIST", cpx + tpa), ("HELLO %KEEP%", HELLO + " SAVED"),
        ("RSX LIST", "TEST : BDOS 255\n" + tpa), ("SVCTEST", SERVICE),
        ("STAT MEM", None),
    ]
    result, _ = session(work, simulator, "recovery", steps, lengths, maximum, 1536, 8704)
    return result


def qualify(image: Path, simulator: Path, boot_hex: bytes, work: Path) -> dict:
    fmt = json.loads((image / "boot-format.json").read_text())
    geometry = select_fdf(Path(fmt["fdf"]), fmt["format"])
    (work / "rom-boot.hex").write_bytes(boot_hex)
    (work / "test.exp").write_text(SCRIPT)
    shutil.copyfile(image / "diskdefs", work / "diskdefs")
    disks = work / "disks"
    disks.mkdir()
    a, b = disks / "drivea.dsk", disks / "driveb.dsk"
    for disk in (a, b, disks / "drivec.dsk", disks / "drived.dsk"):
        shutil.copyfile(image / "rom-disks" / disk.name, disk)
    original = a.read_bytes()
    blank = b.read_bytes()
    if blank != b"\xe5" * geometry.image_bytes:
        raise AssertionError("capacity fixtures require a blank B disk")
    result = {"input_sha256": digest(original), "format": geometry.name, "cases": {}}
    for profile, (choices, lengths, maximum) in zip(("default", "minimum", "maximum"), PROFILES):
        for rsx in (0, 1536):
            label = profile + ("-test" if rsx else "-bare")
            a.write_bytes(original)
            select_profile(a, geometry.raw_record_map(), choices)
            b.write_bytes(blank)
            gate, limit = limits(work, b, choices, maximum, rsx)
            tpa = f"TPA available: {(maximum - rsx) // 1024}K"
            provider = "TEST : BDOS 255" if rsx else "No RSXs loaded"
            steps = [("RSX LOAD TEST", "")] if rsx else []
            steps += [("STAT MEM", None), ("HELLO", TRANSIENT), ("B:SNAP", ""),
                      ("B:FIT", "ROM FIT PASS"), ("B:SNAP", ""),
                      ("B:OVER", "FILE WILL NOT FIT"), ("B:SNAP", "")]
            if lengths[0]:
                steps.append((UP * 6, TRANSIENT))  # recall HELLO across both loads
            steps += [("STAT MEM", None), ("CPX LIST", "RCP.CPX\n" + tpa),
                      ("RSX LIST", provider + "\n" + tpa)]
            if rsx:
                steps.append(("SVCTEST", SERVICE))
            record, edge = session(work, simulator, label, steps, lengths, maximum, rsx, 8448)
            if len(edge) != gate - limit + 6:
                raise AssertionError(f"{label}: incomplete boundary snapshot")
            accepted = maximum - rsx
            record.update(accepted=accepted, rejected=accepted+128, gateway=gate,
                          edge_bytes=len(edge), gateway_and_next=edge[-6:].hex())
            result["cases"][label] = record
            print(f"PASS ROM capacity {label}: {accepted} accepted, {accepted+128} rejected")
    choices, lengths, maximum = PROFILES[2]
    a.write_bytes(original)
    select_profile(a, geometry.raw_record_map(), choices)
    b.write_bytes(blank)
    result["cases"]["recovery"] = recovery(work, simulator, a, b, lengths, maximum)
    print("PASS ROM HISTORY, CPX and RSX recovery")
    result["status"] = "PASS"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--simulator", type=Path, required=True)
    args = parser.parse_args()
    image = args.image_dir.resolve()
    _, boot_hex = verified_boot(image)
    with tempfile.TemporaryDirectory(prefix="bettercpm-rom-capacity-") as tmp:
        qualify(image, args.simulator.resolve(), boot_hex, Path(tmp))
