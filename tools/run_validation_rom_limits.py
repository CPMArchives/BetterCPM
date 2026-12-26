#!/usr/bin/env python3
"""Separate directory and allocation limits and check BIOS drive resources on paired cpmsim."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import run_validation_rom as returning
import run_validation_rom_ccp as ccp
import run_validation_rom_exit as exits
import run_validation_rom_lookup as lookup
import run_validation_rom_tables as tables
import run_validation_rom_transfers as transfers
from run_validation_returning import sha

RECORD = exits.RECORD.with_name("rom-ccp-exit.json")
CORE = tables.FIXTURES / "coremore.mac"
PROBE = tables.FIXTURES / "rom-limits.mac"
ERRORS = {"0390": "bios_read", "0391": "bios_write", "0405": "sequential", "0516": "limits"}
BDOS = {"0420": "line_buffer", "0519": "drive_resources"}
OWNERS = {**dict.fromkeys(ERRORS, "ERRTEST.COM"), **dict.fromkeys(BDOS, "BDOSTEST.COM")}
WRITABLE = {"driveb.dsk", "drivec.dsk"}
LINES = (("A", b"D:COREMORE"), ("A", b"D:LIMITS"), ("A", b"A:"), ("A", b"BYE /Y"))
SCRIPT = ccp.START + r'''send -s -- "D:COREMORE\r"
expect -exact {COREMORE: type AB then Enter: }
send -s -- "AB\r"
expect -exact [format {A0>  %cA0> } 13]
line D:LIMITS A
''' + ccp.STOP


def source_blocks(g):
    count = 16 if g.dsm < 256 else 8
    if count * g.block_bytes != 16384 * (g.exm + 1):
        raise ValueError("expected one full physical extent")
    return range(g.directory_blocks, g.directory_blocks + count)


def medium(g, directory_full, final=False):
    """Fill one physical extent, then consume slots or blocks independently."""
    blocks = source_blocks(g)
    data = bytearray(range(256)) * (len(blocks) * g.block_bytes // 256)
    if final:
        start = g.exm * 16384
        data[start:start + 128] = b"\xa5" * 128
    first = bytearray(tables.extent(g, b"SOURCE  DAT", blocks, 128))
    first[12] = g.exm
    entries = [first]
    if directory_full:
        for n in range(g.drm):
            entries.append(tables.extent(g, f"E{n:07d}DAT".encode(), (), 0))
    else:
        # One logical extent or less per filler, even on grouped media.
        span = 16384 // g.block_bytes
        for n in range(blocks.stop, g.dsm + 1, span):
            group = range(n, min(n + span, g.dsm + 1))
            records = len(group) * g.block_bytes // 128
            entries.append(tables.extent(g, f"F{n:07d}DAT".encode(), group, records))
        if len(entries) >= g.drm + 1:
            raise ValueError("allocation fixture must leave a free directory slot")
        if final:
            entries.append(tables.extent(g, b"NEW     DAT", (), 0))
    raw = bytearray(tables.fixture(g, first, blocks, data))
    slots = g.raw_record_map()
    for index, entry in enumerate(entries):
        track, sector = divmod(g.reserved_records + index // 4, g.spt)
        pos = track * g.raw_track_bytes + slots[sector] * 128 + index % 4 * 32
        raw[pos:pos+32] = entry
    return bytes(raw), data, len(entries)


def check_disk(disk, g, directory_full, final):
    expected, data, used = medium(g, directory_full, final)
    actual = disk.read_bytes()
    if len(actual) != len(expected):
        raise AssertionError(f"{disk} changed size")
    if actual != expected:
        pos = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
        raise AssertionError(f"{disk} offset {pos}: got {actual[pos]:02x} expected {expected[pos]:02x}")
    if tables.readback(disk, "SOURCE.DAT") != data:
        raise AssertionError("SOURCE.DAT readback mismatch")
    result = subprocess.run(["fsck.cpm", "-T", "raw", "-f", "bettercpm-default", "-n", str(disk)],
                            cwd=disk.parent.parent, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return used


def prepare(g, disks, full):
    for drive in "bc":
        disk = disks / f"drive{drive}.dsk"
        disk.write_bytes(medium(g, drive == full)[0])
        check_disk(disk, g, drive == full, False)
    work = disks.parent
    code = tables.assemble(Path.home() / "bin/z80asm", CORE.read_text(), work / "COREMORE.COM",
                           work / "coremore.lst", 0x100)
    d = disks / "drived.dsk"
    for name, payload in (("COREMORE.COM", code), ("BTONE.DAT", b"ONE".ljust(128, b"\x1a"))):
        tables.put(d, name, payload)
        if tables.readback(d, name) != payload:
            raise AssertionError(f"incorrect {name}")
    return (PROBE.read_text().replace("@NEXT@", str(128 * (g.exm + 1)))
            .replace("@LAST@", str(g.exm)).replace("@SIZE@", str((g.dsm + 8) // 8)))


def expected_rows(g, drive, directory_full):
    number = ord(drive) - ord("a")
    blocks = source_blocks(g)
    used = blocks.stop if directory_full else g.dsm + 1
    vector = bytearray((g.dsm + 8) // 8)
    for block in range(used):
        vector[block // 8] |= 128 >> (block % 8)
    state = bytes([number]) + g.binding(number)[1:16] + vector
    # A successful Make returns the index in the containing directory record.
    if directory_full:
        codes = (0, 1, 5, 255, 255)  # last FF is the skipped first write
    else:
        remaining = g.dsm + 1 - blocks.stop
        fillers = (remaining * g.block_bytes + 16383) // 16384
        codes = (0, 2, 2, (1 + fillers) % 4, 2)
    return state.hex().upper(), bytes(codes).hex().upper()


def check_terminal(data, g, full):
    core = (b"COREMORE: type AB then Enter: AB\r\r\n"
            b"0420 P R Separate line buffer, DMA guard and following read passed\r\n"
            b"0519 P R BDOS DPB/ALV match BIOS-owned DPHs on A through D\r\n\r")
    samples = {}
    output = []
    for drive in "bc":
        state, codes = expected_rows(g, drive, drive == full)
        samples[drive.upper()] = dict(state=state, write=codes)
        output.extend(["STATE " + state, "WRITE " + codes, "STATE " + state])
    output.extend([output[0], "LIMITS COMPLETE"])
    limits = ("\r\n" + "\r\n".join(output) + "\r\n\r").encode()
    frames = list(ccp.terminal_frames(data, LINES))
    if [frame[-1] for frame in frames] != [core, limits, b"\r"]:
        raise AssertionError("incorrect COREMORE output, disk state or logical write status")
    return samples


def logical(image, simulator, work, base, full):
    # Keep a pristine copy of B and C for the conventional boot.
    ram = work / "ram"
    ram_disks = ram / "disks"
    ram_disks.mkdir(parents=True)

    def seed(g, disks):
        source = prepare(g, disks, full)
        for name in WRITABLE:
            shutil.copyfile(disks / name, ram_disks / name)
        return source

    stock = work / "protected"
    g, _, report = tables.session(image, simulator, stock, dict(base, simulator_sha256=sha(simulator)),
                                  "LIMITS", seed, WRITABLE, SCRIPT)
    samples = check_terminal((stock / "transcript.bin").read_bytes(), g, full)
    for drive in "bc":
        name = f"drive{drive}.dsk"
        used = check_disk(stock / "disks" / name, g, drive == full, True)
        samples[drive.upper()]["final_directory_entries"] = used
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    shutil.copyfile(image / "disks/drivea.dsk", ram_disks / "drivea.dsk")
    shutil.copyfile(stock / "disks/drived.dsk", ram_disks / "drived.dsk")
    initial = {**report["initial"], "drivea.dsk": base["ram"]["disks"]["drivea.dsk"]}
    if returning.disks_at(ram_disks) != initial:
        raise ValueError("RAM boot requires matching A and identical scratch media")
    expected = {key: report["final"][key] for key in WRITABLE}
    comparison = lookup.run_ram(simulator, ram, SCRIPT, lambda data: check_terminal(data, g, full),
                                expected_writes=expected)
    comparison["final"] = returning.disks_at(ram_disks)
    return dict(report, ram=comparison, directory_full=full.upper(), samples=samples,
                core_sha256=sha(stock / "COREMORE.COM"), extent_records=(g.exm + 1) * 128,
                directory_slots=g.drm + 1, free_blocks_on_directory_full=g.dsm + 1 - source_blocks(g).stop)


def physical(image, simulator, traced, work, base, control):
    reports = []
    for variant, binary in (("stock", simulator), ("observed", traced)):
        g, report = transfers.run(image, binary, work / variant, dict(base, simulator_sha256=sha(binary)))
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256"):
        if stock[key] != watched[key]:
            raise AssertionError(f"BIOS observer changed {key}")
    trace = transfers.check_trace(work / "observed/bios.trace", g, transfers.directory_buffer(image))
    if stock["program_sha256"] != control["program_sha256"] or trace["trace_sha256"] != control["trace_sha256"]:
        raise AssertionError("physical transfer sequence changed since 0457")
    return dict(stock, observed_transcript_sha256=watched["transcript_sha256"], **trace)


def ledger(catalog, history, old, output):
    # The previous campaign already revalidated all inherited owners and
    # both complete ledgers. Only the new cases need fresh assignments.
    inherited = old["controlled_phases"]
    if OWNERS.keys() & inherited.keys():
        raise ValueError("duplicate controlled card")
    cards = {**inherited, **ERRORS, **BDOS}
    owners = {key: catalog[key]["executable"] for key in inherited}
    output.mkdir(exist_ok=True)
    counts = tables.supplement(catalog, history, output, cards, extra_owners={**owners, **OWNERS})
    return dict(cards_sha256=sha(output / "cards.tsv"), required=counts, controlled_phases=cards)


def qualify(images, simulator, suite, output):
    prior = json.loads(RECORD.read_text())
    control = RECORD.with_name("rom-transfers.json")
    physical_prior = json.loads(control.read_text())
    catalog = returning.catalog_for(suite)
    history = json.loads((tables.BASE / "rom-returning.json").read_text())
    if (set(images) != set(prior["runs"]) or prior["simulator_sha256"] != sha(simulator)
            or prior["baseline_sha256"] != sha(exits.RECORD)
            or prior["suite_revision"] != returning.SUITE
            or returning.pinned(suite, exits.LEDGER) != prior["suite_ledger_sha256"]
            or sha(transfers.PROBE) != physical_prior["probe_sha256"]
            or sha(transfers.HEADER) != physical_prior["observer_header_sha256"]):
        raise ValueError("unexpected termination or BIOS transfer inputs")
    output.mkdir(parents=True, exist_ok=False)
    for default, name in ((True, "default"), (False, "combined")):
        actual = exits.ledger(catalog, history, json.loads(exits.RECORD.read_text()),
                              output / "previous" / name, default=default, update=True)
        expected = prior["default"] if default else prior
        if any(actual[key] != expected[key] for key in actual):
            raise ValueError(f"incorrect {name} baseline")
    entry, state = physical_prior["bios_entry"], physical_prior["disk_state"]
    fields = dict(BIOS_ENTRY=entry, DISK_STATE=state)
    if any(transfers.addresses(image) != (entry, state) for image in images.values()):
        raise ValueError("unexpected BIOS layout")
    traced = lookup.observer(simulator, output, fields, source=transfers.HEADER, callback="observe_disk")
    runs = {}
    for label, image in images.items():
        base = prior["runs"][label]
        work = output / label
        results = {}
        for drive in "bc":
            key = "directory_full_" + drive
            results[key] = logical(image, simulator, work / key, base, drive)
            print(label, key, "protected and RAM PASS", results[key]["stack_free"])
        results["bios"] = physical(image, simulator, traced, work / "bios", base, physical_prior["runs"][label])
        print(label, "protected BIOS PASS", results["bios"]["calls"], "calls")
        runs[label] = dict(results, source_disks=base["source_disks"], image_sha256=base["image_sha256"],
                           hex_sha256=base["hex_sha256"])
    default = ledger(catalog, history, prior["default"], output / "default")
    combined = ledger(catalog, history, prior, output)
    result = dict(scope="Disk resources and logical versus physical limits. Combined ledger credits "
                        "0493 and 0494 only under PATH $$", default=default, **combined,
                  baseline_sha256=sha(RECORD), transfer_baseline_sha256=sha(control),
                  suite_revision=returning.SUITE, suite_ledger_sha256=prior["suite_ledger_sha256"],
                  controlled={**ERRORS, **BDOS}, withheld=prior["withheld"],
                  state_fields=["drive", "DPB", "ALV"],
                  write_fields=["overwrite", "sequential_growth", "random_growth", "make",
                                "first_write_or_FF_if_skipped"],
                  simulator_sha256=sha(simulator), observer_sha256=sha(traced),
                  observer_header_sha256=sha(transfers.HEADER), probe_sha256=sha(PROBE),
                  core_source_sha256=sha(CORE), runner_sha256=sha(Path(__file__)),
                  helpers={module.__name__: sha(Path(module.__file__))
                           for module in (ccp, lookup, exits, tables, transfers)}, runs=runs)
    (output / "rom-drive-resources.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Required cards", combined["required"], "default", default["required"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("focused-332", "focused-692", "development-692", "simulator", "suite", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    qualify({"332-focused": args.focused_332.resolve(), "692-focused": args.focused_692.resolve(),
             "692-development": args.development_692.resolve()},
            args.simulator.resolve(), args.suite.resolve(), args.output.resolve())
