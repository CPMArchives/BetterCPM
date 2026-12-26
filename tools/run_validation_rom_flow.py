#!/usr/bin/env python3
"""Measure formatted and direct BDOS console flow control and LIST echo on cpmsim."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess

from system_layout import CURRENT_ONLY
import run_validation_rom_buffered as buffered
from run_validation_rom_buffered import A_DISK, ccp, character, exits, lookup, retry, returning, sha, submit, tables

RECORD = buffered.BASE / "rom-buffered.json"
HEADER = Path(__file__).with_name("cpmsim_flow_trace.h")
PROBE = tables.FIXTURES / "rom-flow.mac"
CARDS = {"0063": "FLOW/2-stop", "0064": "FLOW/9-stop", "0065": "FLOW/2-list",
         "0066": "FLOW/9-list", "0078": "FLOW/6-stop", "0079": "FLOW/6-list",
         "0101": "FLOW/1-stop", "0102": "FLOW/1-list"}
CONSOLE = b"2>T 9>STR 1>X 6>. L>G2PRINT[N]OFF>H OK\r\n\r"
PRINTER = b"G2PRINT[]OFF>"
SCRIPT = ccp.START + r'''
proc pause_check {keys} {
    expect_before
    set start [clock milliseconds]
    send -- $keys
    set timeout 1
    expect {
        -re {.+} {exit 2}
        eof {exit 3}
        timeout {}
    }
    set log [open pauses.txt a]
    puts $log [expr {[clock milliseconds] - $start}]
    close $log
    expect_before timeout {exit 1} eof {exit 1}
    send -- "\x11"
}
send -s -- "B:FLOW\r"
expect -exact {2>}
pause_check "\x13"
expect -exact {T 9>}
pause_check "\x13"
expect -exact {STR 1>}
pause_check "X\x13"
expect -exact {X 6>}
send -- "\x13"
expect -exact {. L>}
send -- "\x10G"
expect -exact {G2PRINT[}
send -- "\x10"
expect -exact {N]OFF>}
send -- "\x10H"
expect -exact "H OK\r\n"
expect -exact [format {A0>  %cA0> } 13]
''' + ccp.STOP.removeprefix("line A: A\n")


if CURRENT_ONLY:
    CONSOLE = CONSOLE.replace(b"L>G", b"L>\rG").replace(b"OFF>H", b"OFF>\rH")
    for key in ("G", "H"):
        SCRIPT = SCRIPT.replace(r'send -- "\x10' + key + '"',
                                r'send -- "\x10\r"' + '\n' + r'expect -exact "\r"' + '\nsend -- ' + key)


def expected_trace():
    events = []

    def send(fn, data, *, echo=False):
        for byte in data:
            events.append(f"{fn} out {byte:02X}")
            if echo:
                events.append(f"{fn} list {byte:02X}")

    def direct(byte, key):
        # Status and CONIN belong to the following input call only.
        events.extend([f"6 call {byte:02X}", f"6 out {byte:02X}", "6 call FF",
                       "6 status", f"6 in {key:02X}"])

    send(9, b"2>")
    events.extend(["2 in 13", "2 in 11"])
    send(2, b"T")
    send(9, b" 9>")
    events.extend(["9 in 13", "9 in 11"])
    send(9, b"STR 1>")
    events.extend(["1 in 58", "1 in 13", "1 in 11"])
    send(1, b"X")
    send(9, b" 6>")
    direct(ord("."), 0x13)
    send(9, b" L>")
    if CURRENT_ONLY:
        events.extend(["10 in 10", "10 in 0D"])
        send(10, b"\r", echo=True)
        events.append("1 in 47")
    else:
        events.extend(["1 in 10", "1 in 47"])
    send(1, b"G", echo=True)
    send(2, b"2", echo=True)
    send(9, b"PRINT[", echo=True)
    direct(ord("N"), 0x10)
    send(9, b"]OFF>", echo=True)
    if CURRENT_ONLY:
        events.extend(["10 in 10", "10 in 0D"])
        send(10, b"\r")
        events.append("1 in 48")
    else:
        events.extend(["1 in 10", "1 in 48"])
    send(1, b"H")
    send(9, b" OK\r\n")
    return ("\n".join(events) + "\n").encode()


def check_terminal(data):
    lines = [("A", b"B:FLOW"), ("A", b"BYE /Y")]
    if [row[3] for row in ccp.terminal_frames(data, lines)] != [CONSOLE]:
        raise AssertionError("unexpected console output or incomplete FLOW")


def endpoints(work, observed=False):
    if (work / "printer.txt").read_bytes() != PRINTER:
        raise AssertionError("unexpected LIST capture")
    pauses = [int(line) for line in (work / "pauses.txt").read_text().splitlines()]
    if len(pauses) != 3 or min(pauses) < 900:
        raise AssertionError(f"incomplete pause windows {pauses}")
    result = dict(pause_ms=pauses, printer_sha256=sha(work / "printer.txt"))
    if observed:
        trace = work / "flow.trace"
        if trace.read_bytes() != expected_trace():
            raise AssertionError("wrong BIOS event order, function or byte")
        result["trace_sha256"] = sha(trace)
    return result


def run(image, simulator, traced, base, work):
    source = f"RETAIN EQU {int(CURRENT_ONLY)}\n" + PROBE.read_text()
    reports = {}
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        _, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "FLOW", lambda g, disks: source, set(), SCRIPT, install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes())
        reports[variant] = dict(report, **endpoints(dest, variant == "observed"))
    stock = reports["stock"]
    for key in ("initial", "final", "program_sha256", "stack_free"):
        if stock[key] != reports["observed"][key]:
            raise AssertionError(f"observer changed {key}")
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("paired RAM media mismatch")
    control = lookup.run_ram(simulator, ram, SCRIPT, check_terminal)
    reports["ram"] = dict(control, **endpoints(ram))
    return reports


def prove_pauses(simulator, stock, output):
    """An ordinary key must make each silence check fail at the intended byte."""
    env = dict(os.environ, CPMSIM_ROM_START=tables.ROM_START)
    env["PATH"] = str(simulator.parent / "srctools") + os.pathsep + env["PATH"]
    controls = {}
    for index, (fn, prefix) in enumerate([(2, b"2>T"), (9, b"2>T 9>S"), (1, b"2>T 9>STR 1>X")]):
        dest = output / f"early-{fn}"
        shutil.copytree(stock / "disks", dest / "disks")
        shutil.copyfile(stock / "rom-boot.hex", dest / "rom-boot.hex")
        parts = SCRIPT.split(r"\x13")
        altered = r"\x13".join(parts[:index+1]) + "K" + r"\x13".join(parts[index+1:])
        (dest / "early.exp").write_text(altered)
        result = subprocess.run(["expect", "early.exp", str(simulator)], cwd=dest, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=25)
        (dest / "transcript.bin").write_bytes(result.stdout)
        if result.returncode != 2 or b"\r\n" + prefix not in result.stdout:
            raise AssertionError(f"premature Function {fn} output went undetected")
        controls[str(fn)] = dict(exit_status=result.returncode, prefix_hex=prefix.hex(),
                                 transcript_sha256=tables.digest(result.stdout))
    return controls


def reproduce(suite, prior, output):
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    stages = [("submission", character.RECORD, submit.CARDS),
              ("character", buffered.RECORD, character.CARDS),
              ("previous", RECORD, buffered.CARDS)]
    for name, _, _ in stages:
        (output / name).mkdir()
    for key in ("default", "combined"):
        def select(record):
            return record["default"] if key == "default" else record

        source = submit.RECORD
        baseline = select(json.loads(source.read_text()))
        for name, path, cards in stages:
            target = output / name / key
            record = json.loads(path.read_text())
            if record["baseline_sha256"] != sha(source):
                raise ValueError(f"wrong predecessor for {name}")
            if name == "submission":
                result = submit.ledger(catalog, history, baseline, target)
            else:
                result = character.extend(previous / "cards.tsv", baseline, target, cards)
            if any(select(record)[k] != result[k] for k in result):
                raise ValueError(f"incorrect {key} ledger for {name}")
            previous, source, baseline = target, path, result
        if baseline["cards_sha256"] != select(prior)["cards_sha256"]:
            raise ValueError("buffered ledger changed")


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    if (set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected buffered campaign inputs")
    output.mkdir(parents=True)
    reproduce(suite, prior, output)
    layout = prior["layout"]
    traced = lookup.observer(simulator, output, layout, source=HEADER, callback="observe_flow")

    def exercise(label):
        image = images[label]
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]):
            raise ValueError(f"unexpected {label} media")
        result = run(image, simulator, traced, base, output / label)
        print(label, "ROM, observed ROM and RAM PASS", flush=True)
        return label, dict(base, flow=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    if len({run["flow"]["stock"]["program_sha256"] for run in runs.values()}) != 1:
        raise AssertionError("different FLOW binaries")
    controls = prove_pauses(simulator, output / "332-focused/stock", output)
    default = character.extend(output / "previous/default/cards.tsv", prior["default"], output / "default", CARDS)
    combined = character.extend(output / "previous/combined/cards.tsv", prior, output, CARDS)
    record = dict(scope=prior["scope"], default=default, **combined, controlled=CARDS, withheld=prior["withheld"],
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE, layout=layout,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), header_sha256=sha(HEADER), witness_sha256=sha(PROBE),
                  runner_sha256=sha(Path(__file__)), script_sha256=tables.digest(SCRIPT.encode()),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (ccp, lookup, retry, returning, submit, tables, character, buffered)},
                  console_hex=CONSOLE.hex(), printer_hex=PRINTER.hex(), trace=expected_trace().decode().splitlines(),
                  premature_output=controls, runs=runs)
    (output / "rom-flow.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
