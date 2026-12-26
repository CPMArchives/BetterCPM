#!/usr/bin/env python3
"""Verify the DRI SUBMIT stream and reproduce the stock XSUB gateway mismatch."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_devices as devices
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_resident as resident
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
from run_validation_returning import sha

RECORD = devices.RECORD.with_name("rom-devices.json")
HEADER = Path(__file__).with_name("cpmsim_submit_trace.h")
CARDS = {"0620": "submitted_stream"}
BLOCKER = "DRI XSUB rejects the D501h gateway at 015Dh before testing the resident signature"
INV = "investigations/042 - CP-M 2.2 Common Software Compatibility Assumptions/"
QUEUE = b"$$$     SUB"
CACHE = b"$$RSX00 RSC"
A_DISK = "drivea.dsk"


def sources(suite, development, output):
    files = {}
    for name in ("SUBMIT.COM", "XSUB.COM", "IN42.COM"):
        path = INV + ("probes/" if name == "IN42.COM" else "reference/software/") + name
        returning.pinned(suite, path)
        files[name] = (suite / path).read_bytes()
    # LD A,(0006h) / CP 06h / JP NZ,0179h. Bind the trace to the exact
    # test and the message routine in the pinned COM.
    code = files["XSUB.COM"]
    if (code[0x58:0x60] != bytes.fromhex("3a0600fe06c27901")
            or code[0x1f:0x34] != b"Xsub Already Present$"):
        raise ValueError("unexpected XSUB entry code")
    for name in ("XSUB.COM", "BATCHIO.RSX"):
        target = output / ("native-" + name)
        subprocess.run(["cpmcp", "-T", "raw", "-f", "bettercpm-default", "rom-disks/drivea.dsk",
                        "0:" + name, str(target)], check=True, cwd=development)
        files[target.name] = target.read_bytes()
    if files["XSUB.COM"] == files["native-XSUB.COM"]:
        raise ValueError("native and original utilities must be distinct")
    return files


def commands(case):
    middle = ["B:LAST42 MIDDLE"] if case == "submit" else ["B:XSUB", "B:IN42", "BATCH42"]
    return ["B:LAST42 FIRST", *middle, "B:LAST42 FINAL"]


def prepare(disks, case, files):
    disk = disks / "driveb.dsk"
    script = ("\r\n".join(commands(case)) + "\r\n").encode().ljust(128, b"\x1a")
    payloads = {"SUBMIT.COM": files["SUBMIT.COM"], "RUN42.SUB": script}
    if case != "submit":
        payloads["IN42.COM"] = files["IN42.COM"]
        payloads["XSUB.COM"] = files["XSUB.COM" if case == "dri" else "native-XSUB.COM"]
    if case == "native":
        payloads["BATCHIO.RSX"] = files["native-BATCHIO.RSX"]
    for name, data in payloads.items():
        tables.put(disk, name, data)
        if tables.readback(disk, name) != data:
            raise AssertionError(f"incorrect B0:{name}")
    return ccp.MARKER.read_text().replace("@ID@", "LAST42")


def script(case):
    result = ccp.START + r'''send -s -- "B:SUBMIT B:RUN42\r"
'''
    if case == "dri":
        # Send a distinct sentinel only after observing the wrong diagnosis
        # and a blocked consumer. Never feed input to the positive control.
        result += r'''expect -exact "Xsub Already Present\r\nA0> B:IN42\r\n"
expect_before
set saved_timeout $timeout
set timeout 1
expect {
    -re {.+} {exit 1}
    eof {exit 1}
    timeout {}
}
set timeout $saved_timeout
expect_before timeout {exit 1} eof {exit 1}
send -- "MANUAL\r"
'''
    result += 'expect -exact [format {A0>  %cA0> } 13]\nline {DIR $$$.SUB} A\n'
    if case == "native":
        result += "line {RSX UNLOAD BATCHIO} A\n"
    return result + "line {B:LAST42 CONSOLE} A\n" + ccp.STOP.removeprefix("line A: A\n")


def check_terminal(data, case):
    def marker(tag):
        return f"\r\nA0> B:LAST42 {tag}\r\nMARK LAST42 DU B/00 TAIL[ {tag}]\r\n".encode()

    stream = marker("FIRST")
    if case == "submit":
        stream += marker("MIDDLE") + marker("FINAL")
    elif case == "native":
        stream += (b"\r\nA0> B:XSUB\r\n\r\n(xsub active)\r\nA0> B:IN42\r\n"
                   b"BATCH42\r\nIN42 count=07 data=BATCH42\r\n") + marker("FINAL")
    else:
        stream += (b"\r\nA0> B:XSUB\r\nXsub Already Present\r\nA0> B:IN42\r\n"
                   b"MANUAL\rIN42 count=06 data=MANUAL\r\n\r\nA0> BATCH42\r\n\n?")
    rows = [(b"B:SUBMIT B:RUN42", stream + b"\r"), (b"DIR $$$.SUB", b"\r\nNO FILE\r\n\r")]
    if case == "native":
        rows.append((b"RSX UNLOAD BATCHIO", b"\r"))
    rows.append((b"B:LAST42 CONSOLE", b"MARK LAST42 DU B/00 TAIL[ CONSOLE]\r\n\r"))
    lines = [("A", cmd) for cmd, _ in rows] + [("A", b"BYE /Y")]
    actual = [(cmd, out) for _, _, cmd, out in ccp.terminal_frames(data, lines)]
    if actual != rows:
        raise AssertionError(f"{case} terminal mismatch {actual!r}")


def check_media(g, original, disk, case):
    # Allow changes only in previously free slots and previously unallocated
    # records of the deleted submission and (native only) its retired RSX cache.
    before, after = original.read_bytes(), disk.read_bytes()
    restored = bytearray(after)
    width = 1 if g.dsm < 256 else 2
    used = set(range(g.directory_blocks))
    deleted = {}
    for slot in range(g.drm + 1):
        p = resident.offset(g, slot // 4) + (slot % 4) * 32
        old, new = before[p:p+32], after[p:p+32]
        if old[0] != 0xe5:
            if old[1:12] == QUEUE or old != new:
                raise AssertionError(f"unexpected live directory entry at {slot}")
            used.update(int.from_bytes(old[i:i+width], "little") for i in range(16, 32, width))
        elif old != new:
            name = new[1:12]
            if new[0] != 0xe5 or name in deleted:
                raise AssertionError("new live file or duplicate scratch extent")
            deleted[name] = int.from_bytes(new[16:16+width], "little")
            restored[p:p+32] = old
    if set(deleted) != ({QUEUE, CACHE} if case == "native" else {QUEUE}):
        raise AssertionError(f"unexpected scratch files {deleted}")
    records = []
    for name, block in deleted.items():
        if block > g.dsm or block in used:
            raise AssertionError("scratch allocation collision")
        used.add(block)
        count = len(commands(case)) if name == QUEUE else 10
        for i in range(count):
            p = resident.offset(g, block * (g.block_bytes // 128) + i)
            if name == QUEUE:
                records.append(after[p+1:p+1+after[p]].decode("ascii"))
            restored[p:p+128] = before[p:p+128]
    if restored != before or records != commands(case)[::-1]:
        raise AssertionError(f"wrong counted records or unrelated media change {records}")
    return dict(queue_block=deleted[QUEUE], cache_block=deleted.get(CACHE), reverse_records=records)


def check_trace(work, fields, files, case):
    path = work / "submit.trace"
    warm = f"{fields['WARM_VECTOR']:04X}"
    gate = "D501"
    expected = []

    def entry(code):
        expected.append(f"entry {warm} {gate} {code[:16].hex().upper()}")

    def restart():
        expected.append(f"warm {warm} {gate}")

    marker = (work / "LAST42.COM").read_bytes()
    entry(files["SUBMIT.COM"])
    restart()
    entry(marker)
    restart()
    if case == "submit":
        entry(marker)
        restart()
    else:
        if case == "native":
            entry(files["native-XSUB.COM"])
            gate = "CE01"
            data = b"BATCH42"
        else:
            entry(files["XSUB.COM"])
            expected.extend(f"test {pc} 01 D501" for pc in ("015B", "015D", "0179"))
            data = b"MANUAL"
        restart()
        entry(files["IN42.COM"])
        expected.extend([f"input {warm} {gate} 20", f"returned {len(data)} {data.hex().upper()}"])
        restart()
    if case != "dri":
        entry(marker)
        restart()
    if case == "native":
        entry(tables.readback(work / "disks" / A_DISK, "RSX.COM"))
        gate = "D501"
        restart()
    entry(marker)
    restart()
    entry(tables.readback(work / "disks" / A_DISK, "BYE.COM"))
    actual = path.read_text().splitlines()
    if expected != actual:
        raise AssertionError(f"{case} trace mismatch {actual!r}")
    return dict(trace_sha256=sha(path), trace=actual)


def run(image, simulator, traced, work, base, fields, files, case):
    reports = []
    test = script(case)
    for label, binary in (("stock", simulator), ("observed", traced)):
        dest = work / label
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "LAST42", lambda g, disks: prepare(disks, case, files),
                                      {A_DISK}, test, install_drive="b")
        check_terminal((dest / "transcript.bin").read_bytes(), case)
        report["media"] = check_media(g, image / "rom-disks" / A_DISK, dest / "disks" / A_DISK, case)
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "program_sha256", "stack_free", "media"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    evidence = check_trace(work / "observed", fields, files, case)
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    original = image / "disks" / A_DISK
    shutil.copyfile(original, disks / A_DISK)
    if returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise ValueError("RAM media mismatch")
    writes = {}

    def verify(data):
        check_terminal(data, case)
        check_media(g, original, disks / A_DISK, case)
        writes[A_DISK] = sha(disks / A_DISK)

    control = lookup.run_ram(simulator, ram, test, verify, expected_writes=writes)
    control["final"] = returning.disks_at(disks)
    return dict(stock, **evidence, ram=control, observed_transcript_sha256=watched["transcript_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, ccp_cards=CARDS, extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, listing, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(devices.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(devices.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected device campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = devices.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    if sha(listing) != previous["listing_sha256"]:
        raise ValueError("unexpected CCP listing")
    layout = json.loads(RECORD.with_name("rom-ccp-exit.json").read_text())["layout"]
    bases = {}
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        fields = lookup.layout(image, listing)
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"][A_DISK] != ref["ram"]["disks"][A_DISK]
                or any(fields[k] != layout[k] for k in fields)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or observer layout")
        bases[label] = base
    files = sources(suite, images["692-development"], output)
    traced = lookup.observer(simulator, output, fields, source=HEADER, callback="observe_submit")
    runs = {}
    for label, image in images.items():
        group = dict(bases[label])
        for case, outcome in (("submit", "0620 PASS_CONTROLLED"), ("dri", "0621 FAIL reproduced"),
                              ("native", "BATCHIO control PASS")):
            group[case] = run(image, simulator, traced, output / label / case, bases[label], fields, files, case)
            print(label, outcome)
        if group["dri"]["media"]["reverse_records"] != group["native"]["media"]["reverse_records"]:
            raise AssertionError("different XSUB submission records")
        runs[label] = group
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Default PATH. Only DRI SUBMIT gains credit. The runner requires reproduction "
                        "of the DRI XSUB failure and a passing native control. Combined includes earlier "
                        "PATH $$ evidence for 0493 and 0494.", default=default, **combined,
                  baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS,
                  withheld={**prior["withheld"], "0621": BLOCKER},
                  outcomes={"submit": "PASS_CONTROLLED", "dri": "FAIL", "native": "PASS_CONTROL_ONLY"},
                  inputs_sha256={name: tables.digest(content) for name, content in files.items()},
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), layout=fields,
                  marker_sha256=sha(ccp.MARKER), observer_header_sha256=sha(HEADER), listing_sha256=sha(listing),
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, lookup, exits, resident, devices, retry, tables, returning, ccp.transfers)}, runs=runs)
    (output / "rom-submit.json").write_text(json.dumps(result, indent=2) + "\n")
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
