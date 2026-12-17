"""Check all PDS choices using the private export from prototype_cpmsim_xsub.py."""
from __future__ import annotations

import argparse
import itertools
import json
import shutil
from pathlib import Path

import pds_layout as pds
import run_validation_rom_submit as submit
import test_z80pack_rom_capacity as capacity
from run_validation_rom_submit import A_DISK, ccp, retry, sha, tables

HERE = Path(__file__).resolve().parent
RECORD = HERE.parents[3] / "docs/engineering/evidence/2026-12-15-cpmsim-rom/rom-xsub.json"
SIZES = (pds.HISTORY, pds.MCL, pds.VARIABLES)


def profiles():
    for ids in itertools.product(*(range(len(sizes)) for sizes in SIZES)):
        lengths = tuple(sizes[i] for sizes, i in zip(SIZES, ids))
        header = pds.header(*ids)
        plan = pds.layout(header, 0xd5d5)
        gate = plan["low"] - 3
        baseline = pds.layout(header, 0xd5d0)
        if (gate != 0xd5c6 - sum(lengths) or baseline["low"] - 3 != gate - 5
                or plan["unloaded_com"] != baseline["unloaded_com"]):
            raise AssertionError("unexpected cost of five-byte shift")
        yield ids, lengths, gate, plan["unloaded_com"]


def boundary(image, simulator, work, ids, lengths, gateway, maximum, rsx, *, gap=0):
    _, boot = capacity.verified_boot(image)
    fmt = json.loads((image / "boot-format.json").read_text())
    g = capacity.select_fdf(Path(fmt["fdf"]), fmt["format"])
    disks = work / "disks"
    shutil.copytree(image / "rom-disks", disks)
    shutil.copyfile(image / "diskdefs", work / "diskdefs")
    (work / "rom-boot.hex").write_bytes(boot)
    (work / "test.exp").write_text(capacity.SCRIPT)
    capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)

    # With HISTORY off, the first bytes belong to zeroed MCL or VAR
    # storage when present. Only the all-off layout starts with PD2.
    directory = pds.header(*ids)
    sign = bytes(3) if any(lengths) else directory[:3]
    if lengths[0]:
        sign = b"BH\x01"
    gate = gateway - rsx - gap
    limit = 0x100 + maximum - rsx
    if not 0 <= gate - limit < 128:
        raise AssertionError("alignment changed the complete COM record count")
    source = (f"LIMIT EQU {limit}\nGATE EQU {gate}\nOWNER EQU {gateway + 3}\n"
              + (capacity.FIXTURES / "rom-com-limit.mac").read_text())
    source = source.replace("@HEADER@", ",".join(map(str, directory))).replace("@SIGN@", ",".join(map(str, sign)))
    disk = disks / "driveb.dsk"
    # In the affected layouts neither the filename nor the size alone
    # can request a temporary jump. SNAP has six records. XSUB has seven.
    controls = bool(gate & 0x80)
    if controls:
        probe = capacity.assemble_probe(work, "XSUB", f"""        ORG 100H
        LD HL,(6)
        LD DE,{gate}
        OR A
        SBC HL,DE
        RET NZ
        LD DE,OK
        LD C,9
        JP 5
OK:     DB 'NATIVE GATE$'
        END
""")
        tables.put(disk, "XSUB.COM", probe.ljust(7 * 128, b"\0"))
    for name, flag in (("SNAP", "0"), ("FIT", "1")):
        code = capacity.assemble_probe(work, name, source.replace("@FULL@", flag))
        if len(code) > 256:
            raise ValueError("probe exceeds first page")
        if name == "FIT":
            code = code.ljust(256, b"\0") + bytes((i >> 8) ^ (i & 255) for i in range(512, limit))
        elif controls:
            code = code.ljust(6 * 128, b"\0")
        tables.put(disk, name + ".COM", code)
    trap = bytes.fromhex("110b010e09cd0500c30000") + b"ROM LIMIT FAIL$"
    tables.put(disk, "OVER.COM", trap.ljust(maximum - rsx + 128, b"\xa5"))
    steps = [("RSX LOAD TEST", "")] if rsx else []
    if controls:
        steps.append(("B:XSUB", "NATIVE GATE"))
    steps += [("STAT MEM", None), ("B:SNAP", ""), ("B:FIT", "ROM FIT PASS"),
              ("B:SNAP", ""), ("B:OVER", "FILE WILL NOT FIT"), ("B:SNAP", ""), ("STAT MEM", None)]
    if rsx:
        steps.append(("SVCTEST", capacity.SERVICE))
    report, edge = capacity.session(work, simulator, "capacity", steps, lengths, maximum, rsx, 8448)
    if len(edge) != gate - limit + 6 or edge[-6] != 0xc3 or (not rsx and edge[-5:-3] != bytes.fromhex("9edf")):
        raise AssertionError("bad gateway boundary")
    return dict(gateway=f"{gate:04X}", accepted=maximum-rsx, rejected=maximum-rsx+128,
                gateway_and_next=edge[-6:].hex(), stack_free=report["stack_free"],
                log_sha256=sha(work / "capacity.log"))


