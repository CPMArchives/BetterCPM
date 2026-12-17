#!/usr/bin/env python3
"""Check programmed WBOOT after CCP overlay and cold BOOT from damaged public state."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import NamedTuple

from system_layout import LAYOUT

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_recovery as recovery
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = recovery.RECORD.with_name("rom-recovery.json")
HEADER = Path(__file__).with_name("cpmsim_restart_trace.h")
PROBE = HEADER.parents[1] / "tests/fixtures/conformance/rom-restart.mac"
CARDS = {"0590": "overlay", "0593": "cold"}
PATTERNS = {"Z": bytes(8), "F": b"\xff" * 8, "M": bytes.fromhex("00aa556971003412")}
LINES = [("A", b"B:"), ("B", b"RSTART W"), ("B", b"DIR RSTART.COM"), ("B", b"RSTART V")]
for mode in PATTERNS:
    # The probe exists only on B. Check implicit A and explicit B before changing drive.
    LINES.extend([("B", b"RSTART " + mode.encode()), ("A", b"DIR RSTART.COM"),
                  ("A", b"DIR B:RSTART.COM"), ("A", b"B:"), ("B", b"RSTART V")])
LINES.extend([("B", b"A:"), ("A", b"BYE /Y")])
SCRIPT = exits.script(LINES)


def check_terminal(data):
    for drive, _, command, output in ccp.terminal_frames(data, LINES):
        if command.startswith(b"RSTART "):
            expected = b"VERIFIED\r\n\r" if command == b"RSTART V" else b"READY\r\n\r"
        elif command.startswith(b"DIR "):
            absent = drive == "A" and command == b"DIR RSTART.COM"
            expected = b"\r\nNO FILE\r\n\r" if absent else b"\r\nB0: RSTART   COM\r\n\r"
        else:
            expected = b"\r"
        if output != expected:
            raise AssertionError(f"{drive}0 {command!r}: unexpected output {output!r}")


class Event(NamedTuple):
    phase: str
    pc: int
    sp: int
    c: int
    drive: int
    user: int
    dma: int
    base: int
    top: int
    opcode: int
    target: int
    mode: int
    page: bytes
    prefix: bytes


def check_trace(path, fields, prefix):
    rows = []
    for line in path.read_text().splitlines():
        phase, *values, page, code = line.split()
        rows.append(Event(phase, *(int(x, 16) for x in values), bytes.fromhex(page), bytes.fromhex(code)))
    bios = fields["BIOS_ENTRY"]
    inverted = bytes(x ^ 255 for x in prefix)
    pos = 0

    def take(phase, **expected):
        nonlocal pos
        if pos >= len(rows) or rows[pos].phase != phase:
            raise AssertionError(f"missing {phase} at event {pos}")
        row = rows[pos]
        if pos:  # Initial power-on page zero and RAM are unspecified.
            expected.update(top=LAYOUT["TPA"], opcode=0xC3, target=fields["BDOS"], user=0)
            drive = expected["drive"]
            public = (b"\xc3" + (bios + 3).to_bytes(2, "little") + bytes([0x95, drive, 0xc3])
                      + LAYOUT["TPA"].to_bytes(2, "little"))
            expected.setdefault("page", public)
            expected.setdefault("dma", 0x80)
        if any(getattr(row, key) != value for key, value in expected.items()):
            raise AssertionError(f"event {pos}: expected {expected}, got {row}")
        pos += 1
        return row

    def handoff(drive):
        row = take("ccp", drive=drive, c=drive)
        if row.pc != row.base or not 0x100 < row.pc < row.top:
            raise AssertionError(f"wrong packed CCP entry {row}")

    take("cold", pc=bios)
    handoff(0)
    live = None
    for name, command in LINES:
        drive = ord(name) - ord("A")
        prompt = take("prompt", drive=drive, prefix=prefix)
        if live is None:
            live = prompt.base
        if prompt.base != live or prompt.pc != live + fields["CCP_READLN"]:
            raise AssertionError(f"wrong inner CCP location {prompt}")
        if not command.startswith(b"RSTART "):
            continue
        mode = chr(command[-1])
        take("probe", pc=0x100, drive=1, base=live, prefix=prefix, mode=ord(mode))
        state = dict(sp=0x3800, drive=1, base=live, mode=ord(mode), dma=0x80 if mode == "V" else 0x200)
        if mode in PATTERNS:
            take("cold", pc=bios, c=15, page=PATTERNS[mode], prefix=prefix, **state)
            handoff(0)
        else:
            state["prefix"] = inverted if mode == "W" else prefix
            take("zero", pc=0, **state)
            take("warm", pc=bios + 3, **state)
            handoff(1)
    if pos != len(rows):
        raise AssertionError("unexpected events after final command")
    return dict(events=pos, trace_sha256=sha(path), live_ccp=f"{live:04X}", overlay=inverted.hex())


def run(image, simulator, traced, work, base, fields, prefix):
    source = PROBE.read_text().replace("@PREFIX@", ",".join(map(str, prefix)))
    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        _, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "RSTART", lambda g, disks: source, set(), SCRIPT, install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes())
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed/restart.trace", fields, prefix)
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", disks / "drivea.dsk")
    initial = {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}
    if returning.disks_at(disks) != initial:
        raise ValueError("RAM control requires matching A and identical B, C and D")
    comparison = lookup.run_ram(simulator, ram, SCRIPT, check_terminal)
    return dict(stock, **trace, ram=comparison, observed_transcript_sha256=watched["transcript_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, entry_cards=CARDS, extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(recovery.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(recovery.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected recovery campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = recovery.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    layout = json.loads(RECORD.with_name("rom-ccp-exit.json").read_text())["layout"]
    if sha(listing) != prior["listing_sha256"]:
        raise ValueError("CCP listing changed")
    prefix = listing.with_suffix(".bin").read_bytes()[:24]
    if len(prefix) != 24:
        raise ValueError("short inner CCP")
    bases = {}
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        fields = {**ccp.offsets(image, listing), **ccp.boot.layout(image)}
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"]["drivea.dsk"] != ref["ram"]["disks"]["drivea.dsk"]
                or any(layout[k] != fields[k] for k in fields)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or observer layout")
        bases[label] = base
    traced = lookup.observer(simulator, output, fields, source=HEADER, callback="observe_restart")
    runs = {}
    for label, image in images.items():
        base = bases[label]
        report = run(image, simulator, traced, output / label, base, fields, prefix)
        runs[label] = dict(base, **report)
        print(label, "protected, observed and RAM PASS", report["events"], "events")
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Cumulative ledger. Restart tests use default PATH. Combined alone includes "
                        "earlier PATH $$ results for 0493 and 0494.", default=default, **combined,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS, withheld=prior["withheld"],
                  commands=[cmd.decode() for _, cmd in LINES], inner_prefix=prefix.hex(),
                  cold_patterns={k: v.hex() for k, v in PATTERNS.items()}, probe_sha256=sha(PROBE),
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_header_sha256=sha(HEADER), listing_sha256=sha(listing), layout=fields,
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, ccp.boot, lookup, exits, recovery, retry, tables, returning, ccp.transfers)}, runs=runs)
    (output / "rom-restart.json").write_text(json.dumps(result, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "ccp-listing", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.ccp_listing.resolve(), args.output.resolve())
