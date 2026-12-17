#!/usr/bin/env python3
"""Exercise protected DMA, logical transfers, physical faults and WRITE types."""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from system_layout import PAIRED_XSUB

import rom_bios_setup as bios
import run_validation_rom as returning
import run_validation_rom_tables as tables
import run_validation_rom_translation as translation
from build_rom_ram_template import RAM_BASE, read_map
from run_validation_returning import sha
from test_z80pack_rom_storage import FIXTURES

HEADER = Path(__file__).with_name("cpmsim_bios_trace.h")
PROBE = FIXTURES / "rom-transfers.mac"
RECORD = tables.BASE.parent / "2026-12-15-cpmsim-rom/rom-translation.json"
CARDS = {"0456": "application_dma,directory_dma", "0457": "faults,recovery",
         "0458": "writes"}


def addresses(image):
    rom = image / "rom"
    refs = json.loads((rom / "rom-references.json").read_text())["references"]
    entry = json.loads((rom / "rom-image.json").read_text())["entries"]["bios_boot"]
    fields = []
    for symbol in ("BIO_DRIVE", "BIO_TRACK", "BIO_SECTOR", "BIO_DMA"):
        targets = {r["new_target"] for r in refs if f"({symbol})" in r["source"]}
        if len(targets) != 1:
            raise ValueError(f"missing or ambiguous {symbol}")
        fields.append(targets.pop())
    if fields != [fields[0] + i for i in (0, 1, 3, 5)]:
        raise ValueError("unexpected BIOS disk state layout")
    return entry, fields[0]


def directory_buffer(image):
    """Check B's DPH + 8 in the boot payload against the declared RAM map."""
    layout = {row["entry"]: int(row["ram_start"], 16) for row in read_map()}
    rom = image / "rom"
    template = (rom / "ram-init.bin").read_bytes()
    payload = (rom / "rom-boot.bin").read_bytes()
    pos = layout["live-disk-tables"] - RAM_BASE + 80 + 8
    directory = int.from_bytes(template[pos:pos+2], "little")
    if payload.count(template) != 1 or directory != layout["directory-buffer"]:
        raise ValueError("directory DMA address differs from the boot template or RAM map")
    return directory


