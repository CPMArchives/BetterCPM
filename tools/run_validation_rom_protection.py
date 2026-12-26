#!/usr/bin/env python3
"""Check file and drive write protection on Standard cpmsim ROM and paired RAM."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

import run_validation_rom_iofields as fields
from run_validation_rom_iofields import A_DISK, ccp, character, exits, lookup, retry, returning, sha, tables
from run_validation_rom_readonly import B_DISK, D_DISK, resident

RECORD = fields.RECORD.with_name("rom-iofields.json")
HEADER = Path(__file__).with_name("cpmsim_protection_trace.h")
INPUTS = ("suite/build/RANDTEST.COM", "suite/build/DISKTEST.COM", "suite/runtime-payload/BTRO.DAT")
FILES = {"0368": 21, "0369": 34}
DRIVES = {
    "0379": (22, "Make", b"ROTEST  TST"),
    "0380": (21, "sequential write", b"BTFULL  DAT"),
    "0381": (34, "random write", b"BTFULL  DAT"),
    "0382": (19, "Delete", b"BTREL   DAT"),
    "0383": (23, "Rename", b"BTREL   DAT"),
    "0384": (22, "mutation", b"ROGUARD TST"),
}
ASK = b"Enter its configured drive letter, or Q to quit (B-P or Q): "


def prepare(g, disks, inputs):
    rand, disk, bt = inputs
    resident.put(disks, "B", 0, "BTRO.DAT", bt, "r")
    tables.put(disks / B_DISK, "DISKTEST.COM", disk)
    # SCRATCH /DISK consumes every block and keeps free directory slots.
    full = bytearray(128 * 128)
    full[-128:-120] = b"FULL-127"
    size = (g.dsm + 1 - g.directory_blocks - 1 - len(full) // g.block_bytes) * g.block_bytes
    for name, payload in (("BTFULL.DAT", bytes(full)), ("BTREL.DAT", bytes(128)),
                          ("BTFILL.DAT", bytes(size))):
        tables.put(disks / D_DISK, name, payload)
        if tables.readback(disks / D_DISK, name) != payload:
            raise AssertionError(f"wrong D:{name}")
    if tables.readback(disks / B_DISK, "DISKTEST.COM") != disk or tables.readback(disks / B_DISK, "BTRO.DAT") != bt:
        raise AssertionError("wrong B0 fixture")
    return rand


BANNER = (b"\r\nFILETEST\r\nSTATUS: P=Pass F=Fail -=Not-run O=Observed\r\n"
          b"CLASS:  R=Required N=Not-guaranteed S=Out-of-scope\r\nITEM  S  C  OBSERVED\r\n"
          b"----  -  -  " + b"-" * 58 + b"\r\n")
COMMANDS = {**{k: "RANDTEST /" + k for k in FILES}, **{k: "DISKTEST /" + k for k in DRIVES}}


def script(control=None):
    result = ccp.START + "line B: B\n"
    if control:
        return result + f"line {{{COMMANDS[control]}}} B\n" + ccp.STOP
    for card, command in COMMANDS.items():
        if card in DRIVES:
            result += (f'send -s -- "{command}\\r"\nexpect -exact {{{ASK.decode()}}}\n'
                       'send -- D\nexpect -exact [format {B0>  %cB0> } 13]\n')
        else:
            result += f"line {{{command}}} B\n"
        disk = B_DISK if card in FILES else D_DISK
        result += f"file copy disks/{disk} {card}.dsk\nline {{DIR BTRO.DAT}} B\n"
    return result + ccp.STOP


def check_terminal(data, control=None):
    lines = [("A", b"B:")]
    expected = [b"\r"]
    for card, command in COMMANDS.items():
        if control and card != control:
            continue
        lines.append(("B", command.encode()))
        if control:
            # An intentionally writable BTRO must fail this read-only test.
            expected.append(BANNER + card.encode() + b"  F  R  Prereq/Open=00; random-I/O=00\r\n"
                            b"\r\nSummary: 0 pass, 1 fail, 0 error\r\n"
                            b"Details: RANDTEST /NNNN:REPORT    Help: RANDTEST /HELP\r\n\r")
            continue
        if card in FILES:
            expected.append(BANNER + b"\r\nFile R/O\r\n\r")
        else:
            action = DRIVES[card][1] + " on protected scratch disk"
            outcome = ", then a usable CCP prompt"
            if card == "0384":
                action = "mutation after protecting scratch disk"
                outcome = " before any disk change"
            expected.append(b"\r\nThis test requires a prepared scratch disk.\r\n"
                            b"To prepare one, quit now, then run SCRATCH /DISK.\r\n" + ASK +
                            f"D\r\n{card}: requesting {action}.\r\n"
                            f"EXPECTED: BDOS R/O rejection{outcome}.\r\n\r\nDisk R/O\r\n\r".encode())
        lines.append(("B", b"DIR BTRO.DAT"))
        expected.append(b"\r\nB0: BTRO     DAT\r\n\r")
    lines.extend([("B", b"A:"), ("A", b"BYE /Y")])
    if [frame[3] for frame in ccp.terminal_frames(data, lines)] != expected + [b"\r"]:
        raise AssertionError("unexpected write result or CCP recovery")


def snapshots(work, initial):
    hashes = {card: sha(work / (card + ".dsk")) for card in COMMANDS}
    if any(value != initial[B_DISK if card in FILES else D_DISK] for card, value in hashes.items()):
        raise AssertionError("media changed before CCP recovery")
    return hashes


def check_trace(path, g):
    expected = []
    restart = [f"restart {(g.dsm + 8) // 8}", "warm"]
    for fn in FILES.values():
        record = "00" if fn == 21 else "000000"
        expected.extend(["open " + b"\0BTRO    DAT".hex().upper(),
                         f"op {fn} 1 0 " + b"\0BTRO    \xc4AT".hex().upper() + f" {record} E7", *restart])
    for fn, _, name in DRIVES.values():
        fcb = (b"\x04" + name).hex().upper()
        suffix = ""
        if fn in (21, 34):
            expected.append("open " + fcb)
            suffix = " 00 00" if fn == 21 else " 000000 00"
        if fn == 23:
            suffix = " " + b"\x04BTREN   DAT".hex().upper()
        expected.extend(["protect 3 0", f"op {fn} 3 8 {fcb}{suffix}", *restart])
    if path.read_text().splitlines() != expected:
        raise AssertionError("wrong protection, FCB, write payload or restart")
    return sha(path)


def writable(image, simulator, base, work, inputs, card, protected):
    def setup(g, disks):
        program = prepare(g, disks, inputs)
        media = bytearray((disks / B_DISK).read_bytes())
        pos = resident.offset(g, 0)
        if media[pos:pos+12] != b"\0BTRO    \xc4AT":
            raise AssertionError("expected read-only BTRO in slot zero")
        media[pos+9] &= 0x7f
        (disks / B_DISK).write_bytes(media)
        return program

    g, _, report = tables.session(image, simulator, work, base, "RANDTEST", setup,
                                  {B_DISK}, script(card), install_drive="b")
    check_terminal((work / "transcript.bin").read_bytes(), card)
    expected = bytearray((protected / B_DISK).read_bytes())
    expected[resident.offset(g, 0)+9] &= 0x7f
    if report["initial"] != {**returning.disks_at(protected), B_DISK: tables.digest(expected)}:
        raise AssertionError("writable control must differ only in the read-only bit")
    pos = resident.offset(g, g.directory_blocks * g.block_bytes // 128)
    payload = b"\xe7" * 128
    if expected[pos:pos+128] != inputs[2] or inputs[2] == payload:
        raise AssertionError("unexpected original record")
    expected[pos:pos+128] = payload
    disk = work / "disks" / B_DISK
    if disk.read_bytes() != expected or tables.readback(disk, "BTRO.DAT") != payload:
        raise AssertionError("writable control did not replace just the intended record")
    return report


def run(image, simulator, traced, base, work, inputs):
    reports = {}
    for variant, binary in (("stock", simulator), ("observed", traced)):
        dest = work / variant
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "RANDTEST", lambda g, d: prepare(g, d, inputs), set(),
                                      script(), install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes())
        report["snapshots"] = snapshots(dest, report["initial"])
        reports[variant] = report
    stock, observed = reports["stock"], reports["observed"]
    for key in ("initial", "final", "stack_free", "program_sha256", "snapshots"):
        if stock[key] != observed[key]:
            raise AssertionError(f"observer changed {key}")
    observed["trace_sha256"] = check_trace(work / "observed/protection.trace", g)
    protected = work / "stock/disks"
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(protected, disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("mismatched RAM controls")
    reports["ram"] = lookup.run_ram(simulator, ram, script(), check_terminal)
    reports["ram"]["snapshots"] = snapshots(ram, stock["initial"])
    reports["writable"] = {k: writable(image, simulator, dict(base, simulator_sha256=sha(simulator)),
                                        work / k, inputs, k, protected) for k in FILES}
    return reports


def addresses(image, layout):
    result = {key: layout[key] for key in ("COM_JUMP", "WARM_VECTOR", "DRIVE", "DMA")}
    refs = json.loads((image / "rom/rom-references.json").read_text())["references"]
    for name in ("UB_RDONLY", "UB_ALVP", "UB_DSM"):
        result[name], = {r["new_target"] for r in refs if f"({name})" in r["source"].split(";")[0]}
    return result


def reproduce(suite, prior, history):
    previous = json.loads(fields.RECORD.read_text())
    if prior["baseline_sha256"] != sha(fields.RECORD):
        raise ValueError("unexpected predecessor")
    history.mkdir()
    fields.reproduce(suite, previous, history)
    for key in ("default", "combined"):
        check = fields.extend(history, previous["default"] if key == "default" else previous, key)
        expected = prior["default"] if key == "default" else prior
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} IOBYTE ledger")


FILE_CARDS = {k: "RANDTEST/" + k for k in FILES}
DISK_CARDS = {k: "DISKTEST/" + k for k in DRIVES}


def extend(output, prior, key):
    middle = output / ("files-" + key)
    dest = output / "default" if key == "default" else output
    history = output / "previous"
    if key == "default":
        history /= "default"
    check = character.extend(history / "cards.tsv", prior, middle, FILE_CARDS,
                             owner="RANDTEST.COM", previous="-")
    return character.extend(middle / "cards.tsv", check, dest, DISK_CARDS,
                            owner="DISKTEST.COM", previous="-")


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    if (set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected protection campaign inputs")
    programs = {path: returning.pinned(suite, path) for path in INPUTS}
    inputs = [(suite / path).read_bytes() for path in INPUTS]
    if [tables.digest(data) for data in inputs] != list(programs.values()):
        raise ValueError("suite input changed")
    output.mkdir(parents=True)
    reproduce(suite, prior, output / "previous")
    layout = addresses(images["332-focused"], prior["layout"])
    bases = {}
    for label, image in images.items():
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"] or addresses(image, prior["layout"]) != layout):
            raise ValueError(f"unexpected {label} media or addresses")
        bases[label] = base
    traced = lookup.observer(simulator, output, layout, source=HEADER, callback="observe_protection")

    def exercise(label):
        result = run(images[label], simulator, traced, bases[label], output / label, inputs)
        print(label, "stock ROM, observed ROM, paired RAM and writable controls PASS", flush=True)
        return label, dict(bases[label], protection=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    default = extend(output, prior["default"], "default")
    combined = extend(output, prior, "combined")
    record = dict(scope=prior["scope"], default=default, **combined, controlled={**FILE_CARDS, **DISK_CARDS},
                  withheld=prior["withheld"], baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  layout=prior["layout"], observer_layout=layout, observer_sha256=sha(traced),
                  header_sha256=sha(HEADER), runner_sha256=sha(Path(__file__)), programs=programs,
                  script_sha256=tables.digest(script().encode()),
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (ccp, character, exits, fields, lookup, resident, retry, returning, tables)},
                  runs=runs)
    (output / "rom-protection.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
