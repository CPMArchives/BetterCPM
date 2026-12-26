#!/usr/bin/env python3
"""Check interactive CONSTEST character I/O on the maintained protected and paired RAM images."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import re
import shutil

import constest_input_cases as keys
import run_validation_rom_submit as submit
from run_validation_rom_submit import A_DISK, ccp, exits, lookup, retry, returning, sha, tables

RECORD = submit.RECORD.with_name("rom-submit.json")
PROGRAM = "suite/build/CONSTEST.COM"
WITNESS = tables.FIXTURES / "rom-echo.mac"
CONFIRM = b"Do OBSERVED and EXPECTED match? (Y/N; no Enter) "
SUMMARY = (b"\r\n\r\nSummary: 1 pass, 0 fail, 0 error, 0 observations\r\n"
           b"Details: CONSTEST /NNNN:REPORT   Help: CONSTEST /HELP\r\n\r")
ECHO = b"ABC\x08X\r\nA       B\r\nRETURN 08 09\r\n\r"


def cases():
    # The captured output must match these literal bytes before we send Y.
    # Never construct an expected result from the guest's EXPECTED line.
    specs = {}
    for n, word in ((52, b"A"), (53, b"$"), (54, b"F9ADDR"), (55, b"LEFT"),
                    (56, b"X"), (57, b""), (75, b"D"), (76, b"Q")):
        suffix = b" (one dollar-sign character)" if n == 53 else b""
        specs[n] = (b"", b"", b"OBSERVED: [" + word + b"]\r\nEXPECTED: [" + word + b"]" + suffix)
    for n in range(58, 63):
        line = b"A\r\nB" if n == 58 else b"A       B"
        specs[n] = (b"", b"", b"OBSERVED:\r\n" + line + b"\r\nEXPECTED:\r\n" + line)
    specs[77] = (b"", b"", b"OBSERVED bytes/display: [A\tB]\r\n"
                 b"EXPECTED: console receives A, TAB byte, B; BDOS adds no spaces.")
    specs[81] = (b"", b"", b"Do not type a key. This probe should return immediately.\r\n"
                 b"OBSERVED: the E=FF call returned; result A=00\r\n"
                 b"EXPECTED: immediate return without waiting for a key.\r\n"
                 b"Answer Y if it returned immediately; N if it waited.")
    specs[82] = (b"", b"", b"Do not type a key. Check the displayed A value.\r\n"
                 b"OBSERVED: no key was ready; returned A=00\r\nEXPECTED: A=00.\r\n"
                 b"Answer Y only if A=00; otherwise answer N.")
    specs[85] = (b"Press any key to start with an empty input queue: ", b"K",
                 b"\r\n\r\nOBSERVED: return A=00\r\nEXPECTED: A=00.")
    specs[91] = (b"Press Q now: ", b"Q", b"Q\r\nOBSERVED: return A=51\r\nEXPECTED: A=51 (Q).")
    specs[92] = (b"Wait briefly, then press B: ", b"B",
                 b"B\r\nOBSERVED: return A=42\r\nEXPECTED: call waited and returned A=42 (B).")
    answers = {83: b"A=4B (K).", 84: b"empty brackets and A=55 (U).", 93: b"A=52 (R).",
               94: b"[G] and A=47.", 95: b"CR was echoed and A=0D.", 96: b"LF was echoed and A=0A.",
               99: b"empty brackets and A=01."}
    for n, prompt, key, observed, *_ in keys.DIRECT + keys.ECHO:
        if n not in range(91, 101) and n not in (83, 84):
            continue
        result = observed.removesuffix(b"\r\n")
        if n in answers:
            result += b"\r\nEXPECTED: " + answers[n]
        specs[n] = (prompt, key, result)
    return {f"{n:04d}": (p, k, result + b"\r\n" + CONFIRM)
            for n, (p, k, result) in sorted(specs.items())}


CASES = cases()
CARDS = {card: "CONSTEST/" + card + (",ECHO" if card in ("0097", "0098", "0100") else "")
         for card in CASES}


def script():
    # Collect the complete response, including leading control characters.
    # A substring match alone would miss an extra echo or extra TAB padding.
    text = ccp.START + r'''
proc exact_bytes {suffix expected seconds} {
    expect -timeout $seconds -exact $suffix
    if {$expect_out(buffer) ne [binary format H* $expected]} {exit 2}
}
send -s -- "B:ECHOCHK\r"
expect -exact "\r\nABC"
send -- "\x08"
exact_bytes "\r\nA" 08580d0a41 5
send -- "\x09"
exact_bytes "RETURN 08 09\r\n" 20202020202020420d0a52455455524e2030382030390d0a 5
expect -exact [format {A0>  %cA0> } 13]
'''
    for card, (prompt, key, result) in CASES.items():
        text += f'send -s -- "B:CONSTEST /{card}\\r"\nexpect -exact {{Probe {card}: }}\nexpect -exact "\\r\\n"\n'
        if key:
            text += f"exact_bytes [binary format H* {prompt.hex()}] {prompt.hex()} 5\n"
            if card == "0092":
                text += """expect_before
