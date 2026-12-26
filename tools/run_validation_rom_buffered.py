#!/usr/bin/env python3
"""Verify BDOS Function 10 on the maintained cpmsim ROM and paired RAM."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil

from system_layout import CURRENT_ONLY
import constest_input_cases as keys
import run_validation_rom_character as character
from run_validation_rom_character import CONFIRM, PROGRAM, SUMMARY, submit
from run_validation_rom_submit import A_DISK, ccp, exits, lookup, retry, returning, sha, tables

BASE = tables.BASE.parent / "2026-12-17-cpmsim-rom"
RECORD = BASE / "rom-character.json"
HEADER = Path(__file__).with_name("cpmsim_buffer_trace.h")
WITNESS = tables.FIXTURES / "rom-buffer.mac"
ERASE = b"\x08 \x08"
DEL_PROMPT = b"Can this keyboard send ASCII DEL (7Fh)? (Y/U; U=untested) "
START = b"Press any key to start the test: "
FILL = (b"ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 10)[:255]
MARGIN = b"\x08\x7fA\x08\x08X\r"
MARGIN_ECHO = b"A" + ERASE + b"X\r\r\nMAX>"
FULL_ECHO = FILL + b"\r\r\nBUFFER 255 OK\r\n"


def cases():
    # Prompt, exact keystrokes, caller's maximum, counted data and raw echo.
    cases = {}
    for n, prompt, sent, data in keys.BUFFERED:
        echo = b"AB" + ERASE + b"C" if n in (115, 116, 122) else data
        cases[n] = [(prompt, sent, 1 if n == 113 else 8, data, echo)]
    cases[107] = [
        (b"Maximum is 1. Type Z only; call must return without Enter: ", b"Z", 1, b"Z", b"Z"),
        (b"Expect count 01 and data [Q]: ", b"Q\r", 255, b"Q", b"Q")]
    for n, prompt, sent, data, visible in keys.CONTROLS:
        echo = b"AB" + ERASE * 2 + b"CD" if n == 121 else visible
        if CURRENT_ONLY and n in (119, 120):
            echo = echo.replace(b"#\r\n", b"#\r\n" + b" " * len(prompt))
        cases[n] = [(prompt, sent, 8, data, echo)]
    cases[123] = [(b"Type AB then Enter. Expect count 02/data [AB]: ", b"AB\r", 8, b"AB", b"AB")]
    # Exercise abandonment last, then run the independent COM at the new prompt.
    cases[117] = [(START, b"\x03", 8, None, None)]
    return {f"{n:04d}": steps for n, steps in cases.items()}


CASES = cases()
CARDS = {k: "CONSTEST/" + k + (",BUFFER" if k in ("0107", "0113", "0122") else "") for k in CASES}


def response(data, echo):
    return echo + b"\r\r\nOBSERVED: count=%02X; data=[" % len(data) + data + b"]\r\n"


def script():
    text = ccp.START + r'''
proc exact_bytes {suffix expected} {
    expect -timeout 5 -exact $suffix
    if {$expect_out(buffer) ne [binary format H* $expected]} {exit 2}
}
'''
    for card, steps in CASES.items():
        text += f'send -s -- "B:CONSTEST /{card}\\r"\nexpect -exact {{Probe {card}: }}\n'
        if card == "0116":
            text += f"expect -exact {{{DEL_PROMPT.decode()}}}\nsend -- Y\n"
        for index, (prompt, sent, _, data, echo) in enumerate(steps):
            text += f"expect -exact [binary format H* {prompt.hex()}]\n"
            if card == "0117":
                text += 'send -- K\nexpect -exact "\\r\\n"\n'
            text += f"send -- [binary format H* {sent.hex()}]\n"
            if data is None:
                continue
            result = response(data, echo)
            text += f'exact_bytes "\\x5d\\r\\n" {result.hex()}\n'
            if index + 1 < len(steps):
                continue
            if card == "0123":
                # Check the count, never select a required sentinel beyond the data.
                text += r'''expect -exact {Do OBSERVED and EXPECTED match? (Y/N; no Enter) }
if {![regexp {^OBSERVED: byte after returned data=([0-9A-F]{2})\r\nDo OBSERVED and EXPECTED match\? \(Y/N; no Enter\) $} $expect_out(buffer) match byte]} {exit 3}
if {$byte eq "0D" || $byte eq "0A"} {exit 3}
'''
            else:
                text += f"exact_bytes {{{CONFIRM.decode()}}} {CONFIRM.hex()}\n"
            text += f"send -- Y\nexpect -exact {{{card}  P  R}}\n"
        text += "expect -exact [format {A0>  %cA0> } 13]\n"
    text += 'send -s -- "B:BUFFER\\r"\nexpect -exact {EDIT>}\n'
    text += f"send -- [binary format H* {MARGIN.hex()}]\nexact_bytes {{MAX>}} {MARGIN_ECHO.hex()}\n"
    text += f"send -- {{{FILL.decode()}}}\nexact_bytes {{BUFFER 255 OK}} {FULL_ECHO[:-2].hex()}\n"
    return text + "expect -exact [format {A0>  %cA0> } 13]\n" + ccp.STOP.removeprefix("line A: A\n")


def install(work, disks, program):
    witness = tables.assemble(Path.home() / "bin/z80asm", WITNESS.read_text(), work / "BUFFER.COM",
                              work / "buffer.lst", 0x100)
    disk = disks / "driveb.dsk"
    tables.put(disk, "BUFFER.COM", witness)
    if tables.readback(disk, "BUFFER.COM") != witness:
        raise AssertionError("wrong boundary witness")
    return program


def check_terminal(data):
    commands = [b"B:CONSTEST /" + k.encode() for k in CASES] + [b"B:BUFFER", b"BYE /Y"]
    frames = [row[3] for row in ccp.terminal_frames(data, [("A", cmd) for cmd in commands])]
    if len(frames) != len(CASES) + 1 or frames[-1] != b"EDIT>" + MARGIN_ECHO + FULL_ECHO + b"\r":
        raise AssertionError("wrong margin, full-buffer echo or recovery after Ctrl-C")
    for (card, steps), frame in zip(CASES.items(), frames):
        banner, sep, probe = frame.partition(b"\r\nProbe " + card.encode() + b": ")
        _, newline, body = probe.partition(b"\r\n")
        if not sep or not newline or b"Probe " in banner or b"Summary:" in banner or CONFIRM in banner:
            raise AssertionError(f"missing or duplicate probe {card}")
        if card == "0117":
            expected = (b"At the empty input line press Ctrl-C.\r\n"
                        b"PASS means CP/M returns directly to the CCP; no PASS row follows.\r\n"
                        + START + b"\r\n\r")
            if body != expected:
                raise AssertionError("Ctrl-C did not go straight back to the CCP")
            continue
        if card == "0116" and DEL_PROMPT + b"Y\r\n" + steps[0][0] not in body:
            raise AssertionError("DEL readiness missing")
        _, found, body = body.partition(steps[0][0])
        expected = b""
        for index, (prompt, _, _, counted, echo) in enumerate(steps):
            if index:
                expected += b"\r\nMaximum is now 255. Type Q then Enter.\r\n" + prompt
            expected += response(counted, echo)
        if not found or not body.startswith(expected):
            raise AssertionError(f"wrong echo or buffer for {card}")
        body = body[len(expected):]
        if card == "0123":
            after = re.match(rb"OBSERVED: byte after returned data=([0-9A-F]{2})\r\n", body)
            if not after or after[1] in (b"0D", b"0A"):
                raise AssertionError("missing observation or stored line ending")
            body = body[after.end():]
        score = CONFIRM + b"Y\r\n" + card.encode() + b"  P  R  "
        if (not body.startswith(score) or not body.endswith(SUMMARY)
                or not re.fullmatch(rb"[^\r\n]+", body[len(score):-len(SUMMARY)])):
            raise AssertionError(f"wrong score for {card}")
    return tables.digest(b"".join(frames))


def check_trace(path):
    # Addresses belong to the pinned CONSTEST and the assembled companion.
    # One extra transient entry at the end is BYE /Y.
    entry = "entry F1A7 D506" if CURRENT_ONLY else "entry F1AC D501"
    expected = []
    for steps in CASES.values():
        expected.append(entry)
        for _, sent, maximum, data, _ in steps:
            expected.append(f"read 93A5 {maximum}")
            if data is None:
                expected.extend(["restart", "abandon 1"])
            else:
                expected.append(f"return {len(sent)} {len(data)} {data.hex().upper()}")
        expected.append("warm")
    expected.extend([entry, "read 0176 8", f"return {len(MARGIN)} 1 58",
                     "read 0180 255", "return 255 255 " + FILL.hex().upper(),
                     "ret" if CURRENT_ONLY else "warm", entry])
    actual = path.read_text().splitlines()
    if actual != expected:
        line = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                    min(len(actual), len(expected)))
        raise AssertionError(f"unexpected Function 10 trace at line {line + 1}")
    return sha(path)


def run(image, simulator, traced, base, work, program):
    test = script()
    reports = {}
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        _, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "CONSTEST", lambda g, disks: install(dest, disks, program),
                                      set(), test, install_drive="b")
        reports[variant] = dict(report, frames_sha256=check_terminal((dest / "transcript.bin").read_bytes()),
                                buffer_sha256=sha(dest / "BUFFER.COM"))
    stock = reports["stock"]
    observed = reports["observed"]
    observed["trace_sha256"] = check_trace(work / "observed/buffer.trace")
    for field in ("initial", "final", "program_sha256", "stack_free", "frames_sha256", "buffer_sha256"):
        if stock[field] != observed[field]:
            raise AssertionError(f"observer changed {field}")
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("paired RAM media mismatch")

    def verify(data):
        if check_terminal(data) != stock["frames_sha256"]:
            raise AssertionError("RAM and protected console responses differ")

    reports["ram"] = lookup.run_ram(simulator, ram, test, verify)
    return reports


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(character.RECORD.read_text())
    devices = json.loads(submit.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    program_sha = returning.pinned(suite, PROGRAM)
    program = (suite / PROGRAM).read_bytes()
    if (prior["baseline_sha256"] != sha(character.RECORD) or previous["baseline_sha256"] != sha(submit.RECORD)
            or set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"] or program_sha != prior["program_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]
            or tables.digest(program) != program_sha):
        raise ValueError("unexpected character campaign inputs")
    output.mkdir(parents=True)
    (output / "submission").mkdir()
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        def select(record):
            return record["default"] if key == "default" else record

        submission = output / "submission" / key
        original = submit.ledger(catalog, history, select(devices), submission)
        if any(original[k] != select(previous)[k] for k in original):
            raise ValueError(f"incorrect {key} submission baseline")
        check = character.extend(submission / "cards.tsv", select(previous), output / "previous" / key,
                                 character.CARDS)
        if any(check[k] != select(prior)[k] for k in check):
            raise ValueError(f"incorrect {key} character baseline")
    layout = previous["layout"]
    traced = lookup.observer(simulator, output, layout, source=HEADER, callback="observe_buffer")

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]):
            raise ValueError(f"unexpected {label} media")
        result = run(image, simulator, traced, base, output / label, program)
        print(label, len(CASES), "ROM, observed ROM and RAM PASS", flush=True)
        return label, dict(base, buffered=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    for field in ("frames_sha256", "buffer_sha256", "trace_sha256"):
        if len({run["buffered"]["observed"][field] for run in runs.values()}) != 1:
            raise AssertionError(f"inconsistent {field}")
    default = character.extend(output / "previous/default/cards.tsv", prior["default"], output / "default", CARDS)
    combined = character.extend(output / "previous/combined/cards.tsv", prior, output, CARDS)
    record = dict(scope=prior["scope"], default=default, **combined, controlled=CARDS, withheld=prior["withheld"],
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE, layout=layout,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), header_sha256=sha(HEADER), program_sha256=program_sha,
                  witness_sha256=sha(WITNESS), runner_sha256=sha(Path(__file__)),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (keys, ccp, lookup, retry, returning, submit, tables, character)},
                  script_sha256=tables.digest(script().encode()),
                  cases={k: [dict(input_hex=i.hex(), maximum=m, data_hex=d.hex() if d is not None else None,
                                  echo_hex=e.hex() if e is not None else None) for _, i, m, d, e in steps]
                         for k, steps in CASES.items()},
                  margin_hex=MARGIN.hex(), full_hex=FILL.hex(), runs=runs)
    (output / "rom-buffered.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