POSITIVE = ccp.START + r'''line {B:SUBMIT B:RUN42} A
line {DIR $$$.SUB} A
send -s -- "B:IN42\r"
expect -exact "\r\n"
expect_before
expect -timeout 1 {
    -re {.+} {exit 1}
    eof {exit 1}
    timeout {}
}
expect_before timeout {exit 1} eof {exit 1}
send -- "MANUAL\r"
expect -exact {A0> _ }
line {B:LAST42 CONSOLE} A
''' + ccp.STOP.removeprefix("line A: A\n")


def check_positive(outputs, *, direct=False):
    notice = b"" if direct else b"\r\n(xsub active)"
    if outputs != [
        b"\r\nA0> B:LAST42 FIRST\r\nMARK LAST42 DU B/00 TAIL[ FIRST]\r\n"
        b"\r\nA0> B:XSUB\r\n\r\nA0> B:IN42\r\nBATCH42\r\nIN42 count=07 data=BATCH42\r\n"
        + notice + b"\r\nA0> B:LAST42 FINAL\r\nMARK LAST42 DU B/00 TAIL[ FINAL]\r\n"
        + notice + b"\r", b"\r\nNO FILE\r\n\r",
        b"MANUAL\rIN42 count=06 data=MANUAL\r\n" + notice + b"\r",
        b"MARK LAST42 DU B/00 TAIL[ CONSOLE]\r\n\r"]:
        raise AssertionError("unexpected XSUB lifecycle")


def installation(image, observed, work, ids, gateway, files, base, *, direct=False, temporary=False):
    configured = work / "configured.dsk"

    def install(g, disks):
        capacity.select_profile(disks / A_DISK, g.raw_record_map(), ids)
        shutil.copyfile(disks / A_DISK, configured)
        return submit.prepare(disks, "dri", files)

    installer = (gateway & 0xff00) + 6 if temporary else gateway
    accepted = installer & 255 == 6
    script = POSITIVE if accepted else submit.script("dri")
    g, _, report = tables.session(image, observed, work, base, "LAST42", install, {A_DISK},
                                  script, install_drive="b")
    data = (work / "transcript.bin").read_bytes()
    if accepted:
        commands = ("B:SUBMIT B:RUN42", "DIR $$$.SUB", "B:IN42", "B:LAST42 CONSOLE", "BYE /Y")
        lines = [("A", name.encode()) for name in commands]
        outputs = [out for _, _, _, out in ccp.terminal_frames(data, lines)]
        check_positive(outputs, direct=direct)
    else:
        submit.check_terminal(data, "dri")
    submit.check_media(g, configured, work / "disks" / A_DISK, "dri")
    trace = work / "submit.trace"
    check_trace(trace.read_text().splitlines(), installer, direct=direct, native_gate=gateway)
    return dict(installer_gateway=f"{installer:04X}", outcome="BATCH42 and release" if accepted else "already present at 0179h",
                trace_sha256=sha(trace), transcript_sha256=report["transcript_sha256"])


