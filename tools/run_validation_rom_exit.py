#!/usr/bin/env python3
"""Verify failed COM loading and transient termination on paired Standard cpmsim disks."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from system_layout import PAIRED_XSUB

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_lookup as lookup
import run_validation_rom_path as search
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = search.RECORD.with_name("rom-ccp-path.json")
HEADER = Path(__file__).with_name("cpmsim_exit_trace.h")
ENTRY = "suite/build/ENTRYTST.COM"
PAUSE = b"Press Enter to run the test: "
JUMP = b"CCPTEST /0025"
RET = b"CCPTEST /0028"
ZERO = b"ENTRYTST /0026"
ENTRY_RET = b"ENTRYTST /0027"
WBOOT = b"ENTRYTST /0595"
PAUSED = (JUMP, RET, ZERO, ENTRY_RET, WBOOT)
SHORT = b"D:SHORT"
GOOD = b"C:SHORT"
TINY = b"TINY"
CHECK = b"CCPTEST /0002"
FIXTURE = tables.FIXTURES / "rom-exit.mac"
EXITS = {b"XJUMP": "JP 0", b"XZERO": "LD C,0\n        CALL 5", b"XRET": "RET"}
PROBES = (GOOD, SHORT, JUMP, RET, ZERO, ENTRY_RET, WBOOT, TINY, *EXITS)
ROUND = (("A", b"B:"), *(("B", cmd) for probe in PROBES for cmd in (probe, CHECK)), ("B", b"A:"))
LINES = (("A", b"PATH"), *ROUND, ("A", b"PATH $$"), *ROUND,
         ("A", b"PATH /DEFAULT"), ("A", b"BYE /Y"))
CCP_CARDS = {"0025": "jump_zero", "0028": "entry_word", "0501": "partial_read",
             "0504": "exit_comparison"}
ENTRY_CARDS = {"0026": "function_zero", "0595": "reconstruction"}


# The guided tests return to a usable prompt. The pinned ledger also
# specifies a return without WBOOT, so report the difference separately.
WITHHELD = ("0027", "0503", "0509")
LEDGER = "docs/ledger/Compatibility Ledger.txt"


def script(lines):
    commands = [ccp.START]
    for (_, cmd), (drive, _) in zip(lines[:-1], lines[1:]):
        if cmd in PAUSED:
            commands.append(f'send -s -- "{cmd.decode()}\\r"\nexpect -exact {{{PAUSE.decode()}}}\n'
                            f'send -- "\\r"\nexpect -exact "{drive}0>  \\r{drive}0> "\n')
        else:
            commands.append(f"line [binary format H* {cmd.hex()}] {drive}\n")
    return "".join(commands) + ccp.STOP.removeprefix("line A: A\n")


def prepare(g, disks, entry, *, direct=False):
    work = disks.parent
    source = ccp.MARKER.read_text().replace("@ID@", "SHORT")
    binary = tables.assemble(Path.home() / "bin/z80asm", source, work / "SHORT.COM",
                             work / "short.lst", 0x100)
    if len(binary) > g.block_bytes:
        raise ValueError("marker must fit in the first block")
    # Identical files, except D claims one more record with no block to back it.
    block = binary.ljust(g.block_bytes, b"\xa5")
    blocks = [g.directory_blocks]
    for drive, extra in (("c", 0), ("d", 1)):
        extent = tables.extent(g, b"SHORT   COM", blocks, len(block) // 128 + extra)
        disk = disks / f"drive{drive}.dsk"
        disk.write_bytes(tables.fixture(g, extent, blocks, block))
    if tables.readback(disks / "drivec.dsk", "SHORT.COM") != block:
        raise AssertionError("incorrect control marker")
    b = disks / "driveb.dsk"
    probes = {"ENTRYTST.COM": entry, "TINY.COM": b"\xc9" + bytes(127)}
    for cmd, instruction in EXITS.items():
        name = cmd.decode()
        source = FIXTURE.read_text()
        if direct:
            # Mark C read-only before leaving C7. Place the full-size COM's
            # final RET in the last byte of the last whole record.
            source = source.replace("        LD DE,0200H", "        LD C,28\n        CALL 5\n        LD DE,0200H")
            if cmd == b"XRET":
                instruction = "JP 0D4FEH"
        source = source.replace("; @exit@", instruction)
        probes[name + ".COM"] = tables.assemble(Path.home() / "bin/z80asm", source,
                                                work / (name + ".COM"), work / (name + ".lst"), 0x100)
    if direct:
        probes["XRET.COM"] = probes["XRET.COM"].ljust(54270, b"\xa5") + b"\x37\xc9"  # SCF / RET
    for name, data in probes.items():
        tables.put(b, name, data)
        if tables.readback(b, name) != data:
            raise AssertionError(f"incorrect {name}")
    return block


def manual(cmd):
    item = cmd[-4:]
    heading = lookup.CCPTEST_PASS.split(b"0002  P", 1)[0] + item + b"  -  R  "
    if cmd in (JUMP, RET):
        action, finish = ((b"jumps through address 0000h", b"jump") if cmd == JUMP else
                          (b"restores the entry stack and executes RET", b"return"))
        text = (b"Run: " + cmd + b"\r\n\r\nThis " + action + b".\r\n"
                b"SUCCESS: CP/M returns with a usable CCP prompt.\r\n"
                b"CCPTEST cannot print a result after the " + finish + b".\r\n")
    else:
        action = {ZERO: b"calls BDOS C=0", ENTRY_RET: b"restores the original entry stack and executes RET",
                  WBOOT: b"jumps through 0000h to invoke WBOOT"}[cmd]
        success, finish = ((b"CP/M reconstructs a usable CCP prompt", b"WBOOT") if cmd == WBOOT else
                           (b"control returns to the CCP with a usable prompt", b"it terminates"))
        text = (b"Run " + cmd + b" manually\r\n\r\nThis " + action + b".\r\nSUCCESS: " + success +
                b".\r\nENTRYTST cannot print a result after " + finish + b".\r\n")
    return heading + text + PAUSE + b"\r\r\n\r"


def check_terminal(data):
    responses = {GOOD: b"MARK SHORT DU C/00 TAIL[]\r\n\r", SHORT: b"\r\nREAD ERROR\r\n\r",
                 b"PATH": search.DEFAULT, b"PATH $$": search.CURRENT, b"PATH /DEFAULT": search.DEFAULT,
                 b"XJUMP": b"VIA ZERO\r\n\r", CHECK: lookup.CCPTEST_PASS,
                 **{cmd: manual(cmd) for cmd in PAUSED}}
    for drive, _, cmd, output in ccp.terminal_frames(data, LINES):
        if output != responses.get(cmd, b"\r"):
            raise AssertionError(f"{drive} {cmd!r}: unexpected output {output[-140:]!r}")


def check_trace(work, image, fields, block):
    warm = f"{fields['WARM_VECTOR']:04X}"
    bdos = f"{fields['BDOS']:04X}"
    gate = "D506" if PAIRED_XSUB else "D501"
    policy = 0
    direct = "CCP_RETURN" in fields
    target = f"{fields.get('CCP_RETURN', fields['WARM_VECTOR']):04X}"

    def state(phase, drive, user=0):
        return (f"{phase} {drive} {user} 0080 C3 {warm} 95 {ord(drive)-65:02X} "
                f"C3 {gate} C3 {bdos} {policy:02X}")

    def identity(data):
        return "image " + data[:64].hex().upper()

    reloader = identity((image / "rom/rom-reloader.bin").read_bytes())
    expected = []
    installed = {}
    for drive, cmd in LINES:
        expected.append(state("prompt", drive))
        if cmd.endswith(b":"):
            continue
        selected = "D" if cmd == SHORT else "C" if cmd == GOOD else drive
        if cmd == SHORT:
            # The complete first block reached 0100h. No jump to it may
            # occur before warm boot places the reloader at that address.
            expected.extend(["result FE", "partial " + block.hex().upper(), "zero C2"])
        else:
            if cmd == GOOD:
                data = block
            else:
                disk = work / "disks" / f"drive{drive.lower()}.dsk"
                name = cmd.split()[0].decode() + ".COM"
                if (drive, name) not in installed:
                    installed[drive, name] = tables.readback(disk, name)
                data = installed[drive, name]
            expected.extend(["result 00", "jump", identity(data), f"entry {selected} 0 0080 {target}"])
            if cmd == b"BYE /Y":
                continue
            if cmd in (RET, ENTRY_RET, TINY, GOOD, b"XRET"):
                expected.append("ret " + target)
            elif cmd in (ZERO, b"XZERO"):
                expected.append("function0")
            else:
                # /0002 returns conditionally through the suite's private
                # zero word. The explicit jump probes execute JP 0000h.
                expected.append("zero C8" if cmd == CHECK else "zero C3")
        opcode = "C9" if expected[-1].startswith(("ret ", "function0")) else "C3"
        # WBOOT reconstructs the CCP on the transient's live DU. CCP_RESTART
        # then recovers the original command DU before the next prompt.
        live, user = ("C", 7) if cmd in EXITS else (selected, 0)
        operands = "0140 014B 0200" if cmd in EXITS else f"{warm} {gate} 0080"
        if cmd == b"PATH $$":
            policy = 1
        if cmd == b"PATH /DEFAULT":
            policy = 0
        if direct and expected[-1].startswith("ret "):
            if cmd == b"XRET":
                expected.append("last-record")
            # A is logged by reconstruction, B by the caller, C by the
            # qualified marker or the state-changing probe.
            login = 7 if live == "C" else 3
            readonly = 4 if cmd == b"XRET" else 0
            expected.append(f"continue {live} {user} {operands} {login:04X} {readonly:04X}")
        else:
            expected.append(f"warm {opcode} {live} {user} {operands}")
        expected.extend([reloader, state("ccp", live, user)])
    path = work / "exit.trace"
    actual = path.read_text().splitlines()
    if actual != expected:
        for i, (got, want) in enumerate(zip(actual, expected)):
            if got != want:
                raise AssertionError(f"event {i}: expected {want[:100]}, got {got[:100]}")
        raise AssertionError(f"expected {len(expected)} events, got {len(actual)}")
    return sha(path)


def run(image, simulator, traced, work, base, fields, test, entry):
    receipt = image / "rom/rom-xip-qualification.json"
    xip = json.loads(receipt.read_text())
    if (not xip["protected_xip_qualified"] or xip["system_disk_sha256"] != base["source_disks"]["drivea.dsk"]
            or xip["simulator_sha256"] != sha(simulator)
            or any(xip[key] != base[key] for key in ("image_sha256", "hex_sha256"))):
        raise ValueError("invalid protected boot receipt")
    reports = []
    blocks = []

    def seed(g, disks):
        blocks.append(prepare(g, disks, entry, direct="CCP_RETURN" in fields))
        return test

    for variant, binary in (("stock", simulator), ("observed", traced)):
        directory = work / variant
        baseline = dict(base, simulator_sha256=sha(binary))
        _, _, report = tables.session(image, binary, directory, baseline, "CCPTEST", seed,
                                      set(), script(LINES), install_drive="b")
        check_terminal((directory / "transcript.bin").read_bytes())
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    if blocks[0] != blocks[1] or len(blocks[0]) != fields["BLOCK_BYTES"]:
        raise AssertionError("different marker blocks")
    trace = check_trace(work / "observed", image, fields, blocks[0])
    ram = work / "ram"
    shutil.copytree(work / "stock/disks", ram / "disks")
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", ram / "disks/drivea.dsk")
    if sha(ram / "disks/drivea.dsk") != xip["stat_maps"]["ram"]["disk_sha256"]:
        raise ValueError("RAM boot disk differs from XIP receipt")
    comparison = lookup.run_ram(simulator, ram, script(LINES), check_terminal)
    return dict(stock, trace_sha256=trace, ram=comparison, xip_sha256=sha(receipt),
                observed_transcript_sha256=watched["transcript_sha256"],
                block_sha256=tables.digest(blocks[0]), source_disks=base["source_disks"],
                image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])


def ledger(catalog, history, prior, output, *, default, update):
    owners = {**ccp.CARDS, **ccp.COMMAND_CARDS, **lookup.CARDS, **search.CARDS}
    cards = {**json.loads(ccp.RECORD.read_text())["controlled_phases"], **owners}
    if cards != prior["controlled_phases"]:
        raise ValueError("PATH campaign phases changed")
    if default:
        for key in ("0493", "0494"):
            del owners[key], cards[key]
    if update:
        owners.update(CCP_CARDS)
        cards.update({**CCP_CARDS, **ENTRY_CARDS})
    output.mkdir(parents=True, exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=owners,
                               entry_cards=ENTRY_CARDS if update else ())
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    ledger_hash = returning.pinned(suite, LEDGER)
    programs = {name: returning.pinned(suite, name) for name in (lookup.TEST, ENTRY)}
    if (prior["baseline_sha256"] != sha(search.RECORD) or set(images) != set(prior["runs"])
            or sha(simulator) != prior["simulator_sha256"] or prior["suite_revision"] != returning.SUITE
            or sha(ccp.MARKER) != prior["marker_sha256"]):
        raise ValueError("unexpected PATH campaign inputs")
    output.mkdir(parents=True, exist_ok=False)
    for default, name in ((True, "default"), (False, "combined")):
        record = prior["default"] if default else prior
        old = ledger(catalog, history, prior, output / "previous" / name, default=default, update=False)
        if any(old[k] != record[k] for k in ("required", "cards_sha256")):
            raise ValueError(f"incorrect {name} baseline")
    fields = None
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        fmt = json.loads((image / "boot-format.json").read_text())
        g = tables.select_fdf(Path(fmt["fdf"]), fmt["format"])
        links = json.loads((image / "rom/rom-ccp.json").read_text())["links"]
        layout = dict(lookup.layout(image, listing), LIVE_PATH=links["LY_LERR"] + 1)
        if (layout != prior["layout"] or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]
                or programs[lookup.TEST] != prior["runs"][label]["program_sha256"]):
            raise ValueError("unexpected layout, CCP or CCPTEST")
        current = {**layout, **ccp.boot.layout(image), "BLOCK_BYTES": g.block_bytes}
        if fields is not None and fields != current:
            raise ValueError("inconsistent observer layout or fixture block size")
        fields = current
    traced = lookup.observer(simulator, output, fields, source=HEADER, callback="observe_exit")
    runs = {}
    for label, image in images.items():
        result = run(image, simulator, traced, output / label, prior["runs"][label], fields,
                     (suite / lookup.TEST).read_bytes(), (suite / ENTRY).read_bytes())
        if result["program_sha256"] != programs[lookup.TEST] or sha(suite / ENTRY) != programs[ENTRY]:
            raise AssertionError("suite input changed")
        runs[label] = result
        print(label, "protected and RAM PASS", result["stack_free"])
    default = ledger(catalog, history, prior, output / "default", default=True, update=True)
    combined = ledger(catalog, history, prior, output, default=False, update=True)
    report = dict(scope="Both PATH settings. Combined ledger credits 0493 and 0494 only under PATH $$",
                  baseline_sha256=sha(RECORD), default=default, **combined,
                  probes=[cmd.decode() for cmd in PROBES],
                  controlled={**CCP_CARDS, **ENTRY_CARDS},
                  partial_read=dict(loaded=fields["BLOCK_BYTES"], result="FE", transient_entry=False,
                                    recovery="JP NZ,0000h, WBOOT, reloader, B0, CCPTEST /0002"),
                  exits=dict(caller="B0", warm_du="C7", prompt="B0", via_zero=["XJUMP"],
                             direct=["XZERO", "XRET"], dma_before="0200", dma_after="0080"),
                  withheld={card: "Entry RET bypasses 0000h but uses BIOS WBOOT" for card in WITHHELD},
                  suite_ledger_sha256=ledger_hash,
                  suite_revision=returning.SUITE, programs=programs, simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), observer_header_sha256=sha(HEADER),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  runner_sha256=sha(Path(__file__)), marker_sha256=sha(ccp.MARKER),
                  fixture_sha256=sha(FIXTURE), listing_sha256=sha(listing), layout=fields,
                  helpers={module.__name__: sha(Path(module.__file__))
                           for module in (ccp, lookup, search, tables)}, runs=runs)
    (output / "rom-ccp-exit.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", combined["required"], "default", default["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "ccp-listing", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.ccp_listing.resolve(),
            args.output.resolve())
