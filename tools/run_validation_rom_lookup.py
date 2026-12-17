#!/usr/bin/env python3
"""Check CCP drive selection, transient loading and recovery on protected cpmsim."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_tables as tables
from build_ccp import LINK_BASE
from build_z80pack_image import symbols
from run_validation_returning import sha

HEADER = Path(__file__).with_name("cpmsim_lookup_trace.h")
RECORD = ccp.RECORD.with_name("rom-ccp-commands.json")
SELECTOR = RECORD.with_name("rcp-empty-selection.json")
CARDS = {"0485": "selection", "0486": "prefix", "0487": "primary",
         "0488": "preparation", "0489": "recovery"}
TEST = "suite/build/CCPTEST.COM"
CCPTEST_PASS = (b"\r\nSTATUS: P=Pass F=Fail -=Not-run O=Observed\r\n"
                b"CLASS:  R=Required N=Not-guaranteed S=Out-of-scope X=Profile\r\n\r\n"
                b"ITEM  S  C  OBSERVED\r\n----  -  -  " + b"-" * 58 + b"\r\n"
                b"0002  P  R  Transient program entered at 0100h\r\n\r\n"
                b"Summary: 1 pass, 0 fail, 0 error, 0 observations\r\n\r")
ARGS = b"NAME c:one.txt two.dat"
BIG = b"C:BIG one two"
DIR = b"DIR ONE.TXT"
INVALID = (b"NAME.COM", b"NAME.TXT", b"B::NAME")
MISSING = (b"C:NOEXIST", b"C:CCPTEST", b"NOEXIST")
# C:CCPTEST must fail even though the caller's B disk contains CCPTEST.COM.
LINES = (("A", b"B:CCPTEST /0002"), ("A", b"B:"),
         *(("B", line) for line in (
             b"NAME", b"CCPTEST /0002", DIR, b"C:DIR", b"C:NAME",
             b"C:NOEXIST", b"C:CCPTEST", b"NAME", b"NAME.COM", b"NAME.TXT", ARGS,
             b"B::NAME", b"NOEXIST", b"NAME", BIG, b"NAME", b"C:")),
         ("C", b"NAME"), ("C", b"B:"), ("B", b"NAME"), ("B", b"A:"), ("A", b"BYE /Y"))
SCRIPT = ccp.START + "".join(
    f"line [binary format H* {keys.hex()}] {following}\n"
    for (_, keys), (following, _) in zip(LINES[:-2], LINES[1:])) + ccp.STOP


def install_rcp(disk, module):
    # The source images predate the resident ERA/TYPE correction. Only
    # replace the file on a disposable A disk, retaining its record padding.
    old = tables.readback(disk, "RCP.CPX")
    padding = old[len(module):]
    if len(old) != (len(module) + 127) // 128 * 128 or set(padding) - {0, 26}:
        raise ValueError("unexpected RCP record layout")
    subprocess.run(["cpmrm", "-T", "raw", "-f", "bettercpm-default", str(disk), "0:RCP.CPX"],
                   cwd=disk.parent.parent, check=True)
    tables.put(disk, "RCP.CPX", module + padding)
    if tables.readback(disk, "RCP.CPX") != module + padding:
        raise AssertionError("incorrect RCP installation")


def prepare(disks, module, test):
    install_rcp(disks / "drivea.dsk", module)
    template = ccp.MARKER.read_text()
    work = disks.parent
    for drive, name in (("B", "NAME"), ("C", "NAME"), ("C", "DIR"), ("B", "DIR"), ("C", "BIG")):
        disk = disks / f"drive{drive.lower()}.dsk"
        label = drive + name
        binary = tables.assemble(Path.home() / "bin/z80asm", template.replace("@ID@", label),
                                 work / (label + ".COM"), work / (label + ".lst"), 0x100)
        if name == "BIG":
            binary = binary.ljust(65536, b"\0")
        tables.put(disk, name + ".COM", binary)
        if tables.readback(disk, name + ".COM") != binary:
            raise AssertionError(f"bad fixture {label}")
    tables.put(disks / "driveb.dsk", "ONE.TXT", b"READ\r\n\x1a")
    return test


def check_terminal(data):
    for drive, _, command, output in ccp.terminal_frames(data, LINES):
        if command.endswith(b":"):
            expected = b"\r"
        elif command in INVALID + MISSING:
            expected = b"\n?\r"
        elif command == BIG:
            expected = b"\r\nFILE WILL NOT FIT\r\n\r"
        elif command == DIR:
            expected = b"\r\nB0: ONE      TXT\r\n\r"
        elif command.endswith(b"CCPTEST /0002"):
            expected = CCPTEST_PASS
        else:
            target = "C" if command.startswith(b"C:") else drive
            name = "DIR" if command == b"C:DIR" else "NAME"
            tail = " C:ONE.TXT TWO.DAT" if command == ARGS else ""
            expected = f"MARK {target}{name} DU {target}/00 TAIL[{tail}]\r\n\r".encode()
        if output != expected:
            raise AssertionError(f"{drive} {command!r}: unexpected output {output[:120]!r}")


def layout(image, listing):
    fields = ccp.offsets(image, listing)
    labels = symbols(listing)
    for name in ("CCP_MKTAIL", "CCP_LOP", "CCP_FCB"):
        fields[name] = labels[name] - LINK_BASE
    boot = ccp.boot.layout(image)
    fields.update(DMA=boot["DMA"], WARM_VECTOR=boot["BIOS_ENTRY"] + 3)
    rom = image / "rom"
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    done, = [r["new_target"] for r in refs if r["source"].strip() == "JP LY_COMDONE"]
    base = json.loads((rom / "rom-image.json").read_text())["base"]
    gateway = (rom / "rom-boot.bin").read_bytes()[done-base:done-base+32]
    # Historical images push WBOOT. The paired cpmsim gateway now calls
    # 0100h and resumes at OR A / JP SYS_RETLINK inside the protected page.
    legacy = bytes.fromhex("c2 00 00 2a 01 00 e5 c3 00 01")
    direct = bytes.fromhex("c2 00 00 cd 00 01 b7 c3")
    if gateway.count(legacy) == 1:
        jump = gateway.index(legacy) + 7
    elif gateway.count(direct) == 1:
        jump = gateway.index(direct) + 3
        fields["CCP_RETURN"] = done + jump + 3
    else:
        raise ValueError("unexpected protected COM gateway")
    fields.update(COMDONE=done, COM_JUMP=done + jump)
    return fields


def fcb(drive=0, name=b"", ext=b""):
    return (bytes([drive]) + name.ljust(8) + ext.ljust(3)).hex().upper()


def check_trace(work, image):
    disks = work / "disks"
    path = work / "lookup.trace"
    expected = []
    reloader = (image / "rom/rom-reloader.bin").read_bytes()
    for drive, keys in LINES:
        expected.extend([f"read {drive} 0", "verb " + keys.upper().hex().upper()])
        if keys.endswith(b":"):
            expected.append("loop")
            continue
        if keys == DIR:
            expected.extend(["handled", "loop"])
            continue
        expected.append("load")
        if keys in INVALID:
            expected.append("loop")
            continue
        token, space, arguments = keys.upper().partition(b" ")
        target, colon, name = token.rpartition(b":")
        number = target[0] - 64 if colon else 0
        expected.append("open " + fcb(number, name, b"COM"))
        if keys in MISSING:
            if not colon:  # Standard's default PATH also tries A0.
                expected.append("open " + fcb(1, name, b"COM"))
            expected.append("loop")
            continue
        expected.append("prepare")
        if keys == BIG:
            expected.extend(["result FF", "abort", "wboot",
                             "image " + reloader[:16].hex().upper(), "recovery"])
            continue
        entry = target.decode() if colon else drive
        binary = tables.readback(disks / f"drive{entry.lower()}.dsk", name.decode() + ".COM")
        expected.extend(["result 00", "jump", "image " + binary[:16].hex().upper()])
        if keys == ARGS:
            first, second = fcb(3, b"ONE", b"TXT"), fcb(0, b"TWO", b"DAT")
        else:
            first, second = fcb(0, arguments), fcb()
        tail = space + arguments
        counted = (bytes([len(tail)]) + tail + b"\0").hex().upper()
        expected.append(f"entry {entry} 0 0080 {first} {second} {counted}")
    actual = path.read_text().splitlines()
    if actual != expected:
        for index, (got, want) in enumerate(zip(actual, expected)):
            if got != want:
                raise AssertionError(f"event {index}: expected {want}, got {got}")
        raise AssertionError(f"expected {len(expected)} events, got {len(actual)}")
    return dict(trace_sha256=sha(path), selection=["A0", "B0", "C0", "B0", "A0"],
                prefix=["B:CCPTEST /0002", "C:DIR", "C:NAME", "C:NOEXIST", "C:CCPTEST"],
                primary=["NAME", "NAME.COM", "NAME.TXT"],
                preparation=dict(resident=DIR.decode(), transient=ARGS.decode(),
                                 oversized=BIG.decode(), result="FF, JP 0000h, WBOOT, reloader",
                                 dma="0080"),
                recovery=[k.decode() for k in INVALID + MISSING])


def ram_check(image, simulator, work, stock, module):
    disks = work / "disks"
    shutil.copytree(stock / "disks", disks)
    shutil.copyfile(image / "diskdefs", work / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", disks / "drivea.dsk")
    install_rcp(disks / "drivea.dsk", module)
    return run_ram(simulator, work, SCRIPT, check_terminal)


def run_ram(simulator, work, script, validate, *, expected_writes=None):
    disks = work / "disks"
    before = returning.disks_at(disks)
    script = script.replace(" -x rom-boot.hex", "").replace(
        "ROM QUALIFICATION ACTIVE START=DF00 END=FFFF", "Booting...")
    (work / "ram.exp").write_text(script)
    env = dict(os.environ)
    env.pop("CPMSIM_ROM_START", None)
    env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
    log = work / "transcript.bin"
    with log.open("wb") as stream:
        subprocess.run(["expect", "ram.exp", str(simulator)], cwd=work, env=env, stdout=stream,
                       stderr=subprocess.STDOUT, check=True, timeout=90)
    validate(log.read_bytes())
    expected = dict(before)
    if expected_writes:
        expected.update(expected_writes)
    if returning.disks_at(disks) != expected:
        raise AssertionError("unexpected RAM boot disk changes")
    return dict(disks=before, transcript_sha256=sha(log))


def run(image, simulator, traced, work, base, test, module):
    # The reader campaign placed its probe on D. B and C were blank.
    source = dict(base["initial"])
    source["drived.dsk"] = source["drivec.dsk"]
    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        directory = work / variant
        baseline = dict(base, source_disks=source, simulator_sha256=sha(binary))
        _, _, report = tables.session(image, binary, directory, baseline, "CCPTEST",
                                      lambda g, disks: prepare(disks, module, test),
                                      set(), SCRIPT, install_drive="b")
        check_terminal((directory / "transcript.bin").read_bytes())
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed", image)
    ram = ram_check(image, simulator, work / "ram", work / "stock", module)
    return dict(stock, **trace, ram=ram, observed_transcript_sha256=watched["transcript_sha256"],
                image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])


def observer(simulator, output, fields, *, source=HEADER, callback="observe_lookup"):
    header = "".join(f"#define {key} {value}\n" for key, value in fields.items())
    traced = ccp.transfers.observer(simulator, output / "observer", header + source.read_text(),
                                    callback)
    (traced.parent / "srctools").symlink_to(simulator.parent / "srctools")
    for variant, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{variant}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)
    return traced


def qualify(images, simulator, suite, listing, rcp, output):
    prior = json.loads(RECORD.read_text())
    reader = json.loads(ccp.RECORD.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    catalog = returning.catalog_for(suite)
    program_hash = returning.pinned(suite, TEST)
    if (prior["baseline_sha256"] != sha(ccp.RECORD) or prior["suite_revision"] != returning.SUITE
            or set(images) != set(prior["runs"]) or sha(simulator) != prior["simulator_sha256"]
            or sha(ccp.MARKER) != prior["marker_sha256"]
            or sha(rcp) != json.loads(SELECTOR.read_text())["carrier_sha256"]):
        raise ValueError("unexpected protected CCP campaign inputs or RCP module")
    output.mkdir(parents=True, exist_ok=False)
    previous = output / "previous"
    previous.mkdir()
    owners = {**ccp.CARDS, **ccp.COMMAND_CARDS}
    cards = {**reader["controlled_phases"], **owners}
    if (cards != prior["controlled_phases"]
            or tables.supplement(catalog, history, previous, cards, ccp_cards=owners) != prior["required"]
            or sha(previous / "cards.tsv") != prior["cards_sha256"]):
        raise ValueError("previous command ledger mismatch")
    fields = layout(images["332-focused"], listing)
    # Listing headers contain the build time. Pin the actual relocation
    # offsets and the verified ROM, while recording this run's listing hash.
    if any(fields[key] != value for key, value in prior["layout"].items()):
        raise ValueError("CCP offsets changed since the command campaign")
    for image in images.values():
        manifest, _ = returning.verified_boot(image)
        if (layout(image, listing) != fields
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError("inconsistent protected layout or CCP")
    traced = observer(simulator, output, fields)
    runs = {}
    for label, image in images.items():
        result = run(image, simulator, traced, output / label, reader["runs"][label],
                     (suite / TEST).read_bytes(), rcp.read_bytes())
        if result["program_sha256"] != program_hash:
            raise AssertionError("CCPTEST changed during qualification")
        runs[label] = result
        print(label, "protected and RAM PASS", list(CARDS), result["stack_free"])
    cards.update(CARDS)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards={**owners, **CARDS})
    report = dict(scope="CCP lookup, transient entry and recovery with corrected RCP",
                  baseline_sha256=sha(RECORD), selector_sha256=sha(SELECTOR), rcp_sha256=sha(rcp),
                  suite_revision=returning.SUITE, simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), observer_header_sha256=sha(HEADER),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  runner_sha256=sha(Path(__file__)), ccp_runner_sha256=sha(Path(ccp.__file__)),
                  marker_sha256=sha(ccp.MARKER), listing_sha256=sha(listing), layout=fields,
                  cards_sha256=sha(output / "cards.tsv"), required=counts,
                  controlled_phases=cards, runs=runs)
    (output / "rom-ccp-lookup.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "ccp-listing", "rcp", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.ccp_listing.resolve(),
            args.rcp.resolve(), args.output.resolve())
