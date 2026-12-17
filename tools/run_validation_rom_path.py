#!/usr/bin/env python3
"""Compare current-only and default PATH lookup on paired Standard cpmsim disks."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_lookup as lookup
import run_validation_rom_tables as tables
from run_validation_returning import sha
from system_layout import CURRENT_ONLY

RECORD = lookup.RECORD.with_name("rom-ccp-lookup.json")
CARDS = {"0493": "current_drive", "0494": "current_user", "0495": "explicit_drive"}
FALLBACK = b"PATH: $$: | A0:\r\n\r"
CURRENT = b"PATH: $$:\r\n\r"
DEFAULT = CURRENT if CURRENT_ONLY else FALLBACK
WRONG = b"PATH requires a matching BetterCP/M numeric PATH system.\r\n\r"
MISS = b"\n?\r"


class Case(NamedTuple):
    prompt: str
    command: bytes
    opens: tuple[str, ...] = ()
    response: bytes = b"\r"
    rejected: bytes = b""


def marker(prompt, command=b"NAME", fallback=False):
    target, prefix, name = command.rpartition(b":")
    entry = target.decode() + prompt[1:] if prefix else prompt
    origin = "A0" if fallback else entry
    opens = (prompt, origin) if fallback else (origin,)
    text = f"MARK {origin}{name.decode()} DU {entry[0]}/{int(entry[1:]):02X} TAIL[]\r\n\r"
    return Case(prompt, command, opens, text.encode())


def drive_cases(current):
    # The same missing A0-only command isolates the drive at B0, the user
    # at A1 and both dimensions at B1. Explicit C: misses may never fall back.
    def only_a(prompt):
        if current:
            return Case(prompt, b"ONLYA", (prompt,), MISS)
        return marker(prompt, b"ONLYA", fallback=True)

    yield marker("A0")
    yield Case("A0", b"USER 1")
    yield only_a("A1")
    yield Case("A1", b"USER 0")
    yield Case("A0", b"B:CCPTEST /0002", ("B0",), lookup.CCPTEST_PASS)
    yield Case("A0", b"B:")
    yield Case("B0", b"CCPTEST /0002", ("B0",), lookup.CCPTEST_PASS)
    yield only_a("B0")
    yield marker("B0", b"ONLYB")
    yield marker("B0", b"C:ONLYC")
    for user, following in (("0", "1"), ("1", "15"), ("15", "0")):
        prompt = "B" + user
        yield marker(prompt)
        yield marker(prompt, b"C:NAME")
        yield Case(prompt, b"C:ONLYB" if user == "0" else b"C:ONLYC", ("C" + user,), MISS)
        yield marker(prompt)
        if user == "1":
            yield only_a(prompt)
            yield Case(prompt, b"ONLYB", (prompt,) if current else (prompt, "A0"), MISS)
        yield Case(prompt, b"USER " + following.encode())
    yield Case("B0", b"C:")
    yield marker("C0")
    yield Case("C0", b"ONLYB", ("C0",) if current else ("C0", "A0"), MISS)
    yield marker("C0", b"ONLYC")
    yield Case("C0", b"A:")


def operands(token, tail):
    case = marker("A0", token)
    return case._replace(command=token + tail, response=case.response.replace(b"[]", b"[" + tail + b"]"))


# A full line with a one-character verb can deliver 126 tail bytes.
# Type one more character on the second attempt. The command, editor
# transcript and entry bytes must be identical to the accepted line.
LIMIT = b" " + b"X" * 125
SWITCH = (
    operands(b"NAME", b" B:ALPHA.TXT C:BETA.COM"),
    operands(b"Z", LIMIT),
    operands(b"Z", LIMIT)._replace(rejected=b"Y"),
    operands(b"C:NAME", LIMIT[:121]),
    Case("A0", b"PATH /A A0", ("A0",), FALLBACK),
    Case("A0", b"PATH /D A0", ("A0",), CURRENT),
    Case("A0", b"PATH $$ A0", ("A0",), FALLBACK),
) if CURRENT_ONLY else (
    Case("A0", b"PATH $$", ("A0",), CURRENT),
    Case("A0", b"PATH", ("A0",), CURRENT),
)

CASES = (
    Case("A0", b"PATH", ("A0",), DEFAULT),
    Case("A0", b"D:PATH $$", ("D0",), WRONG),
    Case("A0", b"PATH", ("A0",), DEFAULT),
    *drive_cases(CURRENT_ONLY),
    *SWITCH,
    *drive_cases(not CURRENT_ONLY),
    Case("A0", b"PATH /DEFAULT", ("A0",), DEFAULT),
    Case("A0", b"B:"),
    Case("B0", b"ONLYA", ("B0",), MISS) if CURRENT_ONLY else marker("B0", b"ONLYA", fallback=True),
    Case("B0", b"A:"), Case("A0", b"BYE /Y", ("A0",)),
)
LINES = [(case.prompt, case.command) for case in CASES]
KEYS = [case.command + case.rejected for case in CASES]
SCRIPT = ccp.START + "".join(
    f"line [binary format H* {cmd.hex()}] {du[0]} {du[1:]}\n"
    for cmd, (du, _) in zip(KEYS[:-2], LINES[1:])) + ccp.STOP


def check_terminal(data):
    results = list(ccp.terminal_frames(data, LINES))
    if len(results) != len(CASES) - 1:  # terminal_frames checks the final BYE itself
        raise AssertionError("incomplete PATH comparison")
    for case, (_, _, _, output) in zip(CASES, results):
        if output != case.response:
            raise AssertionError(f"{case.prompt} {case.command!r}: {output[:100]!r}")


def check_trace(path, images):
    expected = []
    policy = "00"
    for case in CASES:
        drive, user = case.prompt[0], case.prompt[1:]
        expected.extend(["path " + policy, f"read {drive} {user}", "verb " + case.command.hex().upper()])
        if not case.opens:
            if case.command.startswith(b"USER "):
                expected.append("handled")
            expected.append("loop")
            continue
        token, space, arg = case.command.partition(b" ")
        target, prefix, name = token.rpartition(b":")
        expected.append("load")
        for du in case.opens:
            # The drive comes from the loader FCB, the user from live BDOS.
            number = ord(du[0]) - 64 if prefix or du != case.prompt else 0
            expected.extend([f"context {drive} {du[1:]}", "open " + lookup.fcb(number, name, b"COM")])
        if case.response == MISS:
            expected.append("loop")
            continue
        entry = target.decode() if prefix else drive
        tail = space + arg
        counted = (bytes([len(tail)]) + tail + b"\0").hex().upper()
        first, second = lookup.fcb(), lookup.fcb()
        if arg == b"B:ALPHA.TXT C:BETA.COM":
            first, second = lookup.fcb(2, b"ALPHA", b"TXT"), lookup.fcb(3, b"BETA", b"COM")
        elif arg:
            one, _, two = arg.partition(b" ")
            first, second = lookup.fcb(0, one[:8]), lookup.fcb(0, two)
        if CURRENT_ONLY:
            first += "00000000"
            second += "00000000"
        expected.extend(["prepare", "result 00", "jump", "image " + images[case.opens[-1], name],
                         f"entry {entry} {user} 0080 {first} {second} {counted}"])
        if case.command in (b"PATH $$", b"PATH /D A0"):
            policy = "0100FF"
        elif case.command in (b"PATH /A A0", b"PATH $$ A0"):
            policy = "0200FF0100"
        elif case.command == b"PATH /DEFAULT":
            policy = "00"
    actual = path.read_text().splitlines()
    if actual != expected:
        for i, (got, want) in enumerate(zip(actual, expected)):
            if got != want:
                raise AssertionError(f"event {i}: expected {want}, got {got}")
        raise AssertionError(f"expected {len(expected)} events, got {len(actual)}")
    return sha(path)


def install_markers(disks, images):
    work = disks.parent
    for drive, users in (("A", (0,)), ("B", (0, 1, 15)), ("C", (0, 1, 15))):
        disk = disks / f"drive{drive.lower()}.dsk"
        for user in users:
            names = ["NAME", "ONLY" + drive] if user == 0 else ["NAME"]
            if CURRENT_ONLY and drive == "A":
                names.append("Z")
            for name in names:
                du = f"{drive}{user}"
                stem = du + name
                source = ccp.MARKER.read_text().replace("@ID@", stem)
                file = work / (stem + ".COM")
                binary = tables.assemble(Path.home() / "bin/z80asm", source, file,
                                         work / (stem + ".lst"), 0x100)
                operand = f"{user}:{name}.COM"
                args = ["-T", "raw", "-f", "bettercpm-default", str(disk)]
                subprocess.run(["cpmcp", *args, str(file), operand], cwd=work, check=True)
                copy = work / ("check-" + file.name)
                subprocess.run(["cpmcp", *args, operand, str(copy)], cwd=work, check=True)
                if copy.read_bytes() != binary:
                    raise AssertionError(f"bad marker {stem}")
                images[du, name.encode()] = binary[:16].hex().upper()


def prepare(disks, utility, other, test, rcp):
    a = disks / "drivea.dsk"
    if tables.readback(a, "PATH.COM") != utility:
        raise AssertionError("wrong PATH on boot disk")
    if tables.readback(a, "RCP.CPX") != padded(rcp):
        raise AssertionError("wrong RCP on boot disk")
    images = {("A0", b"PATH"): utility[:16].hex().upper(),
              ("A0", b"BYE"): tables.readback(a, "BYE.COM")[:16].hex().upper(),
              ("B0", b"CCPTEST"): test[:16].hex().upper(),
              ("D0", b"PATH"): other[:16].hex().upper()}
    install_markers(disks, images)
    d = disks / "drived.dsk"
    tables.put(d, "PATH.COM", other)
    if tables.readback(d, "PATH.COM") != other:
        raise AssertionError("wrong cross-layout control")
    return images


def padded(data):
    return data.ljust((len(data) + 127) // 128 * 128, b"\x1a")


def run(image, simulator, traced, work, base, test, module, conventional, protected):
    original = returning.disks_at(image / "rom-disks")
    receipt = image / "rom/rom-xip-qualification.json"
    xip = json.loads(receipt.read_text())
    if (not xip["protected_xip_qualified"] or xip["system_disk_sha256"] != original["drivea.dsk"]
            or xip["simulator_sha256"] != sha(simulator)
            or any(xip[key] != base[key] for key in ("image_sha256", "hex_sha256"))):
        raise ValueError("mismatched protected boot receipt")
    images = {}

    def seed(g, disks):
        images.update(prepare(disks, protected, conventional, test, module))
        return test

    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        directory = work / variant
        baseline = dict(base, source_disks=original, simulator_sha256=sha(binary))
        _, _, report = tables.session(image, binary, directory, baseline, "CCPTEST",
                                      seed, set(), SCRIPT, install_drive="b")
        check_terminal((directory / "transcript.bin").read_bytes())
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    trace = check_trace(work / "observed/lookup.trace", images)
    disks = work / "ram/disks"
    disks.mkdir(parents=True)
    shutil.copyfile(image / "diskdefs", disks.parent / "diskdefs")
    for name in returning.disks_at(image / "disks"):
        shutil.copyfile(image / "disks" / name, disks / name)
    prepare(disks, conventional, protected, test, module)
    tables.put(disks / "driveb.dsk", "CCPTEST.COM", test)
    if tables.readback(disks / "driveb.dsk", "CCPTEST.COM") != test:
        raise AssertionError("incorrect RAM probe")
    ram = lookup.run_ram(simulator, disks.parent, SCRIPT, check_terminal)
    return dict(stock, trace_sha256=trace, ram=ram, xip_sha256=sha(receipt), source_disks=original,
                observed_transcript_sha256=watched["transcript_sha256"],
                image_sha256=base["image_sha256"], hex_sha256=base["hex_sha256"])


def qualify(images, simulator, suite, listing, rcp, path_com, output):
    if CURRENT_ONLY:
        raise ValueError("use run_validation_rom_xsub.py for current-only ledger accounting")
    prior = json.loads(RECORD.read_text())
    reader = json.loads(ccp.RECORD.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    catalog = returning.catalog_for(suite)
    program_hash = returning.pinned(suite, lookup.TEST)
    if (prior["baseline_sha256"] != sha(lookup.RECORD) or prior["suite_revision"] != returning.SUITE
            or set(images) != set(prior["runs"]) or sha(simulator) != prior["simulator_sha256"]
            or sha(ccp.MARKER) != prior["marker_sha256"] or sha(rcp) != prior["rcp_sha256"]):
        raise ValueError("unexpected protected CCP campaign inputs or RCP module")
    output.mkdir(parents=True, exist_ok=False)
    previous = output / "previous"
    previous.mkdir()
    owners = {**ccp.CARDS, **ccp.COMMAND_CARDS, **lookup.CARDS}
    cards = {**reader["controlled_phases"], **owners}
    if (cards != prior["controlled_phases"]
            or tables.supplement(catalog, history, previous, cards, ccp_cards=owners) != prior["required"]
            or sha(previous / "cards.tsv") != prior["cards_sha256"]):
        raise ValueError("previous lookup ledger mismatch")
    fields = prior["layout"]
    first = images["332-focused"] / "rom"
    protected = first / "PATH.COM"
    live = json.loads((first / "rom-ccp.json").read_text())["links"]["LY_LERR"] + 1
    for image in images.values():
        manifest, _ = returning.verified_boot(image)
        ccp_meta = json.loads((image / "rom/rom-ccp.json").read_text())
        if (lookup.layout(image, listing) != fields or ccp_meta["links"]["LY_LERR"] + 1 != live
                or sha(image / "rom/PATH.COM") != sha(protected) or sha(protected) == sha(path_com)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError("inconsistent protected layout, PATH or CCP")
    fields = dict(fields, LIVE_PATH=live)
    traced = lookup.observer(simulator, output, fields)
    runs = {}
    for label, image in images.items():
        result = run(image, simulator, traced, output / label, prior["runs"][label],
                     (suite / lookup.TEST).read_bytes(), rcp.read_bytes(),
                     padded(path_com.read_bytes()), padded(protected.read_bytes()))
        if result["program_sha256"] != program_hash:
            raise AssertionError("CCPTEST changed during qualification")
        runs[label] = result
        print(label, "protected and RAM PASS", list(CARDS), result["stack_free"])
    default = output / "default"
    default.mkdir()
    both = {"0495": CARDS["0495"]}
    ordinary = tables.supplement(catalog, history, default, {**cards, **both}, ccp_cards={**owners, **both})
    cards.update(CARDS)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards={**owners, **CARDS})
    report = dict(scope="Cumulative ledger with 0493 and 0494 qualified under PATH $$ only",
                  default=dict(required=ordinary, cards_sha256=sha(default / "cards.tsv"),
                               differences={"0493": "B0 falls back to A0", "0494": "A1 falls back to A0"}),
                  baseline_sha256=sha(RECORD), rcp_sha256=sha(rcp),
                  ram_path_sha256=sha(path_com), rom_path_sha256=sha(protected),
                  suite_revision=returning.SUITE, simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), observer_header_sha256=sha(lookup.HEADER),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  runner_sha256=sha(Path(__file__)), ccp_runner_sha256=sha(Path(ccp.__file__)),
                  lookup_runner_sha256=sha(Path(lookup.__file__)),
                  marker_sha256=sha(ccp.MARKER), listing_sha256=sha(listing), layout=fields,
                  cards_sha256=sha(output / "cards.tsv"), required=counts,
                  controlled_phases=cards, runs=runs)
    (output / "rom-ccp-path.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts, "default", ordinary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite",
                   "ccp-listing", "rcp", "path-com", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.ccp_listing.resolve(),
            args.rcp.resolve(), args.path_com.resolve(), args.output.resolve())