def check_trace(rows, gateway, *, extra_active=0, direct=False, native_gate=None):
    low = gateway & 255
    accepted = low == 6
    tests = [f"test {pc} {low:02X} {gateway:04X}" for pc in ("015B", "015D")]
    if accepted:
        tests += [f"test 0160 06 {gateway:04X}", f"test 0183 78 {gateway:04X}"]
    else:
        tests.append(f"test 0179 {low:02X} {gateway:04X}")
    if [r for r in rows if r.startswith("test ")] != tests:
        raise AssertionError("installer decision mismatch")
    returns = ["returned 6 4D414E55414C"]
    if accepted:
        returns.insert(0, "returned 7 42415443483432")
    if [r for r in rows if r.startswith("returned ")] != returns:
        raise AssertionError("wrong buffered input")
    native_gate = native_gate if native_gate is not None else gateway
    normal = f"owner {native_gate:04X} 00"
    native = f"F1A7 {native_gate:04X}"
    owners = [normal] * 2 + [f"owner {gateway:04X} 00"]
    entries = [native] * 2 + [f"F1A7 {gateway:04X}"]
    warms = [native] * 2
    if accepted:
        page = gateway - 0xa06
        hooked = f"{page+47:04X} {page+6:04X}"
        owners += [f"owner {page:04X} 01 {page+6:04X} {page+47:04X} {native_gate:04X}"] * (3 + extra_active)
        entries += [hooked] * (3 + extra_active)
        warms += [hooked] * (3 + extra_active) + [f"F1A7 {page+6:04X}"]
    else:
        owners.append(normal)
        entries.append(native)
        warms += [native] * 2
    owners += [normal] * 2
    entries += [native] * 2
    warms.append(native)
    exits = [r.split(" ", 1) for r in rows if r.startswith(("warm ", "ret "))]
    if (owner_rows(rows, verify_chain=direct) != owners or entry_vectors(rows) != entries
            or [pair for _, pair in exits] != warms
            or (direct and [kind for kind, _ in exits] != ["warm"] + ["ret"] * (len(warms) - 1))):
        raise AssertionError("unexpected ownership or failed warm recovery")


def owner_rows(rows, *, verify_chain=False):
    if verify_chain:
        for row in rows:
            if row.startswith("owner ") and row.split()[2] == "01":
                fields = row.split()
                if fields[6:] != [fields[5], "F1A7"]:
                    raise AssertionError(f"resident chain differs from the native gateway: {row}")
    # The historical observer sampled CB2Bh and CB2Dh regardless of the page.
    # Compare the worker fields shared by both observer versions.
    return [" ".join(row.split()[:6]) for row in rows if row.startswith("owner ")]


def entry_vectors(rows):
    return [" ".join(row.split()[1:3]) for row in rows if row.startswith("entry ")]


def inputs(prototype):
    image = prototype / "source/build/pair"
    simulator = prototype / "monitor/cpmsim/cpmsim"
    observed = prototype / "observer/cpmsim/cpmsim"
    prior = json.loads(RECORD.read_text())
    receipt = json.loads((prototype / "rom-xsub.json").read_text())
    files = {name: (prototype / "pair/observed" / name).read_bytes()
             for name in ("SUBMIT.COM", "XSUB.COM", "IN42.COM")}
    base = retry.inputs(image, simulator)
    if (capacity.LAYOUT["SYSTEM"] != 0xd5d5
            or Path(capacity.__file__).resolve().parent != (prototype / "source/tools").resolve()
            or receipt["revision"] != prior["revision"] or sha(observed) != receipt["observed_sha256"]
            or sha(simulator) != receipt["simulator_sha256"]
            or base["source_disks"][A_DISK] != prior["runs"]["pair"]["system_disk_sha256"]
            or base["image_sha256"] != prior["runs"]["pair"]["image_sha256"]
            or any(tables.digest(data) != prior["files"][name] for name, data in files.items())):
        raise ValueError("wrong prototype inputs")
    return image, simulator, observed, prior, files, base


def main(prototype, output):
    image, simulator, observed, prior, files, base = inputs(prototype)
    output.mkdir(parents=True)
    runs = []
    for ids, lengths, gate, maximum in profiles():
        work = output / "".join(map(str, ids))
        gap = (gate - 6) % 256
        cost = maximum // 128 - (gate - gap - 0x100) // 128
        results = dict(choices=ids, lengths=lengths, baseline_gateway=f"{gate-5:04X}",
                       alignment_gap=gap, records_lost=cost)
        for name, size in (("bare", 0), ("test_rsx", 1536)):
            results[name] = boundary(image, simulator, work / name, ids, lengths, gate, maximum, size)
        results["dri"] = installation(image, observed, work / "dri", ids, gate, files,
                                      dict(base, simulator_sha256=sha(observed)))
        print(work.name, lengths, f"{gate:04X}", maximum, results["dri"]["outcome"], flush=True)
        runs.append(results)
    if len(runs) != 32:
        raise AssertionError("missing PDS combinations")
    record = dict(scope="Isolated D506h focused 332 KiB cpmsim ROM export", source=prior["revision"],
                  runner_sha256=sha(Path(__file__)), prototype_sha256=sha(RECORD),
                  image_sha256=base["image_sha256"], system_disk_sha256=base["source_disks"][A_DISK],
                  simulator_sha256=sha(simulator), observed_sha256=sha(observed), runs=runs)
    (output / "matrix.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prototype", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.prototype.resolve(), args.output.resolve())
