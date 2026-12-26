#!/usr/bin/env python3
"""Exercise logical character devices across every IOBYTE and two DMA selections."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import json
from pathlib import Path
import shutil

import run_validation_rom_devices as devices
import run_validation_rom_layers as layers
import run_validation_rom_readonly as directory
from run_validation_rom_readonly import A_DISK, ccp, character, exits, lookup, retry, returning, sha, tables
from run_validation_rom_devices import transfers

RECORD = directory.RECORD.with_name("rom-readonly.json")
PROBE = tables.FIXTURES / "rom-iofields.mac"
HEADER = Path(__file__).with_name("cpmsim_iofields_trace.h")
CONSOLE = {"0436": "FIELDS/reader", "0438": "FIELDS/queued", "0440": "FIELDS/list",
           "0442": "FIELDS/query", "0444": "FIELDS/encoding"}
BIOS = {"0439": "FIELDS/punch", "0445": "FIELDS/vectors", "0448": "FIELDS/dma"}


def streams():
    # Each logical channel has a different byte. A BAT console uses the
    # selected READER for input and LIST for output.
    tty, ptr, console, punch, printer = [bytearray() for _ in range(5)]
    ptr.extend(b"\x03\x10\x13\tR")
    punch.extend(b"P\t\x10")
    printer.extend(b"L\t\x10")
    console.extend(b"<QUEUE>!\r\nA       Z<ROUTES>")
    for io in range(256):
        con, rdr, pun, lst = [(io >> shift) & 3 for shift in (0, 2, 4, 6)]
        if rdr == 0:
            tty.extend(b"T")
        if rdr == 1:
            ptr.extend(b"r")
        if con < 2 or (con == 2 and rdr == 0):
            tty.extend(b"C")
        if con == 2 and rdr == 1:
            ptr.extend(b"c")
        if pun < 2:
            (console, punch)[pun].extend(b"P")
        if lst < 3:
            (console, console, printer)[lst].extend(b"L")
        if con < 2 or (con == 2 and lst < 2):
            console.extend(b"O")
        if con == 2 and lst == 2:
            printer.extend(b"O")
    return tuple(bytes(data) for data in (tty, ptr, console, punch, printer))


TTY, PTR, OUTPUT, PUNCH, PRINTER = streams()
SCRIPT = transfers.disk_trace_start(ccp.START) + r'''
foreach pipe {reader.fifo punch.fifo} {
    if {[file type $pipe] ne "fifo"} {exit 1}
}
set reader [open reader.fifo wb]
fconfigure $reader -translation binary -encoding binary
puts -nonewline $reader [binary format H* @READER@]
close $reader
send -s -- "D:FIELDS\r"
for {set i 0} {$i < 2} {incr i} {
    expect -exact {<QUEUE>}
    send -- Q
    expect -exact {<ROUTES>}
    send -- {@TTY@}
}
expect -exact {<DONE>}
expect -exact [format {A0>  %cA0> } 13]
'''.replace("@READER@", (PTR * 2).hex()).replace("@TTY@", TTY.decode()) + ccp.STOP.removeprefix("line A: A\n")


def build(simulator, output, fields, traced):
    if traced:
        header = "".join(f"#define {k} {v}\n" for k, v in fields.items())
        header += transfers.HEADER.read_text() + devices.HEADER.read_text() + HEADER.read_text()
    else:
        header = "static void observe_iofields(void) {}\n"
    return transfers.observer(simulator, output / ("observer" if traced else "private"), header,
                              "observe_iofields", private_reader=True, private_punch=True,
                              memory_observer="check_io_memory" if traced else None)


def expected_trace():
    # BIOS vector, IOBYTE, relevant C or A, physical port, raw byte.
    # Ignore unspecified registers, including E on Function 3 and 7.
    events, calls = [], []

    def bdos(fn, arg=0, result=0, pending=0):
        calls.append((dma, pending, io, fn, arg, result))
        events.append(("bdos", fn, arg))

    def bios(vector, byte, port):
        events.append(("bios", vector, io, byte, port, byte if port >= 0 else -1))

    for dma in (0x80, 0x4000):
        io = 0x95
        for key in (3, 16, 19, 9, 82):
            bdos(3, result=key, pending=81)
            bios(21, key, 5)
        for fn, vector, port, graphic in [(4, 18, 5, 80), (5, 15, 3, 76)]:
            for out in (graphic, 9, 16):
                bdos(fn, out)
                bios(vector, out, port)
        for value in range(256):
            bdos(8, value)
            io = value
            bdos(7, result=io)
            reader = (io & 0x0c) >> 2
            punch = (io & 0x30) >> 4
            printer = io >> 6
            console = io & 3
            rdr_port = (1, 5, -1, -1)[reader]
            lst_port = (1, 1, 3, -1)[printer]
            byte = (84, 114, 26, 26)[reader]
            bdos(3, result=byte)
            bios(21, byte, rdr_port)
            bdos(4, 80)
            bios(18, 80, (1, 5, -1, -1)[punch])
            bdos(5, 76)
            bios(15, 76, lst_port)
            bios(9, (67, 67, (67, 99, 26, 26)[reader], 26)[console], (1, 1, rdr_port, -1)[console])
            bios(12, 79, (1, 1, lst_port, -1)[console])
        bdos(8, 0x95)
    return events, calls


def check_trace(work):
    devices_log = work / "devices.trace"
    fields_log = work / "fields.trace"
    events, calls = [], []
    for line in devices_log.read_text().splitlines():
        kind, *values = line.split()
        if kind == "bdos":
            fn, arg = map(int, values)
            events.append((kind, fn, 0 if fn in (3, 7) else arg))
        else:
            vector, route, c, a, port, raw = map(int, values)
            events.append((kind, vector, route, a if vector in (9, 21) else c, port, raw))
    for line in fields_log.read_text().splitlines():
        dma, pending, route, fn, arg, result = line.split()
        calls.append((int(dma, 16), int(pending, 16), int(route, 16), int(fn), int(arg, 16), int(result, 16)))
    for name, got, expected in zip(("devices", "fields"), (events, calls), expected_trace()):
        if len(got) != len(expected):
            raise AssertionError(f"{name} trace length {len(got)} != {len(expected)}")
        for n, (actual, want) in enumerate(zip(got, expected), 1):
            if actual != want:
                raise AssertionError(f"{name} event {n} was {actual}, expected {want}")
    return dict(bdos_calls=len(calls), bios_calls=len(events)-len(calls),
                devices_sha256=sha(devices_log), fields_sha256=sha(fields_log))


def check_terminal(data):
    commands = [("A", b"D:FIELDS"), ("A", b"BYE /Y")]
    if [row[3] for row in ccp.terminal_frames(data, commands)] != [OUTPUT * 2 + b"<DONE>\r\n\r"]:
        raise AssertionError("wrong console routing, echo, column or program result")


def endpoints(work):
    for file, stream in (("printer.txt", PRINTER), ("auxiliaryout.txt", PUNCH)):
        if (work / file).read_bytes() != stream * 2:
            raise AssertionError(f"unexpected {file} bytes")
    return dict(printer_sha256=sha(work / "printer.txt"), punch_sha256=sha(work / "auxiliaryout.txt"))


def run(image, base, private, traced, work):
    reports = {}
    for variant, binary in (("private", private), ("observed", traced)):
        dest = work / variant
        _, _, report = tables.session(image, binary, dest, dict(base, simulator_sha256=sha(binary)),
                                      "FIELDS", lambda g, disks: PROBE.read_text(), set(), SCRIPT)
        check_terminal((dest / "transcript.bin").read_bytes())
        reports[variant] = dict(report, **endpoints(dest))
    reports["observed"].update(check_trace(work / "observed"))
    control = reports["private"]
    for field in ("initial", "final", "stack_free", "program_sha256", "printer_sha256", "punch_sha256"):
        if control[field] != reports["observed"][field]:
            raise AssertionError(f"observer changed {field}")
    ram = work / "ram"
    disks = ram / "disks"
    shutil.copytree(work / "private/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks" / A_DISK, disks / A_DISK)
    if returning.disks_at(disks) != {**control["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise AssertionError("paired RAM media mismatch")
    result = lookup.run_ram(private, ram, SCRIPT, check_terminal)
    reports["ram"] = dict(result, **endpoints(ram))
    return reports


def prove_watch(traced, source, output):
    # Deliberately access both ends of the two DMA regions in separate
    # short-lived copies. Require the observer's diagnostic AND status.
    env = dict(os.environ, CPMSIM_ROM_START=tables.ROM_START)
    env["PATH"] = str(traced.parent / "srctools") + os.pathsep + env["PATH"]
    controls = {}
    for addr in (0x80, 0xff, 0x4000, 0x407f):
        dest = output / f"guard-{addr:04x}"
        shutil.copytree(source / "disks", dest / "disks")
        for filename in ("diskdefs", "rom-boot.hex"):
            shutil.copyfile(source / filename, dest / filename)
        op = f"LD (0{addr:04X}H),A" if addr & 1 else f"LD A,(0{addr:04X}H)"
        program = f" ORG 100H\n LD HL,0B39DH\n LD (3FFCH),HL\n {op}\n JP 0\n END\n"
        binary = tables.assemble(Path.home() / "bin/z80asm", program, dest / "CHECK.COM", dest / "check.lst", 0x100)
        tables.put(dest / "disks/driveb.dsk", "CHECK.COM", binary)
        script = transfers.disk_trace_start(ccp.START) + r'''expect_before
send -s -- "B:CHECK\r"
expect -exact {Character DMA access @ADDR@}
expect eof
exit [lindex [wait] 3]
'''.replace("@ADDR@", f"{addr:04X}")
        (dest / "guard.exp").write_text(script)
        trial = subprocess.run(["expect", "guard.exp", str(traced)], cwd=dest, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=25)
        (dest / "transcript.bin").write_bytes(trial.stdout)
        if trial.returncode != 86 or f"Character DMA access {addr:04X}".encode() not in trial.stdout:
            raise AssertionError(f"missed {op}")
        controls[op] = dict(status=trial.returncode, transcript_sha256=tables.digest(trial.stdout))
    return controls


def reproduce(suite, prior, output):
    previous = json.loads(directory.RECORD.read_text())
    if prior["baseline_sha256"] != sha(directory.RECORD):
        raise ValueError("unexpected directory baseline")
    history = output / "directory"
    history.mkdir()
    directory.reproduce(suite, previous, history)
    (output / "previous").mkdir()
    for key in ("default", "combined"):
        baseline = previous["default"] if key == "default" else previous
        expected = prior["default"] if key == "default" else prior
        check = character.extend(history / "previous" / key / "cards.tsv", baseline,
                                 output / "previous" / key, directory.CARDS, owner="DIRTEST.COM")
        if any(check[k] != expected[k] for k in check):
            raise ValueError(f"incorrect {key} directory ledger")


def extend(output, prior, key):
    middle = output / ("console-" + key)
    check = character.extend(output / "previous" / key / "cards.tsv", prior, middle, CONSOLE)
    dest = output / "default" if key == "default" else output
    return character.extend(middle / "cards.tsv", check, dest, BIOS, owner="BIOSTEST.COM", previous="-")


def measure(images, simulator, monitor, output):
    """Run the device matrix independently of the campaign's predecessor ledger."""
    fields = None
    bases = {}
    for label, image in images.items():
        layout = layers.addresses(image)
        bios, layout["DISK_STATE"] = transfers.addresses(image)
        if layout["BIOS_ENTRY"] != bios or (fields and fields != layout):
            raise ValueError(f"unexpected {label} device layout")
        fields = layout
        bases[label] = retry.inputs(image, monitor)
    private = build(simulator, output, fields, False)
    traced = build(simulator, output, fields, True)
    for name, binary in (("private", private), ("observed", traced)):
        dest = output / ("guard-" + name)
        dest.mkdir()
        returning.prove_guard_primitives(binary, dest)

    def exercise(label):
        result = run(images[label], bases[label], private, traced, output / label)
        if retry.inputs(images[label], monitor) != bases[label]:
            raise AssertionError(f"device tests changed {label}")
        print(label, "private ROM, observed ROM and paired RAM PASS", flush=True)
        return label, dict(bases[label], fields=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        runs = dict(pool.map(exercise, images))
    for field in ("program_sha256", "fields_sha256", "devices_sha256"):
        if len({run["fields"]["observed"][field] for run in runs.values()}) != 1:
            raise AssertionError(f"inconsistent {field}")
    guards = prove_watch(traced, output / "332-focused/observed", output)
    return dict(observer_layout=fields, private_sha256=sha(private),
                  observer_sha256=sha(traced), runner_sha256=sha(Path(__file__)), script_sha256=tables.digest(SCRIPT.encode()),
                  sources={p.name: sha(p) for p in (HEADER, devices.HEADER, transfers.HEADER, PROBE)},
                  helpers={m.__name__: sha(Path(m.__file__)) for m in
                           (ccp, devices, layers, lookup, retry, returning, tables, transfers, character, directory)},
                  listst_by_selector=[255, 255, 255, 0], dma_guards=guards, dma_addresses=[0x80, 0x4000], iobytes_per_dma=256,
                  streams_per_dma={key: data.hex() for key, data in
                                   (("tty_input", TTY), ("reader_input", PTR), ("console", OUTPUT),
                                    ("punch", PUNCH), ("printer", PRINTER))}, runs=runs)


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    if (set(images) != set(prior["runs"]) or prior["suite_revision"] != returning.SUITE
            or sha(simulator) != prior["simulator_sha256"]
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]):
        raise ValueError("unexpected directory campaign inputs")
    output.mkdir(parents=True)
    reproduce(suite, prior, output)
    measurements = measure(images, simulator, simulator, output)
    for label, base in measurements["runs"].items():
        ref = prior["runs"][label]
        if (any(ref[k] != base[k] for k in ("image_sha256", "hex_sha256", "source_disks"))
                or base["ram"]["disks"] != ref["ram"]["disks"]
                or measurements["observer_layout"]["DMA_ADDR"] != prior["layout"]["DMA"]):
            raise ValueError(f"unexpected {label} media or addresses")
    default = extend(output, prior["default"], "default")
    combined = extend(output, prior, "combined")
    record = dict(scope=prior["scope"], default=default, **combined, controlled={**CONSOLE, **BIOS},
                  withheld=prior["withheld"], baseline_sha256=sha(RECORD), suite_revision=returning.SUITE,
                  suite_ledger_sha256=prior["suite_ledger_sha256"], simulator_sha256=sha(simulator),
                  layout=prior["layout"], **measurements)
    (output / "rom-iofields.json").write_text(json.dumps(record, indent=2) + "\n")
    print(default["required"], combined["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()}, args.simulator.resolve(), args.suite.resolve(),
            args.output.resolve())