def observer(simulator, work, header, callback, *, private_reader=False, private_punch=False,
             controller=None, memory_observer=None):
    """Rebuild a separate guarded simulator from the qualified source manifest."""
    root = simulator.parents[1]
    record = root.parent / "environment.json"
    env = json.loads(record.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (env["profile"] != "qualification" or env["executables"]["cpmsim/cpmsim"] != sha(simulator)
            or env["patch_set_sha256"] != history["patch_set_sha256"]
            or env["upstream"]["commit"] != history["z80pack"]):
        raise ValueError("expected pinned qualification build")
    work.mkdir()
    for name, expected in env["patched_input_sha256"].items():
        if not name.startswith(("z80core/", "iodevices/", "cpmsim/srcsim/")):
            continue
        if ".." in Path(name).parts or sha(root / name) != expected:
            raise ValueError(f"changed simulator source {name}")
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    if PAIRED_XSUB:
        memory = work / "cpmsim/srcsim/simmem.c"
        source = memory.read_text()
        for old, new in (("0xd624, 0xd644, 0xd644", "0xd629, 0xd649, 0xd649"),
                         ("0xd70b, 0xd733, 0xd733", "0xd710, 0xd738, 0xd738")):
            if source.count(old) != 1:
                raise ValueError("unexpected simulator stack table")
            source = source.replace(old, new)
        memory.write_text(source)
    if memory_observer:
        # Monitor only the private build's emulated CPU and DMA accesses.
        # Leave getmem() inspection by the instruction observer independent.
        mem = work / "cpmsim/srcsim/simmem.h"
        source = mem.read_text()
        for fn in ("memrdr", "memwrt", "dma_read", "dma_write"):
            args = "WORD addr" if fn in ("memrdr", "dma_read") else "WORD addr, BYTE data"
            signature = f"{fn}({args})\n{{"
            if source.count(signature) != 1:
                raise ValueError(f"unexpected memory handler {fn}")
            source = source.replace(signature, signature + f"\n\textern void {memory_observer}(WORD);"
                                    + f"\n\t{memory_observer}(addr);")
        mem.write_text(source)
    if private_reader:
        # Isolate the reader from other cpmsim instances. Retain the same
        # nonblocking FIFO, port handler and EOF logic in the private build.
        io = work / "cpmsim/srcsim/simio.c"
        original = io.read_text()
        fifo = '"/tmp/.z80pack/cpmsim.auxin"'
        if original.count(fifo) != 3:
            raise ValueError("unexpected cpmsim reader setup")
        io.write_text(original.replace(fifo, '"reader.fifo"'))
    if private_punch:
        # Both ends of the auxiliary output pipe must agree on the private name.
        io = work / "cpmsim/srcsim/simio.c"
        name = "cpmsim/srctools/cpmrecv.c"
        if sha(root / name) != env["patched_input_sha256"][name]:
            raise ValueError("changed cpmsim receiver source")
        fifo = '"/tmp/.z80pack/cpmsim.auxout"'
        receiver = work / name
        receiver.parent.mkdir()
        for src, dest, count in ((io, io, 3), (root / name, receiver, 1)):
            original = src.read_text()
            if original.count(fifo) != count:
                raise ValueError("unexpected cpmsim punch setup")
            dest.write_text(original.replace(fifo, '"punch.fifo"'))
        subprocess.run([shutil.which("cc"), "-o", "cpmrecv", "cpmrecv.c"],
                       check=True, cwd=receiver.parent)
    if controller is not None:
        io = work / "cpmsim/srcsim/simio.c"
        original = io.read_text()
        signature = "static void fdco_out(BYTE data)\n{"
        if original.count(signature) != 1:
            raise ValueError("unexpected controller command handler")
        start = original.index(signature)
        end = original.index("\n}", start) + 2
        handler = original[start:end].replace("fdco_out(", "retry_original_out(", 1)
        io.write_text(original[:start] + handler + "\n" + controller.read_text() + original[end:])
    cpu = work / "z80core/simz80.c"
    code = cpu.read_text()
    hook = "void cpu_z80(void)"
    fetch = "\t\tint_protection = false;"
    if code.count(hook) != 1 or code.count(fetch) != 1:
        raise ValueError("unexpected Z80 instruction loop")
    code = code.replace(hook, header + "\n" + hook)
    cpu.write_text(code.replace(fetch, f"\t\t{callback}();\n" + fetch))
    binary = work / "cpmsim/cpmsim"
    build_env = dict(os.environ)
    for key in ("CFLAGS", "CPPFLAGS", "LDFLAGS", "MAKEFLAGS"):
        build_env.pop(key, None)
    with (work / "make.log").open("wb") as log:
        subprocess.run(["make", "-j4", "CC=" + shutil.which("cc"), "INFOPANEL=NO", "WANT_SDL=NO",
                        "MODE=RELEASE", "DEBUG=", "SIM=" + str(binary), "ROM_QUALIFY=YES", "all"],
                       check=True, cwd=work / "cpmsim/srcsim", stdout=log,
                       stderr=subprocess.STDOUT, env=build_env)
    if platform.system() == "Darwin":
        subprocess.run(["codesign", "--force", "--sign", "-", str(binary)], check=True,
                       capture_output=True)
    return binary


# Only the private media created by tables.session are visible here.
GATES = r'''expect -exact {SHORTEN C}
set disk disks/drivec.dsk
file rename $disk intact.dsk
close [open $disk wb]
send -- Y
expect -exact {READ 05 PROTECT C}
if {[file size $disk] != 0} {exit 1}
file rename -force intact.dsk $disk
file copy $disk before-write.dsk
file attributes $disk -permissions 0444
send -- Y
expect -exact {WRITE 06 RESTORE C}
file copy $disk after-write.dsk
file attributes $disk -permissions 0600
send -- Y
'''


def disk_trace_start(script):
    # Random power-up RAM can already contain the A9h trace flag at
    # 3FFEh. Keep these disk fixtures disarmed until the guest sets it.
    if script.count(" -z -x rom-boot.hex") != 1:
        raise ValueError("unexpected cpmsim launch")
    return script.replace(" -z -x rom-boot.hex", " -mE5 -z -x rom-boot.hex")


SCRIPT = disk_trace_start(tables.SCRIPT).replace('expect -exact "$name COMPLETE"', GATES + 'expect -exact "$name COMPLETE"')


def prepare(g, disks):
    (disks / "drivec.dsk").write_bytes(bios.media(g, 2, {(2, 10, 7): 0x41}))
    return PROBE.read_text()


def check_media(g, work):
    b, c = (work / "disks" / f"drive{x}.dsk" for x in "bc")
    # One allocated block. The first record was overwritten after reopening.
    data = bytes(range(0x31, 0xb1)) + bytes(range(0x21, 0xa1))
    blocks = [g.directory_blocks]
    entry = tables.extent(g, b"TRANSFERDAT", blocks, 2)
    if (b.read_bytes() != tables.fixture(g, entry, blocks, data)
            or tables.readback(b, "TRANSFER.DAT") != data):
        raise AssertionError("B file, directory or surrounding media changed unexpectedly")
    original = bios.media(g, 2, {(2, 10, 7): 0x41})
    for name in ("before-write.dsk", "after-write.dsk"):
        if (work / name).read_bytes() != original:
            raise AssertionError(f"failed transfer changed C at {name}")
    if c.read_bytes() != bios.media(g, 2, {(2, 10, 7): 0x61}):
        raise AssertionError("C recovery must replace exactly one logical record")


def check_trace(path, g, directory):
    # The expected trace is specific to this pinned guest. Separate the
    # directory scan from the file data, even when both use the same track.
    rows = path.read_text().splitlines()
    first, second = 0x4001, 0x4183
    data = g.directory_blocks * (g.block_bytes // 128)
    expected = []
    read, write = 39, 42

    def transfer(phase, op, record=0, dma=directory, kind=None):
        track, sector = divmod(record, g.spt)
        expected.append((phase, op, 1, track + g.off, sector, dma, kind, 0))

    for record in range((g.drm + 1) // 4):
        transfer(1, read, record)
    for phase in (1, 2):
        transfer(phase, read)
        transfer(phase, write, kind=1)
    transfer(2, write, data, first, 2)
    transfer(3, write, data + 1, second, 0)
    transfer(4, read)
    transfer(4, write, kind=1)
    transfer(5, read)
    transfer(5, write, data, first, 0)
    transfer(5, read)
    transfer(5, write, kind=1)
    transfer(6, read)
    transfer(6, read, data, second)
    transfer(7, read, data + 1, first)
    # The guest calls SETDMA just once on C. Both faults and all retries
    # must use that same buffer and retain their track and record.
    for phase, (op, result) in enumerate(((read, 0), (read, 5), (write, 6),
                                          (read, 0), (write, 0), (read, 0)), 8):
        expected.append((phase, op, 2, 10, 7, second, 0 if op == write else None, result))

    samples, selected, pending = [], None, None
    writes, buffers = [], []
    for i, line in enumerate(rows):
        if not re.fullmatch(r"(?:[A-F0-9]{2} ){2}[A-F0-9]{4} [A-F0-9]{2} (?:[A-F0-9]{4} ){3}[A-F0-9]{2}", line):
            raise AssertionError(f"malformed controller sample {i}")
        phase, op, bc, drive, track, sector, dma, status = (int(v, 16) for v in line.split())
        if op == 36:
            if pending is not None or phase > 8:
                raise AssertionError(f"unexpected SETDMA at row {i}")
            selected, pending = bc, (phase, drive, track, sector)
            continue
        setup = (phase, drive, track, sector) if phase <= 8 else None
        if dma != selected or pending != setup:
            raise AssertionError(f"SETDMA mismatch at row {i}")
        pending = None
        kind = bc & 255 if op == write else None
        sample = (phase, op, drive, track, sector, dma, kind, status)
        if len(samples) >= len(expected) or sample != expected[len(samples)]:
            raise AssertionError(f"unexpected BIOS transfer at row {i}: {sample}")
        samples.append(sample)
        if drive == 1 and dma != directory:
            buffers.append(f"{phase} {bios.NAMES[op]} {dma:04X}")
        if drive == 1 and op == write:
            writes.append(f"{phase} {track} {sector} {dma:04X} {kind}")
    if pending is not None or samples != expected:
        raise AssertionError("incomplete transfer trace")
    return dict(trace_sha256=sha(path), calls=len(rows), directory_dma=f"{directory:04X}",
                application_dma=buffers, writes=writes,
                faults=[s[-1] for s in samples[-5:-3]], recovery=[s[-1] for s in samples[-3:]])


def run(image, simulator, work, base):
    g, text, result = tables.session(image, simulator, work, base, "TRANSFER", prepare,
                                     {"driveb.dsk", "drivec.dsk"}, SCRIPT)
    for token in ("SHORTEN C", "READ 05 PROTECT C", "WRITE 06 RESTORE C", "TRANSFER COMPLETE"):
        if text.count(token) != 1:
            raise AssertionError(f"missing or duplicate {token}")
    check_media(g, work)
    return g, result


def qualify(images, simulator, suite, output, record=RECORD):
    previous = json.loads(record.read_text())
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    catalog = returning.catalog_for(suite)
    if (set(images) != set(previous["runs"]) or previous["simulator_sha256"] != sha(simulator)
            or previous["baseline_sha256"] != sha(tables.BASE / "rom-returning.json")):
        raise ValueError("expected the protected translation campaign inputs")
    output.mkdir(parents=True, exist_ok=False)
    layouts = {addresses(image) for image in images.values()}
    if len(layouts) != 1:
        raise ValueError("observer requires matching BIOS layouts")
    entry, state = layouts.pop()
    header = f"#define BIOS_ENTRY {entry}\n#define DISK_STATE {state}\n" + HEADER.read_text()
    traced = observer(simulator, output / "observer", header, "observe_disk")
    for label, binary in (("stock", simulator), ("observed", traced)):
        guard = output / f"guard-{label}"
        guard.mkdir()
        returning.prove_guard_primitives(binary, guard)
    runs = {}
    for label, image in images.items():
        base = previous["runs"][label]
        work = output / label
        _, stock = run(image, simulator, work / "stock", dict(base, simulator_sha256=sha(simulator)))
        g, watched = run(image, traced, work / "observed", dict(base, simulator_sha256=sha(traced)))
        for key in ("initial", "final", "stack_free", "program_sha256"):
            if stock[key] != watched[key]:
                raise AssertionError(f"{label}: observer changed {key}")
        directory = directory_buffer(image)
        trace = check_trace(work / "observed/bios.trace", g, directory)
        runs[label] = dict(stock, observed_transcript_sha256=watched["transcript_sha256"], **trace)
        print(label, "PASS", trace["calls"], "BIOS calls", stock["stack_free"])

    cards = {**tables.CARDS, **bios.CARDS, **translation.CARDS}
    prior = output / "previous"
    prior.mkdir()
    if (cards != previous["controlled_phases"]
            or tables.supplement(catalog, history, prior, cards) != previous["required"]
            or sha(prior / "cards.tsv") != previous["cards_sha256"]):
        raise ValueError("previous ledger mismatch")
    cards.update(CARDS)
    counts = tables.supplement(catalog, history, output, cards)
    report = dict(scope="Protected disk DMA, logical transfers and WRITE types",
                  baseline_sha256=sha(record), simulator_sha256=sha(simulator),
                  observer_sha256=sha(traced), observer_header_sha256=sha(HEADER),
                  observer_cpu_sha256=sha(output / "observer/z80core/simz80.c"),
                  bios_entry=entry, disk_state=state, runner_sha256=sha(Path(__file__)),
                  probe_sha256=sha(PROBE), cards_sha256=sha(output / "cards.tsv"),
                  required=counts, controlled_phases=cards, runs=runs)
    (output / "rom-transfers.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Required cards", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
