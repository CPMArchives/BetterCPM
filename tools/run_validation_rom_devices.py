#!/usr/bin/env python3
"""Compare BIOS and BDOS on private cpmsim disks and character devices."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_resident as resident
import run_validation_rom_restart as restart
import run_validation_rom_retry as retry
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from run_validation_returning import sha

RECORD = restart.RECORD.with_name("rom-restart.json")
HEADER = Path(__file__).with_name("cpmsim_devices_trace.h")
DISK = tables.FIXTURES / "rom-raw-disk.mac"
PORTS = tables.FIXTURES / "rom-devices.mac"
IOCHECK = tables.FIXTURES / "rom-iobyte.mac"
CARDS = {"0600": "raw_disk", "0606": "character_layers", "0607": "device_paths", "0612": "stat"}
DISK_SCRIPT = (retry.SCRIPT.replace("FAULT", "RAWIO").replace("@MODE@", "R")
               .replace("@KEY@", r"\003").replace("READY", "RESTORED"))
PORT_SCRIPT = ccp.START + r'''line B: B
if {@PRIVATE@} {
    foreach pipe {reader.fifo punch.fifo} {
        if {[file type $pipe] ne "fifo"} {exit 1}
    }
    set reader [open reader.fifo wb]
    puts -nonewline $reader Rr
    close $reader
    send -s -- "D:PORTS I\r"
} else {
    send -s -- "D:PORTS\r"
}
expect -exact {<INPUT>}
if {@PRIVATE@} {send -- Cc} else {send -- RrCc}
expect -exact {<DONE>}
expect -exact [format {B0>  %cB0> } 13]
''' + ccp.STOP


# Explicit IOBYTE expectations keep the four fields independent of STAT's display.
ASSIGNMENTS = (
    ("CON", "TTY", 0x94), ("RDR", "TTY", 0x90), ("PUN", "TTY", 0x80), ("LST", "CRT", 0x40),
    ("CON", "BOGUS", 0x40), ("RDR", "BOGUS", 0x40), ("PUN", "BOGUS", 0x40), ("LST", "BOGUS", 0x40),
    ("LST", "LPT", 0x80), ("PUN", "PTP", 0x90), ("RDR", "PTR", 0x94), ("CON", "CRT", 0x95),
)


def stat_steps():
    devices = {"CON": "CRT", "RDR": "PTR", "PUN": "PTP", "LST": "LPT"}
    yield b"D:IOCHECK", b"95\r\n\r"
    for name, value, expected in (("", "", 0x95), *ASSIGNMENTS):
        check = f"{expected:02X}\r\n\r".encode()
        if name:
            if value == "BOGUS":
                output = b"\r\nInvalid Assignment\r\n\r"
            else:
                devices[name] = value
                output = f"\r\n{name}: is {value}:\r".encode()
            yield f"STAT {name}:={value}:".encode(), output
            yield b"D:IOCHECK", check
        display = "".join(f"\r\n{k}: is {v}:" for k, v in devices.items())
        yield b"STAT DEV:", display.encode() + b"\r"
        yield b"D:IOCHECK", check


STAT_LINES = [("A", cmd) for cmd, _ in stat_steps()] + [("A", b"BYE /Y")]


def location(g):
    track, record = divmod(g.directory_blocks * (g.block_bytes // 128), g.spt)
    return track + g.off, record


def prepare(g, disks):
    payload = bytes(range(128))
    resident.put(disks, "C", 0, "ONE.DAT", payload, "r")
    track, record = location(g)
    pos = track * g.raw_track_bytes + g.raw_record_map()[record] * 128
    if (disks / "drivec.dsk").read_bytes()[pos:pos+128] != payload:
        raise ValueError("expected ONE.DAT in first data block")
    return DISK.read_text().replace("@TRACK@", str(track)).replace("@RECORD@", str(record))


def observer(simulator, output, fields):
    header = "".join(f"#define {k} {v}\n" for k, v in fields.items())
    return transfers.observer(simulator, output / "observer",
                              header + transfers.HEADER.read_text() + HEADER.read_text(),
                              "observe_devices", private_reader=True, private_punch=True,
                              controller=retry.CONTROLLER)


def check_terminal(data, case):
    if case == "stat":
        actual = [(cmd, out) for _, _, cmd, out in ccp.terminal_frames(data, STAT_LINES)]
        if actual != list(stat_steps()):
            raise AssertionError(f"unexpected STAT results {actual!r}")
        return
    if case == "disk":
        commands = [b"D:RAWIO R", b"D:RAWIO V"]
        expected = [b"RESTORED\r\nYRAW 05\r\n\r\nBad Sector\r\n\r", b"VERIFY OK\r\n\r"]
    else:
        commands = [b"D:PORTS I" if case == "private" else b"D:PORTS"]
        punch = b"" if case == "private" else b"Pp"
        expected = [b"<INPUT>c\rA\t       " + punch + b"<DONE>\r\n\r"]
    lines = [("A", b"B:"), *(("B", cmd) for cmd in commands), ("B", b"A:"), ("A", b"BYE /Y")]
    actual = [row[3] for row in ccp.terminal_frames(data, lines)]
    if actual != [b"\r", *expected, b"\r"]:
        raise AssertionError(f"unexpected {case} dialogue {actual!r}")


def endpoints(work, case):
    expected = {} if case in ("disk", "stat") else {"printer.txt": b"Ll"}
    if case == "private":
        expected["auxiliaryout.txt"] = b"Pp"
    result = {key: (work / key).read_bytes() for key in ("printer.txt", "auxiliaryout.txt")
              if (work / key).exists()}
    if result != expected:
        raise AssertionError(f"wrong {case} device output {result!r}")
    return {key: value.hex() for key, value in result.items()}


def check_disk(work, g):
    track, record = location(g)
    log = work / "bios.trace"
    calls = [tuple(int(v, 16) for v in line.split()) for line in log.read_text().splitlines()]
    # After Ctrl-C the marker persists until RAWIO V starts. Only recovery
    # reads outside C are permitted beyond the failing BDOS read.
    expected = []
    dma = 0x4001
    for phase in range(1, 8):
        direct = phase in (1, 2, 4, 6)
        if phase != 2:
            target = 0x4101 if direct else 0x4001
            expected.append((phase, 36, target, 2, track, record, dma))
            dma = target
        write = phase in (2, 4)
        expected.append((phase, 42 if write else 39, 0 if write else dma, 2, track, record, dma,
                         5 if phase >= 6 else 0))
    for row, want in zip(calls, expected):
        # A is unspecified on return from SETDMA.
        if len(row) != 8 or row[:len(want)] != want:
            raise AssertionError(f"wrong BIOS call {row}, expected {want}")
    remaining = calls[len(expected):]
    if not remaining or any(len(row) != 8 or row[0] != 7 or row[3] == 2 or row[1] not in (36, 39)
                            or (row[1] == 39 and row[7] != 0) for row in remaining):
        raise AssertionError("missing or unexpected recovery calls")
    commands = [(1, 0, [0]), (2, 0, [0]), (2, 1, [0]), (3, 0, [0]),
                (4, 0, [0]), (4, 1, [0]), (5, 0, [0]), (6, 0, [5] * 11), (7, 0, [5] * 11)]
    return dict(bios_sha256=sha(log), track=track, record=record, direct_status=5, bdos_status=5,
                **retry.controller(work, g, track, record, commands))


def check_ports(work, private):
    path = work / "devices.trace"
    route, aux = (0x95, 5) if private else (0x81, 1)
    events = []
    for line in path.read_text().splitlines():
        name, *values = line.split()
        if name == "bdos":
            fn, e = map(int, values)
            events.append((name, fn, None if fn in (1, 3) else e))
            continue
        vector, io, c, a, port, byte = map(int, values)
        if name != "bios" or io != route:
            raise AssertionError(f"unexpected character event {line}")
        # Compare the delivered A for input, caller C for output and
        # the actual port data in both directions.
        if vector == 6:
            if (a, port, byte) != (0, -1, -1):
                raise AssertionError("unexpected console readiness")
        elif (a if vector in (9, 21) else c) != byte:
            raise AssertionError(f"wrong device byte {line}")
        events.append((vector, port, byte))
    poll = (6, -1, -1)
    expected = [(21, aux, 82), ("bdos", 3, None), (21, aux, 114),
                (9, 1, 67), ("bdos", 1, None), (9, 1, 99), poll, (12, 1, 99),
                ("bdos", 2, 13), poll, (12, 1, 13), ("bdos", 2, 65), poll, (12, 1, 65),
                (12, 1, 9), ("bdos", 2, 9), *([poll, (12, 1, 32)] * 7),
                (18, aux, 80), ("bdos", 4, 112), (18, aux, 112),
                (15, 3, 76), ("bdos", 5, 108), (15, 3, 108)]
    if events != expected:
        raise AssertionError(f"unexpected character paths {events!r}")
    return dict(trace_sha256=sha(path), events=len(events), iobyte=f"{route:02X}", auxiliary_port=aux)


def run(image, simulator, traced, work, base, case):
    private = case == "private"
    if case == "disk":
        command, script, setup = "RAWIO", DISK_SCRIPT, prepare
    elif case == "stat":
        command, script = "IOCHECK", exits.script(STAT_LINES)
        def setup(g, disks):
            return IOCHECK.read_text()
    else:
        command, script = "PORTS", PORT_SCRIPT.replace("@PRIVATE@", str(int(private)))
        def setup(g, disks):
            return PORTS.read_text()
    reports = {}
    # Never feed the shared cpmsim FIFOs. Only the observed binary and
    # its matching private cpmrecv have per-session auxiliary paths.
    for variant, binary in (("stock", simulator), ("observed", traced)):
        if private and variant == "stock":
            continue
        dest = work / variant
        g, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      command, setup, set(), script)
        check_terminal((dest / "transcript.bin").read_bytes(), case)
        report["output_hex"] = endpoints(dest, case)
        reports[variant] = report
    watched = reports["observed"]
    if case == "disk":
        trace = check_disk(work / "observed", g)
    elif case == "stat":
        trace = dict(iobytes=[out[:2].decode() for cmd, out in stat_steps() if cmd == b"D:IOCHECK"])
    else:
        trace = check_ports(work / "observed", private)
    if private:
        return dict(watched, **trace)
    stock = reports["stock"]
    for key in ("initial", "final", "stack_free", "program_sha256", "output_hex"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "stock/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", disks / "drivea.dsk")
    if returning.disks_at(disks) != {**stock["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}:
        raise ValueError("RAM media mismatch")
    control = lookup.run_ram(simulator, ram, script, lambda data: check_terminal(data, case))
    control["output_hex"] = endpoints(ram, case)
    return dict(stock, **trace, ram=control, observed_transcript_sha256=watched["transcript_sha256"])


def ledger(catalog, history, prior, output):
    inherited = prior["controlled_phases"]
    if CARDS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **CARDS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, entry_cards=CARDS, extra_owners=owners)
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    previous = json.loads(restart.RECORD.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (prior["baseline_sha256"] != sha(restart.RECORD) or set(images) != set(prior["runs"])
            or prior["suite_revision"] != returning.SUITE or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected restart campaign inputs")
    output.mkdir(parents=True)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = restart.ledger(catalog, history, baseline, output / "previous" / key)
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} baseline")
    bases = {}
    fields = None
    for label, image in images.items():
        manifest, _ = returning.verified_boot(image)
        base = retry.inputs(image, simulator)
        ref = prior["runs"][label]
        bios, state = transfers.addresses(image)
        layout = dict(BIOS_ENTRY=bios, DISK_STATE=state)
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"]["drivea.dsk"] != ref["ram"]["disks"]["drivea.dsk"]
                or bios != prior["layout"]["BIOS_ENTRY"] or (fields and fields != layout)
                or sha(image / "rom/rom-ccp.rlm") != manifest["ccp_sha256"]):
            raise ValueError(f"{label}: unexpected media, CCP or BIOS layout")
        bases[label] = base
        fields = layout
    traced = observer(simulator, output, fields)
    for variant, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{variant}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)
    runs = {}
    for label, image in images.items():
        group = dict(bases[label])
        for case in ("disk", "tty", "private", "stat"):
            group[case] = run(image, simulator, traced, output / label / case, bases[label], case)
            print(label, case, "PASS")
        if any(group["tty"][k] != group["private"][k] for k in ("program_sha256", "initial", "final")):
            raise AssertionError("different media or probe for auxiliary comparison")
        runs[label] = group
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Cumulative ledger. Default PATH for devices. Private FIFO case only on "
                        "observed protected ROM. Combined includes earlier PATH $$ for 0493 and 0494.",
                  default=default, **combined, baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], controlled=CARDS, withheld=prior["withheld"],
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced), layout=fields,
                  receiver_sha256=sha(traced.parent / "srctools/cpmrecv"),
                  sources={p.name: sha(p) for p in (HEADER, transfers.HEADER, retry.CONTROLLER, DISK, PORTS, IOCHECK)},
                  runner_sha256=sha(Path(__file__)), helpers={m.__name__: sha(Path(m.__file__)) for m in
                  (ccp, lookup, exits, resident, restart, retry, tables, returning, transfers)}, runs=runs)
    (output / "rom-devices.json").write_text(json.dumps(result, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