set saved_timeout $timeout
set timeout 1
expect {
    -re {.+} {exit 3}
    eof {exit 4}
    timeout {}
}
set timeout $saved_timeout
"""
                text += 'expect_before timeout {exit 1} eof {exit 1}\n'
            text += f"send -- [binary format H* {key.hex()}]\n"
        timeout = 1 if card in ("0081", "0082") else 5
        text += f"exact_bytes {{{CONFIRM.decode()}}} {result.hex()} {timeout}\n"
        text += f"send -- Y\nexpect -exact {{{card}  P  R}}\nexpect -exact [format {{A0>  %cA0> }} 13]\n"
    return text + ccp.STOP.removeprefix("line A: A\n")


def check_terminal(data):
    commands = [b"B:ECHOCHK", *(b"B:CONSTEST /" + card.encode() for card in CASES), b"BYE /Y"]
    frames = [row[3] for row in ccp.terminal_frames(data, [("A", cmd) for cmd in commands])]
    if len(frames) != len(commands)-1 or frames[0] != ECHO:
        raise AssertionError("wrong Function 1 backspace or TAB return and echo")
    for (card, (prompt, _, result)), frame in zip(CASES.items(), frames[1:]):
        marker = b"\r\nProbe " + card.encode() + b": "
        banner, sep, body = frame.partition(marker)
        _, newline, body = body.partition(b"\r\n")
        expected = prompt + result + b"Y\r\n" + card.encode() + b"  P  R  "
        if (not sep or not newline or not body.startswith(expected) or not body.endswith(SUMMARY)
                or not re.fullmatch(rb"[^\r\n]+", body[len(expected):-len(SUMMARY)])
                or b"Probe " in banner or b"Summary:" in banner or CONFIRM in banner):
            raise AssertionError(f"wrong observation or score for {card}: {frame!r}")
    return tables.digest(b"".join(frames))


def run(image, simulator, base, work, program):
    def install(g, disks):
        witness = tables.assemble(Path.home() / "bin/z80asm", WITNESS.read_text(), disks.parent / "ECHOCHK.COM",
                                  disks.parent / "echo.lst", 0x100)
        tables.put(disks / "driveb.dsk", "ECHOCHK.COM", witness)
        if tables.readback(disks / "driveb.dsk", "ECHOCHK.COM") != witness:
            raise AssertionError("wrong echo witness")
        return program

    test = script()
    rom = work / "protected"
    _, _, report = tables.session(image, simulator, rom, dict(base, simulator_sha256=sha(simulator)),
                                  "CONSTEST", install, set(), test, install_drive="b")
    frames = check_terminal((rom / "transcript.bin").read_bytes())
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(rom / "disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if returning.disks_at(disks) != {**report["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("paired RAM media mismatch")

    def verify(data):
        if check_terminal(data) != frames:
            raise AssertionError("RAM and protected console responses differ")

    control = lookup.run_ram(simulator, ram, test, verify)
    return dict(report, ram=control, frames_sha256=frames, echo_sha256=sha(rom / "ECHOCHK.COM"))



def extend(source, prior, output, cards, *, owner="CONSTEST.COM", previous="NOT_CAPTURED"):
    """Add externally verified rows without reclassifying untouched or skipped cards."""
    if previous not in ("NOT_CAPTURED", "-"):
        raise ValueError("expected an open card status")
    if sha(source) != prior["cards_sha256"] or cards.keys() & prior["controlled_phases"].keys():
        raise ValueError("wrong predecessor or duplicate card")
    with source.open() as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        rows = list(reader)
    updated = set()
    for row in rows:
        card = row["ledger_entry"]
        if card not in cards:
            continue
        if (card in updated or row["executable"] != owner or row["classification"] != "REQUIRED"
                or row["returning"] != previous or row["combined"] != previous or row["controlled_phases"]):
            raise ValueError(f"unexpected {owner} card {card}")
        row.update(combined="PASS_CONTROLLED", controlled_phases=cards[card])
        updated.add(card)
    counts = Counter(r["combined"] for r in rows if r["classification"] == "REQUIRED")
    expected = prior["required"].copy()
    expected[previous] -= len(cards)
    expected["PASS_CONTROLLED"] += len(cards)
    # Keep exhausted categories explicit when the final open card moves.
    for status in expected:
        counts.setdefault(status, 0)
    if len(rows) != 627 or updated != cards.keys() or dict(counts) != expected:
        raise ValueError("incomplete controlled accounting")
    output.mkdir(exist_ok=True)
    with (output / "cards.tsv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, reader.fieldnames, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=dict(counts),
                controlled_phases={**prior["controlled_phases"], **cards})


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(submit.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(submit.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected SUBMIT campaign inputs")
    program_sha = returning.pinned(suite, PROGRAM)
    program = (suite / PROGRAM).read_bytes()
    if tables.digest(program) != program_sha:
        raise ValueError("CONSTEST changed")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = submit.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]):
            raise ValueError(f"unexpected {label} media")
        result = run(image, simulator, base, output / label, program)
        print(label, len(CASES), "ROM and RAM PASS", flush=True)
        return label, dict(base, console=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    for field in ("frames_sha256", "echo_sha256", "program_sha256"):
        if len({run["console"][field] for run in runs.values()}) != 1:
            raise AssertionError(f"inconsistent {field}")
    default = extend(output / "previous/default/cards.tsv", prior["default"], output / "default", CARDS)
    combined = extend(output / "previous/combined/cards.tsv", prior, output, CARDS)
    record = dict(scope="Measured on default PATH. Combined retains the earlier PATH $$ checks for 0493/0494.",
                  default=default, **combined, controlled=CARDS, withheld=prior["withheld"],
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  program_sha256=program_sha, witness_sha256=sha(WITNESS), runner_sha256=sha(Path(__file__)),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in (keys, ccp, lookup, retry, returning, submit, tables)},
                  script_sha256=tables.digest(script().encode()), blocking_check_seconds=1,
                  cases={k: dict(prompt_hex=p.hex(), input_hex=i.hex(), response_hex=r.removesuffix(CONFIRM).hex())
                         for k, (p, i, r) in CASES.items()}, runs=runs)
    (output / "rom-character.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
