#!/usr/bin/env python3
"""Distinguish CCP lookup misses from rejected COM images and verify the next entry."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_path as search
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = retry.RECORD.with_name("rom-retry.json")
PROBE = tables.FIXTURES / "rom-reject.mac"
CARDS = {"0540": "missing,partial,oversized", "0013": "drive_prefix", "0014": "wildcards",
         "0015": "case_padding", "0020": "uppercase_tail"}
LIMIT = 54272  # Default HISTORY 192 on both members of the development pair.
FIT = b"C:FIT"
ABSENT = b"FIT"
EXPLICIT = b"D:FIT"
SHORT = b"D:SHORT old.bin"
OVER = b"C:OVER old.bin"
ERRORS = {ABSENT: search.MISS, EXPLICIT: search.MISS, SHORT: b"\r\nREAD ERROR\r\n\r",
          OVER: b"\r\nFILE WILL NOT FIT\r\n\r"}
# Explicit expected drive bytes and space-padded fields, independent of the parser.
EMPTY = b"\0           "
FIELDS = {
    FIT: (EMPTY, EMPTY),
    b"SHOW c:MiX.t d:q": (b"\x03MIX     T  ", b"\x04Q          "),
    b"SHOW a:ab*.c*": (b"\x01AB??????C??", EMPTY),
    b"SHOW x?z.?m b:?.d?t": (b"\0X?Z     ?M ", b"\x02?       D?T"),
    b"SHOW MiXeD.TxT": (b"\0MIXED   TXT", EMPTY),
}
ROUND = (("A", b"B:"), *(("B", cmd) for cmd in (
    FIT, ABSENT, b"SHOW c:MiX.t d:q", EXPLICIT, b"SHOW a:ab*.c*",
    SHORT, b"SHOW x?z.?m b:?.d?t", OVER, b"SHOW MiXeD.TxT")), ("B", b"A:"))
LINES = (("A", b"PATH"), *ROUND, ("A", b"PATH $$"), *ROUND,
         ("A", b"PATH /DEFAULT"), ("A", b"BYE /Y"))
SCRIPT = exits.script(LINES)


def prepare(g, disks):
    work = disks.parent
    show = tables.assemble(Path.home() / "bin/z80asm", PROBE.read_text(), work / "SHOW.COM",
                           work / "show.lst", 0x100)
    if not 0 < len(show) <= 128 or g.block_bytes != 2048:
        raise ValueError("unexpected probe or allocation size")
    fit = show + bytes((i ^ (i >> 8)) & 255 for i in range(len(show), LIMIT))
    c = disks / "drivec.dsk"
    for name, data in (("FIT.COM", fit), ("OVER.COM", fit + b"\xa5" * 128)):
        tables.put(c, name, data)
        if tables.readback(c, name) != data:
            raise AssertionError(f"incorrect {name}")
    # The seventeenth record is claimed but lacks an allocation pointer.
    blocks = [g.directory_blocks]
    entry = tables.extent(g, b"SHORT   COM", blocks, g.block_bytes // 128 + 1)
    (disks / "drived.dsk").write_bytes(tables.fixture(g, entry, blocks, fit[:g.block_bytes]))
    return show


def check_terminal(data):
    responses = {**ERRORS, b"PATH": search.DEFAULT, b"PATH $$": search.CURRENT,
                 b"PATH /DEFAULT": search.DEFAULT, b"B:": b"\r", b"A:": b"\r"}
    for cmd, fields in FIELDS.items():
        printed = [str(f[0]).encode() + f[1:] for f in fields]
        tail = cmd[len(cmd.split()[0]):].upper()
        responses[cmd] = b"ENTER|" + b"|".join([*printed, tail]) + b"|\r\n\r"
    for drive, _, cmd, output in ccp.terminal_frames(data, LINES):
        if output != responses[cmd]:
            raise AssertionError(f"{drive} {cmd!r}: unexpected output {output[:140]!r}")


def check_trace(work, image, block_bytes):
    """Compare every event, including the first 0100h fetch after each failure."""
    path = work / "lookup.trace"
    reloader = (image / "rom/rom-reloader.bin").read_bytes()
    fit = (work / "FIT.COM").read_bytes()
    images = {b"FIT": fit, b"SHOW": (work / "SHOW.COM").read_bytes()}
    for name in (b"PATH", b"BYE"):
        images[name] = tables.readback(work / "disks/drivea.dsk", name.decode() + ".COM")

    def hexbytes(data):
        return data.hex().upper()

    expected, policy = [], "00"
    for drive, keys in LINES:
        cmd = keys.upper()
        expected.extend(["path " + policy, f"read {drive} 0", "verb " + hexbytes(cmd)])
        if keys.endswith(b":"):
            expected.append("loop")
            continue
        token, space, args = cmd.partition(b" ")
        prefix, colon, name = token.rpartition(b":")
        number = prefix[0] - 64 if colon else 0
        expected.append("load")
        targets = [number]
        if keys == ABSENT and policy == "00":
            targets.append(1)
        for target in targets:
            expected.extend([f"context {drive} 0", "open " + lookup.fcb(target, name, b"COM")])
        if keys in (ABSENT, EXPLICIT):
            expected.append("loop")
            continue
        expected.append("prepare")
        if keys in (SHORT, OVER):
            status, length = ("FE", block_bytes) if keys == SHORT else ("FF", LIMIT)
            expected.extend(["result " + status, "partial " + hexbytes(fit[:length]),
                             "abort", "wboot", "image " + hexbytes(reloader[:16]), "recovery"])
            continue
        expected.extend(["result 00", "jump", "image " + hexbytes(images[name][:16])])
        entry = prefix.decode() if colon else drive
        if keys in FIELDS:
            first, second = map(hexbytes, FIELDS[keys])
        else:
            first, second = lookup.fcb(0, args), lookup.fcb()
        tail = space + args
        counted = hexbytes(bytes([len(tail)]) + tail + b"\0")
        expected.append(f"entry {entry} 0 0080 {first} {second} {counted}")
        if cmd == b"PATH $$":
            policy = "0100FF"
        elif cmd == b"PATH /DEFAULT":
            policy = "00"
    actual = path.read_text().splitlines()
    if len(actual) != len(expected):
        raise AssertionError(f"expected {len(expected)} events, observed {len(actual)}")
    for i, (got, want) in enumerate(zip(actual, expected)):
        if got != want:
            raise AssertionError(f"event {i}: expected {want[:100]}, got {got[:100]}")
    return dict(trace_sha256=sha(path), events=len(actual), fit_sha256=tables.digest(fit),
                short_prefix_sha256=tables.digest(fit[:block_bytes]), over_sha256=sha(work / "OVER.COM"))


def run(image, simulator, traced, work, base):
    receipt = image / "rom/rom-xip-qualification.json"
    capacity = json.loads(receipt.read_text())["guest_capacity"]["cases"]["default-bare"]
    if (capacity["accepted"], capacity["rejected"]) != (LIMIT, LIMIT + 128):
        raise ValueError("unexpected default COM boundary")
    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        directory = work / variant
        baseline = dict(base, simulator_sha256=sha(binary))
        g, _, report = tables.session(image, binary, directory, baseline, "SHOW", prepare,
                                      set(), SCRIPT, install_drive="b")
        check_terminal((directory / "transcript.bin").read_bytes())
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed", image, g.block_bytes)
    ram = work / "ram"
    shutil.copytree(work / "stock/disks", ram / "disks")
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", ram / "disks/drivea.dsk")
    initial = {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}
    if returning.disks_at(ram / "disks") != initial:
        raise ValueError("RAM boot requires matching A and identical B, C and D")
    comparison = lookup.run_ram(simulator, ram, SCRIPT, check_terminal)
    return dict(stock, **trace, ram=comparison, xip_sha256=sha(receipt),
                observed_transcript_sha256=watched["transcript_sha256"],
                source_disks=base["source_disks"], image_sha256=base["image_sha256"],
                hex_sha256=base["hex_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=("0013", "0540"),
                               entry_cards=("0014", "0015", "0020"), extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(retry.RECORD.read_text())
    layout = json.loads(RECORD.with_name("rom-ccp-exit.json").read_text())["layout"]
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(retry.RECORD) or prior["suite_revision"] != returning.SUITE
            or set(images) != set(prior["runs"]) or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected retry campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = retry.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        links = json.loads((image / "rom/rom-ccp.json").read_text())["links"]
        fields = dict(lookup.layout(image, listing), LIVE_PATH=links["LY_LERR"] + 1)
        if (any(prior["runs"][label][k] != base[k] for k in base)
                or any(layout[k] != fields[k] for k in fields)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or observer layout")
    fields.update(BLOCK_BYTES=layout["BLOCK_BYTES"], REJECTION_LIMIT=LIMIT)
    traced = lookup.observer(simulator, output, fields)
    runs = {}
    for label, image in images.items():
        runs[label] = run(image, simulator, traced, output / label, prior["runs"][label])
        print(label, "protected, observed and RAM PASS", runs[label]["events"], "events")
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Cumulative ledger. Both PATH settings tested. Only the combined ledger "
                        "credits 0493 and 0494 under PATH $$.", default=default, **combined,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS, withheld=prior["withheld"],
                  commands=[keys.decode() for _, keys in LINES],
                  loads=dict(fit=LIMIT, oversized=LIMIT + 128, partial=fields["BLOCK_BYTES"],
                             missing="CCP loop", failed="FE, WBOOT", too_large="FF, WBOOT"),
                  entries={keys.decode(): dict(fcb1=a.hex(), fcb2=b.hex(), tail=keys[4:].upper().decode())
                           for keys, (a, b) in FIELDS.items() if keys.startswith(b"SHOW")},
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), probe_sha256=sha(PROBE),
                  observer_header_sha256=sha(lookup.HEADER), listing_sha256=sha(listing), layout=fields,
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, lookup, search, exits, retry, tables, returning, ccp.transfers)}, runs=runs)
    (output / "rom-reject.json").write_text(json.dumps(result, indent=2) + "\n")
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
