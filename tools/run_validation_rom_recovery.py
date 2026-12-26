#!/usr/bin/env python3
"""Check ERA decisions, TYPE bytes and recovery from resident errors on private media."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import NamedTuple

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_limits as limits
import run_validation_rom_lookup as lookup
import run_validation_rom_path as search
import run_validation_rom_resident as resident
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = resident.RECORD.with_name("rom-resident.json")
CARDS = {"0572": "erase", "0577": "type", "0579": "recovery"}
D_DISK = resident.D_DISK
FILES = ("EXACT.TXT", "PART1.TXT", "PART2.TXT", "KEEP.TXT", "LAST.BIN", "RO.TXT", "SYS.TXT")
# Each ordinary name exists in D0 and D7. T1 and T2 protect two extra D0 files.
ERASED = (0, 1, 2, 3, 4)
TEXT = b"FIRST\r\nLAST\r\n"
RAW = b"START$\x07A\x08B\r\n".ljust(127, b"x") + b"12" + b"y" * 124 + b"END"
LONG = b"1" * 127 + b"abcd" + b"2" * 125 + b"LAST$\r\n"
SOURCES = {"EMPTY.TXT": b"", "RAW.BIN": RAW, "LONG.TXT": (LONG + b"\x1aHIDDEN").ljust(384, b"!"),
           "STOP.TXT": b"\x1aNOT SHOWN".ljust(128, b"!")}
MISS = b"\r\nNO FILE\r\n\r"


def erase_image(g, erased=()):
    raw = bytearray(b"\xe5" * g.image_bytes)
    for slot, name in enumerate(FILES + FILES[:5]):
        user = 0 if slot < len(FILES) else 7
        block = g.directory_blocks + slot
        stem, ext = name.split(".")
        field = bytearray((stem.ljust(8) + ext).encode())
        if stem in ("RO", "SYS"):
            field[8 if stem == "RO" else 9] |= 128
        entry = tables.extent(g, bytes(field), [block], 1, 229 if slot in erased else user)
        pos = resident.offset(g, slot // 4) + slot % 4 * 32
        raw[pos:pos+32] = entry
        data = resident.offset(g, block * g.block_bytes // 128)
        raw[data:data+128] = f"D{user} {name}\r\n".encode().ljust(128, b"\x1a")
    return bytes(raw)


def prepare(g, disks):
    source = ccp.prepare_commands(g, disks)
    for name, data in SOURCES.items():
        disk = disks / "driveb.dsk"
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"incorrect TYPE input {name}")
    (disks / "drivec.dsk").write_bytes(limits.medium(g, directory_full=True)[0])
    (disks / D_DISK).write_bytes(erase_image(g))
    return source


class Case(NamedTuple):
    command: str
    output: bytes = b"\r"
    answer: str = ""
    snapshot: str = ""


def cases(current):
    yield Case("PATH $$" if current else "PATH", search.CURRENT if current else search.DEFAULT)
    yield Case("B:")
    good = Case("TYPE ONE.TXT", TEXT + b"\r")
    yield good
    yield Case("TYPE EMPTY.TXT")
    yield Case("TYPE RAW.BIN", RAW + b"\r")
    yield Case("TYPE LONG.TXT", LONG + b"\r")
    yield Case("TYPE STOP.TXT")
    for error in (
            Case("NOEXIST", search.MISS), Case("NAME.TXT", search.MISS),
            Case("TYPE ABSENT.TXT", MISS), Case("ERA MISSING.TXT", MISS),
            Case("REN ONE.TXT=RAW.BIN", b"\r\nFILE EXISTS\r\n\r"),
            Case("SAVE 256 BAD.DAT", b"\r\n? SAVE pages filename\r\n\r"),
            Case("SAVE 1 C:NEW.DAT", b"\r\nNO SPACE\r\n\r")):
        yield error
        yield good
    yield Case("ERA D:EXACT.TXT", snapshot="exact")
    yield Case("ERA D:PART*.TXT", snapshot="partial")
    for answer, token in (("N", "*.*"), ("YY", "????????.???"), ("Y", "????????.???" if current else "*.*")):
        reply = b"\r\nALL (Y/N)? " + answer.encode() + b"\r\r"
        yield Case("ERA D:" + token, reply, answer, answer)
    yield good
    yield Case("A:")
    yield Case("PATH", search.CURRENT if current else search.DEFAULT)
    yield Case("BYE /Y")


def lines(rows):
    return [("A" if i < 2 or i >= len(rows) - 2 else "B", c.command.encode())
            for i, c in enumerate(rows)]


def script(rows):
    parts = [ccp.START]
    for case, (drive, _) in zip(rows[:-1], lines(rows)[1:]):
        key = case.command.encode().hex()
        if case.answer:
            # The two-byte BDOS 10 buffer returns as soon as it fills.
            # An extra CR after YY would submit a blank command.
            reply = case.answer + ("\\r" if len(case.answer) == 1 else "")
            parts.append(f'''send -s -- "[binary format H* {key}]\\r"
expect -exact {{ALL (Y/N)? }}
file copy disks/drived.dsk before-{case.snapshot}.dsk
send -s -- "{reply}"
expect -exact [format {{B0>  %cB0> }} 13]
''')
        else:
            parts.append(f"line [binary format H* {key}] {drive}\n")
        if case.snapshot:
            parts.append(f"file copy disks/drived.dsk after-{case.snapshot}.dsk\n")
    return "".join(parts) + ccp.STOP.removeprefix("line A: A\n")


def check_terminal(data, rows):
    frames = list(ccp.terminal_frames(data, lines(rows)))
    if len(frames) != len(rows) - 1:
        raise AssertionError("incomplete command transcript")
    for case, (_, _, _, output) in zip(rows, frames):
        if output != case.output:
            raise AssertionError(f"{case.command} {case.answer}: unexpected output {output[:160]!r}")


def check_media(work, g):
    # Compare the entire medium, including data blocks under deleted entries.
    keep = tables.digest(erase_image(g, ERASED[:3]))
    expected = {"after-exact": tables.digest(erase_image(g, ERASED[:1])), "after-partial": keep,
                "before-N": keep, "after-N": keep, "before-YY": keep, "after-YY": keep,
                "before-Y": keep, "after-Y": tables.digest(erase_image(g, ERASED))}
    for label, digest in expected.items():
        if sha(work / (label + ".dsk")) != digest:
            raise AssertionError(f"wrong ERA state at {label}")
    if sha(work / "disks" / D_DISK) != expected["after-Y"]:
        raise AssertionError("unexpected final D image")
    return expected


def check_trace(work, rows):
    path = work / "lookup.trace"
    expected, policy = [], "00"
    reads = {"ONE.TXT": [0], "RAW.BIN": [0, 0, 1], "EMPTY.TXT": [1],
             "LONG.TXT": [0, 0, 0], "STOP.TXT": [0], "ABSENT.TXT": []}
    deletes = {"exact": FILES[:1], "partial": FILES[1:3], "Y": FILES[3:5]}

    def fcb(name):
        stem, ext = name.split(".")
        return lookup.fcb(0, stem.encode(), ext.encode())

    for case, (drive, keys) in zip(rows, lines(rows)):
        expected.extend(["path " + policy, f"read {drive} 0", "verb " + keys.hex().upper()])
        token, sep, arg = keys.partition(b" ")
        if token in (b"PATH", b"BYE"):
            # The only legitimate transient entries are the PATH controls and shutdown.
            binary = tables.readback(work / "disks/drivea.dsk", token.decode() + ".COM")
            counted = (bytes([len(sep + arg)]) + sep + arg + b"\0").hex().upper()
            expected.extend(["load", "context A 0", "open " + lookup.fcb(0, token, b"COM"),
                             "prepare", "result 00", "jump", "image " + binary[:16].hex().upper(),
                             f"entry A 0 0080 {lookup.fcb(0, arg)} {lookup.fcb()} {counted}"])
            if arg == b"$$":
                policy = "0100FF"
            continue
        if token in (b"NOEXIST", b"NAME.TXT"):
            expected.append("load")
            if token == b"NOEXIST":
                for number in ([0, 1] if policy == "00" else [0]):
                    expected.extend(["context B 0", "open " + lookup.fcb(number, token, b"COM")])
        elif token == b"SAVE":
            if arg == b"1 C:NEW.DAT":
                # Failed replacement lookup and Make on a directory with no free slots.
                expected.extend(f"bdos {op} C0 {fcb('NEW.DAT')} FF" for op in (19, 22))
        elif not token.endswith(b":"):
            if token == b"TYPE":
                name = arg.decode()
                expected.extend(f"bdos 20 B0 {fcb(name)} {status:02X}" for status in reads[name])
            if case.answer:
                expected.append("bdos 10 B0 answer 00")
            expected.extend(f"bdos 19 D0 {fcb(name)} 00" for name in deletes.get(case.snapshot, ()))
            expected.append("handled")
        expected.append("loop")
    actual = path.read_text().splitlines()
    if len(actual) != len(expected):
        raise AssertionError(f"expected {len(expected)} events, got {len(actual)}")
    for i, (got, want) in enumerate(zip(actual, expected)):
        if got != want:
            raise AssertionError(f"event {i}: expected {want}, got {got}")
    return dict(events=len(actual), trace_sha256=sha(path))


def run(image, simulator, traced, work, base, current):
    rows = list(cases(current))
    commands = script(rows)
    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "NAME", prepare, {D_DISK}, commands, install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes(), rows)
        report["snapshots"] = check_media(dest, g)
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256", "snapshots"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed", rows)
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", disks / "drivea.dsk")
    (disks / D_DISK).write_bytes(erase_image(g))
    initial = {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}
    if returning.disks_at(disks) != initial:
        raise ValueError("RAM control requires matching A and identical B, C and D")
    comparison = lookup.run_ram(simulator, ram, commands, lambda data: check_terminal(data, rows),
                                expected_writes={D_DISK: stock["final"][D_DISK]})
    if check_media(ram, g) != stock["snapshots"]:
        raise AssertionError("different ERA results on RAM")
    comparison.update(final=returning.disks_at(disks))
    return dict(stock, **trace, ram=comparison, observed_transcript_sha256=watched["transcript_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    owners.update(dict.fromkeys(("0577", "0579"), "ECOTEST.COM"))
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=("0572",), extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(resident.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(resident.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected resident campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = resident.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    layout = json.loads(resident.RECORD.read_text())["layout"]
    bases = {}
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        links = json.loads((image / "rom/rom-ccp.json").read_text())["links"]
        fields = dict(lookup.layout(image, listing), LIVE_PATH=links["LY_LERR"] + 1)
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"]["drivea.dsk"] != ref["ram"]["disks"]["drivea.dsk"]
                or any(layout[k] != fields[k] for k in fields)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or observer layout")
        bases[label] = base
    fields["RECOVERY_CALLS"] = 1
    traced = lookup.observer(simulator, output, fields)
    runs = {}
    for label, image in images.items():
        group = dict(bases[label])
        for key in ("default", "current"):
            report = run(image, simulator, traced, output / label / key, bases[label], key == "current")
            group[key] = report
            print(label, key, "protected, observed and RAM PASS", report["events"], "events")
        for field in ("initial", "final", "program_sha256"):
            if group["default"][field] != group["current"][field]:
                raise AssertionError(f"PATH changed {field}")
        runs[label] = group
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    rows = list(cases(False))
    result = dict(scope="Cumulative ledger. Both PATH settings tested. Only the combined ledger "
                        "credits 0493 and 0494 under PATH $$.", default=default, **combined,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS, withheld=prior["withheld"],
                  commands_per_session=len(rows), commands=[c.command for c in rows],
                  answers=[c.answer for c in rows if c.answer], current_erase="ERA D:????????.???",
                  type_sources={name: tables.digest(data) for name, data in SOURCES.items()},
                  preserved=["D0:RO.TXT", "D0:SYS.TXT", "D7"], full_directory="C0",
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), marker_sha256=sha(ccp.MARKER),
                  observer_header_sha256=sha(lookup.HEADER), listing_sha256=sha(listing), layout=fields,
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, lookup, search, exits, resident, limits, retry, tables, returning, ccp.transfers)}, runs=runs)
    (output / "rom-recovery.json").write_text(json.dumps(result, indent=2) + "\n")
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
