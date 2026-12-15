#!/usr/bin/env python3
"""Check resident precedence, directory selection and file effects on paired cpmsim."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_path as search
import run_validation_rom_reject as reject
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = reject.RECORD.with_name("rom-reject.json")
CCP = {"0570": "directory", "0574": "rename", "0578": "users"}
ECO = {"0569": "precedence", "0575": "save"}
NEW = {**CCP, **ECO}
D_DISK = "drived.dsk"
BEFORE = b"ORIGINAL".ljust(128, b".")
ALL = "???????????"
TXT = "????????TXT"
B0 = "DIR.COM ERA.COM REN.COM TYPE.COM SAVE.COM USER.COM DI.COM DIRX.COM ONE.TXT TWO.TXT TWO.DAT NAME.COM"


class Case(NamedTuple):
    du: str
    cmd: str
    output: bytes = b"\r"
    route: str = "handled"
    searches: tuple[str, ...] = ()


def first(target, pattern):
    if len(pattern) != 11:
        raise ValueError("expected an 8.3 search field")
    return f"bdos 17 {target} 00" + "".join(f" {ord(c):02X}" for c in pattern)


def directory(du, cmd, target, pattern, visible, hidden=0):
    # The search sees SYS entries too. Count Search Next calls separately
    # from the exact display check for this build.
    names = visible.split()
    cells = []
    for name in names:
        stem, ext = name.split(".")
        cells.append(f"{stem:8} {ext:3}")
    rows = [target + ": " + " : ".join(cells[i:i+4]) for i in range(0, len(cells), 4)]
    if not names and not hidden:
        rows = ["NO FILE"]
    result = ("\r\n" + "".join(line + "\r\n" for line in rows) + "\r").encode()
    calls = (first(target, pattern),) + (f"bdos 18 {target}",) * (len(names) + hidden)
    return Case(du, cmd, result, "handled", calls)


def cases(current):
    yield Case("A0", "PATH $$" if current else "PATH", search.CURRENT if current else search.DEFAULT, "load")
    yield Case("A0", "B:", route="navigate")
    for cmd in ("DIR", "DIR *.*"):
        yield directory("B0", cmd, "B0", ALL, B0, 1)
    yield directory("B0", "DIR *.TXT", "B0", TXT, "ONE.TXT TWO.TXT", 1)
    yield directory("B0", "DIR T?O.*", "B0", "T?O     ???", "TWO.TXT TWO.DAT")
    yield directory("B0", "DIR ONE.TXT", "B0", "ONE     TXT", "ONE.TXT")
    yield directory("B0", "DIR HIDDEN.TXT", "B0", "HIDDEN  TXT", "", 1)
    yield directory("B0", "DIR NONAME.TXT", "B0", "NONAME  TXT", "")
    for cmd in ("DIR C:", "DIR C:*.*"):
        yield directory("B0", cmd, "C0", ALL, "OTHER.TXT", 1)
    yield directory("B0", "DIR C:*.TXT", "C0", TXT, "OTHER.TXT", 1)
    yield directory("B0", "DIR C:HIDDEN.TXT", "C0", "HIDDEN  TXT", "", 1)
    yield Case("B0", "TYPE ONE.TXT", b"FIRST\r\nLAST\r\n\r")
    for user in range(16):
        yield Case("B0", f"USER {user}")
        du = f"B{user}"
        if user == 7:
            for cmd in ("DIR", "DIR *.*"):
                yield directory(du, cmd, du, ALL, "NAME.COM SEVEN.TXT")
            yield directory(du, "DIR C:", "C7", ALL, "OTHER7.TXT")
            yield directory(du, "DIR C:*.TXT", "C7", TXT, "OTHER7.TXT")
        yield Case(du, "NAME", f"MARK NAME DU B/{user:02X} TAIL[]\r\n\r".encode(), "load")
        yield Case(du, "USER 0")
    yield Case("B0", "REN DROP.TXT=D:BEFORE.TXT", b"\r\nFILE EXISTS\r\n\r")
    yield Case("B0", "REN AFTER.TXT=D:MISSING.TXT", b"\r\nNO FILE\r\n\r")
    yield Case("B0", "REN C:AFTER.TXT=D:BEFORE.TXT",
               b"\r\nInvalid filespec.\r\nREN newname=filespec\r\nUse REN /HELP for help.\r\n\r")
    yield directory("B0", "DIR D:", "D0", ALL, "BEFORE.TXT DROP.TXT")
    yield Case("B0", "REN AFTER.TXT=D:BEFORE.TXT")
    yield directory("B0", "DIR D:", "D0", ALL, "AFTER.TXT DROP.TXT")
    yield Case("B0", "ERA D:DROP.TXT")
    yield directory("B0", "DIR D:", "D0", ALL, "AFTER.TXT")
    yield Case("B0", "SAVE 2 D:SAVED.DAT", route="save")
    yield directory("B0", "DIR D:", "D0", ALL, "AFTER.TXT SAVED.DAT")
    yield directory("B0", "DIR *.TXT", "B0", TXT, "ONE.TXT TWO.TXT", 1)
    for name in ccp.BUILTINS:
        yield Case("B0", "B:" + name, ccp.marker(name), "load")
    yield Case("B0", "A:", route="navigate")
    yield Case("A0", "PATH", search.CURRENT if current else search.DEFAULT, "load")
    yield Case("A0", "BYE /Y", route="load")


def script(rows):
    # Keep the editor and USER prompt synchronized through every transition.
    return ccp.START + "".join(
        f"line [binary format H* {case.cmd.encode().hex()}] {nxt.du[0]} {nxt.du[1:]}\n"
        for case, nxt in zip(rows[:-1], rows[1:])) + ccp.STOP.removeprefix("line A: A\n")


def offset(g, record):
    track, slot = divmod(g.reserved_records + record, g.spt)
    return track * g.raw_track_bytes + g.raw_record_map()[slot] * 128


def scratch(g, pages=None):
    # Independent complete D image. SAVE reuses the slot and block freed
    # by ERA. Both same-named files in D7 must survive unchanged.
    files = [(0, b"AFTER   TXT" if pages else b"BEFORE  TXT", BEFORE),
             (0, b"SAVED   DAT" if pages else b"DROP    TXT", pages or b"X" * 128),
             (7, b"BEFORE  TXT", b"B" * 128), (7, b"AFTER   TXT", b"A" * 128)]
    raw = bytearray(b"\xe5" * g.image_bytes)
    for i, (user, name, payload) in enumerate(files):
        block = g.directory_blocks + i
        pos = offset(g, i // 4) + i % 4 * 32
        raw[pos:pos+32] = tables.extent(g, name, [block], len(payload) // 128, user)
        for start in range(0, len(payload), 128):
            pos = offset(g, (block * g.block_bytes + start) // 128)
            raw[pos:pos+128] = payload[start:start+128]
    return bytes(raw)


def put(disks, drive, user, name, data, flags=""):
    work = disks.parent
    disk = disks / f"drive{drive.lower()}.dsk"
    path = work / f"{drive}{user}-{name}"
    path.write_bytes(data)
    args = ["-T", "raw", "-f", "bettercpm-default", str(disk)]
    key = f"{user}:{name}"
    subprocess.run(["cpmcp", *args, str(path), key], cwd=work, check=True)
    if flags:
        subprocess.run(["cpmchattr", *args, flags, key], cwd=work, check=True)


def prepare(g, disks):
    source = ccp.prepare_commands(g, disks)
    work = disks.parent
    binary = tables.assemble(Path.home() / "bin/z80asm", source, work / "NAME.COM", work / "name.lst", 0x100)
    for user in range(1, 16):
        put(disks, "B", user, "NAME.COM", binary)
    for drive, user, name, flags in (
            ("B", 0, "TWO.TXT", "r"), ("B", 0, "HIDDEN.TXT", "s"), ("B", 0, "TWO.DAT", "a"),
            ("B", 7, "SEVEN.TXT", ""), ("C", 0, "OTHER.TXT", ""),
            ("C", 0, "HIDDEN.TXT", "s"), ("C", 7, "OTHER7.TXT", "")):
        put(disks, drive, user, name, flags.encode().ljust(128, b"!"), flags)
    # Check T1/T2/T3 independently of the tool that set the flags.
    for drive, expected in (("b", {b"TWO     TXT": 1, b"HIDDEN  TXT": 2, b"TWO     DAT": 4}),
                            ("c", {b"HIDDEN  TXT": 2})):
        raw = (disks / f"drive{drive}.dsk").read_bytes()
        found = {}
        for slot in range(g.drm + 1):
            pos = offset(g, slot // 4) + slot % 4 * 32
            entry = raw[pos:pos+32]
            if entry[0] == 0 and any(b & 128 for b in entry[9:12]):
                name = bytes(b & 127 for b in entry[1:12])
                found[name] = sum((b >> 7) << i for i, b in enumerate(entry[9:12]))
        if found != expected:
            raise AssertionError(f"incorrect {drive} attributes {found}")
    (disks / D_DISK).write_bytes(scratch(g))
    return binary


def check_terminal(data, rows):
    frames = list(ccp.terminal_frames(data, [(case.du, case.cmd.encode()) for case in rows]))
    if len(frames) != len(rows) - 1:
        raise AssertionError("incomplete resident command transcript")
    for case, (_, _, _, output) in zip(rows, frames):
        if output != case.output:
            raise AssertionError(f"{case.du} {case.cmd}: unexpected response {output[:160]!r}")


def check_trace(path, rows, pages):
    one = [first("B0", "ONE     TXT"), "bdos 18 B0"]
    before = [first("D0", "BEFORE  TXT"), "bdos 18 D0"]
    drop = [first("D0", "DROP    TXT"), "bdos 18 D0"]
    calls = {
        "TYPE ONE.TXT": one + ["bdos 15 B0", "bdos 20 B0", "bdos 16 B0", "closed 00"] + one,
        "REN DROP.TXT=D:BEFORE.TXT": before * 2 + drop[:1],
        "REN AFTER.TXT=D:MISSING.TXT": [first("D0", "MISSING TXT")],
        "REN AFTER.TXT=D:BEFORE.TXT": before * 2 + [first("D0", "AFTER   TXT"), "bdos 23 D0", before[0]],
        "ERA D:DROP.TXT": drop * 2 + ["bdos 19 D0", drop[0]],
    }
    expected = []
    for case in rows:
        keys = case.cmd.encode()
        expected.append(f"read {case.du[0]} {case.du[1:]}")
        expected.extend(f"key {key:02X}" for key in keys + b"\r")
        expected.extend(stage + " " + ccp.counted(keys) for stage in ("finish", "dispatch", "verb"))
        expected.append("navigate")
        if case.route != "navigate":
            expected.append("core")
            if case.route == "save":
                # SAVED.DAT occupies directory slot 1 in the first record.
                expected.extend(["save", "pages " + pages.hex().upper(), "bdos 19 D0", "bdos 22 D0",
                                 *(["bdos 21 D0"] * 4), "bdos 16 D0", "closed 01"])
            else:
                expected.append("cpx")
                expected.extend(calls.get(case.cmd, case.searches))
                expected.append(case.route)
        if case.route != "load":
            expected.append("loop")
    actual = path.read_text().splitlines()
    if len(actual) != len(expected):
        raise AssertionError(f"expected {len(expected)} events, saw {len(actual)}")
    for i, (got, want) in enumerate(zip(actual, expected)):
        if got != want:
            raise AssertionError(f"event {i}: expected {want[:100]}, saw {got[:100]}")
    return dict(events=len(actual), trace_sha256=sha(path))


def verify_disk(g, work, pages):
    disk = work / "disks" / D_DISK
    if len(pages) != 512 or disk.read_bytes() != scratch(g, pages):
        raise AssertionError(f"unexpected directory, payload or surrounding bytes in {disk}")
    if tables.readback(disk, "SAVED.DAT") != pages or tables.readback(disk, "AFTER.TXT") != BEFORE:
        raise AssertionError("SAVE or REN independent readback failed")
    return tables.digest(pages)


def run(image, simulator, traced, work, base, current):
    rows = list(cases(current))
    commands = script(rows)
    reports = []
    pages = (image / "rom/rom-reloader.bin").read_bytes()[:512]
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "NAME", prepare, {D_DISK}, commands, install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes(), rows)
        report["saved_sha256"] = verify_disk(g, dest, pages)
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256", "saved_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed/ccp.trace", rows, pages)
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", disks / "drivea.dsk")
    (disks / D_DISK).write_bytes(scratch(g))
    initial = {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}
    if returning.disks_at(disks) != initial:
        raise ValueError("RAM control requires matching A and identical B, C and D")
    ram_pages = (image / "reloader.bin").read_bytes()[:512]
    expected = {D_DISK: tables.digest(scratch(g, ram_pages))}
    comparison = lookup.run_ram(simulator, ram, commands, lambda data: check_terminal(data, rows),
                                expected_writes=expected)
    comparison.update(final=returning.disks_at(disks), saved_sha256=verify_disk(g, ram, ram_pages))
    return dict(stock, **trace, ram=comparison, observed_transcript_sha256=watched["transcript_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if NEW.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **NEW}
    owners = {key: catalog[key]["executable"] for key in inherited}
    owners.update(dict.fromkeys(ECO, "ECOTEST.COM"))
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=CCP, extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(reject.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(reject.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected rejection campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = reject.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    bases = {}
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        fields = ccp.offsets(image, listing)
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"]["drivea.dsk"] != ref["ram"]["disks"]["drivea.dsk"]
                or any(prior["layout"][k] != fields[k] for k in fields)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or observer layout")
        bases[label] = base
    fields["RESIDENT_BDOS"] = 1
    traced = lookup.observer(simulator, output, fields, source=ccp.HEADER, callback="observe_ccp")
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
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=NEW, withheld=prior["withheld"],
                  commands_per_session=len(rows), markers=ccp.BUILTINS, users=list(range(16)),
                  directory=[dict(du=c.du, command=c.cmd, matches=len(c.searches)-1,
                                  output=c.output.decode()) for c in rows if c.searches],
                  save=dict(start="0100", records=4, close_slot=1),
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), marker_sha256=sha(ccp.MARKER),
                  observer_header_sha256=sha(ccp.HEADER), listing_sha256=sha(listing), layout=fields,
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, lookup, search, exits, reject, retry, tables, returning, ccp.transfers)}, runs=runs)
    (output / "rom-resident.json").write_text(json.dumps(result, indent=2) + "\n")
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
