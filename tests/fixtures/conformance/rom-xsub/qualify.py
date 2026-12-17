"""Exercise the isolated D506h profile. Called by tools/prototype_cpmsim_xsub.py."""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import run_validation_rom_submit as submit
import test_cpmsim_stat_maps as maps
import test_z80pack_rom_capacity as capacity
from run_validation_rom_submit import A_DISK, ccp, lookup, returning, retry, sha, tables

HERE = Path(__file__).resolve().parent
LINES = [("A", command.encode()) for command in (
    "B:SUBMIT B:RUN42", "DIR $$$.SUB", "STAT MEM", "B:ACTIVE", "B:TOOBIG", "B:IN42",
    "B:FIT", "B:OVER", "STAT MEM", "B:LAST42 CONSOLE", "BYE /Y")]
SCRIPT = ccp.START + r'''line {B:SUBMIT B:RUN42} A
line {DIR $$$.SUB} A
line {STAT MEM} A
line {B:ACTIVE} A
line {B:TOOBIG} A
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
line {B:FIT} A
line {B:OVER} A
line {STAT MEM} A
line {B:LAST42 CONSOLE} A
''' + ccp.STOP.removeprefix("line A: A\n")


def prepare(disks, files):
    marker = submit.prepare(disks, "dri", files)
    disk = disks / "driveb.dsk"
    work = disks.parent
    capacity.limits(work, disk, capacity.PROFILES[0][0], 54272, 0)
    code = capacity.assemble_probe(work, "ACTIVE", (HERE / "active.mac").read_text())
    active = code.ljust(256, b"\0") + bytes((i >> 8) ^ (i & 255) for i in range(512, 0xcb00))
    tables.put(disk, "ACTIVE.COM", active)
    tables.put(disk, "TOOBIG.COM", active + bytes(128))
    for name, size in (("ACTIVE", 51712), ("TOOBIG", 51840), ("FIT", 54272), ("OVER", 54400)):
        data = (work / (name + ".COM")).read_bytes()
        if len(data) != size or tables.readback(disk, name + ".COM") != data:
            raise AssertionError(f"incorrect {name} image")
    return marker


def memory(output, fixed, active, rsx=0, *, lengths=(192, 0, 0), gap=0):
    # The saved native gateway remains above the entire foreign reservation.
    # Compare complete, contiguous rows, including both reconstructible owners.
    pds = 0xd5d5 - 12 - sum(lengths)
    gateway = pds - rsx - gap - 3
    rows = [*fixed, (pds, "PDS (persistent command data)")]
    if rsx:
        rows.append((pds - rsx, "Loaded RSX allocation"))
    if gap:
        rows.append((gateway + 3, "Gateway alignment gap"))
    rows.append((gateway, "Dynamic CP/M gateway"))
    if active:
        rows.append(((gateway & 0xff00) - 0xa00, "DRI XSUB reservation"))
    ceiling = rows[-1][0]
    rows.extend(((ceiling - 8448, "Loaded CPX allocation"), (ceiling - 8448 - 8704, "CCP image"),
                 (256, "Transient area below CCP"), (0, "CP/M page zero")))
    expected = ["BetterCP/M Memory Map", "High-Low    Bytes Owner"]
    end = 65536
    for low, label in rows:
        expected.append(f"{end-1:04X}-{low:04X} {end-low:05d} {label}")
        end = low
    h, m, v = lengths
    expected.extend([f"PDS bytes: total {12+h+m+v}; metadata 12; HISTORY {h}; MCL {m}; VAR {v}",
                     f"Maximum loadable COM: {(ceiling - 256) // 128 * 128} bytes"])
    if output.decode("ascii").strip().splitlines() != expected:
        raise AssertionError(f"incorrect STAT MEM with active={active}: {output!r}")


def terminal(data, ram=False, *, direct=False):
    notice = b"" if direct else b"\r\n(xsub active)"
    outputs = [out for _, _, _, out in ccp.terminal_frames(data, LINES)]
    stream, search, charged, active, too_big, manual, fit, over, restored, console = outputs
    if stream != (b"\r\nA0> B:LAST42 FIRST\r\nMARK LAST42 DU B/00 TAIL[ FIRST]\r\n"
                  b"\r\nA0> B:XSUB\r\n\r\nA0> B:IN42\r\nBATCH42\r\nIN42 count=07 data=BATCH42\r\n"
                  + notice + b"\r\nA0> B:LAST42 FINAL\r\nMARK LAST42 DU B/00 TAIL[ FINAL]\r\n"
                  + notice + b"\r"):
        raise AssertionError(f"incorrect submission sequence {stream!r}")
    if (search != b"\r\nNO FILE\r\n\r" or active != b"ACTIVE FIT PASS\r\n" + notice + b"\r"
            or too_big != b"\r\n(xsub active)\r\nFILE WILL NOT FIT\r\n\r"
            or manual != b"MANUAL\rIN42 count=06 data=MANUAL\r\n" + notice + b"\r"
            or over != b"\r\nFILE WILL NOT FIT\r\n\r"
            or console != b"MARK LAST42 DU B/00 TAIL[ CONSOLE]\r\n\r"):
        raise AssertionError(f"incorrect lifecycle {search, active, too_big, manual, over, console!r}")
    # Six unused bytes precede the jump to the actual BDOS and the BH1 header.
    target = b"CDD6" if ram else b"9EDF"
    if not re.fullmatch(rb"ROM FIT PASS\r\nROM EDGE [0-9A-F]{12}C3" + target + rb"424801\r\n\r", fit):
        raise AssertionError(f"wrong recovered COM boundary {fit!r}")
    for text, flag in ((charged, True), (restored, False)):
        memory(text, maps.RAM if ram else maps.ROM, flag)


def trace(work, files, *, direct=False):
    tail = "ret " if direct else "warm "
    path = work / "submit.trace"
    rows = []
    normal = "F1A7 D506"
    hooked = "CB2F CB06"

    def entry(name, vectors=normal):
        prefix = files[name] if name in files else (work / name).read_bytes()
        rows.append("owner D506 00" if vectors == normal else "owner CB00 01 CB06 CB2F D506 D506 F1A7")
        rows.append(f"entry {vectors} {prefix[:16].hex().upper()}")

    for name in ("SUBMIT.COM", "LAST42.COM"):
        entry(name)
        rows.append((tail if name == "LAST42.COM" else "warm ") + normal)
    entry("XSUB.COM")
    rows.extend(["test 015B 06 D506", "test 015D 06 D506", "test 0160 06 D506", "test 0183 78 D506",
                 tail + hooked])
    entry("IN42.COM", hooked)
    rows.extend(["input CB2F CB06 20", "returned 7 42415443483432", tail + hooked])
    for name in ("LAST42.COM", "STAT.COM", "ACTIVE.COM"):
        entry(name, hooked)
        rows.append(("warm " if name == "STAT.COM" else tail) + hooked)
    entry("IN42.COM", hooked)
    rows.extend(["input CB2F CB06 20", "returned 6 4D414E55414C", tail + "F1A7 CB06"])
    for name in ("FIT.COM", "STAT.COM", "LAST42.COM"):
        entry(name)
        rows.append((tail if name == "LAST42.COM" else "warm ") + normal)
    entry("BYE.COM")
    actual = path.read_text().splitlines()
    if actual != rows:
        raise AssertionError(f"unexpected XSUB, page-zero or transient trace {actual!r}")
    return dict(trace_sha256=sha(path), events=actual)


def check(image, simulator, observed, files, dest, *, direct=False):
    base = retry.inputs(image, simulator)
    controls = {}
    for case in ("submit", "native"):
        work = dest / case
        g, _, report = tables.session(image, simulator, work, dict(base, simulator_sha256=sha(simulator)),
                                      "LAST42", lambda g, d: submit.prepare(d, case, files),
                                      {A_DISK}, submit.script(case), install_drive="b")
        submit.check_terminal((work / "transcript.bin").read_bytes(), case)
        submit.check_media(g, image / "rom-disks" / A_DISK, work / "disks" / A_DISK, case)
        controls[case] = report["transcript_sha256"]

    reports = []
    for label, binary in (("protected", simulator), ("observed", observed)):
        work = dest / label
        g, _, report = tables.session(image, binary, work, dict(base, simulator_sha256=sha(binary)),
                                      "LAST42", lambda g, d: prepare(d, files), {A_DISK}, SCRIPT, install_drive="b")
        terminal((work / "transcript.bin").read_bytes(), direct=direct)
        report["media"] = submit.check_media(g, image / "rom-disks" / A_DISK, work / "disks" / A_DISK, "dri")
        reports.append(report)
    stock, watched = reports
    for key in ("initial", "final", "stack_free", "program_sha256", "media"):
        if stock[key] != watched[key]:
            raise AssertionError(f"observer changed {key}")
    observed_dir = dest / "observed"
    system = {n: tables.readback(observed_dir / "disks" / A_DISK, n) for n in ("STAT.COM", "BYE.COM")}
    evidence = trace(observed_dir, {**files, **system}, direct=direct)

    ram = dest / "ram"
    disks = ram / "disks"
    shutil.copytree(dest / "protected/disks", disks)
    shutil.copyfile(image / "diskdefs", ram / "diskdefs")
    original = image / "disks" / A_DISK
    shutil.copyfile(original, disks / A_DISK)
    if returning.disks_at(disks) != {**stock["initial"], A_DISK: base["ram"]["disks"][A_DISK]}:
        raise ValueError("RAM media mismatch")
    writes = {}

    def validate(data):
        terminal(data, ram=True, direct=direct)
        submit.check_media(g, original, disks / A_DISK, "dri")
        writes[A_DISK] = sha(disks / A_DISK)

    control = lookup.run_ram(simulator, ram, SCRIPT, validate, expected_writes=writes)
    return dict(stock, **evidence, controls=controls, ram=control, ram_final=returning.disks_at(disks),
                observed_transcript_sha256=watched["transcript_sha256"])


def nondefault(image, simulator, binary, files, work, profile, gate):
    # Reproduce the installer's early exit on two deliberately incompatible
    # owner layouts. The control supplies MANUAL only once IN42 is blocked.
    choices, lengths, _ = capacity.PROFILES[profile]
    initial = work / "configured.dsk"

    def install(geometry, disks):
        disk = disks / A_DISK
        capacity.select_profile(disk, geometry.raw_record_map(), choices)
        shutil.copyfile(disk, initial)
        return submit.prepare(disks, "dri", files)

    base = dict(retry.inputs(image, simulator), simulator_sha256=sha(binary))
    g, _, report = tables.session(image, binary, work, base, "LAST42", install, {A_DISK},
                                  submit.script("dri"), install_drive="b")
    submit.check_terminal((work / "transcript.bin").read_bytes(), "dri")
    disk = work / "disks" / A_DISK
    media = submit.check_media(g, initial, disk, "dri")
    expected = []
    for name in ("SUBMIT.COM", "LAST42.COM", "XSUB.COM", "IN42.COM", "LAST42.COM", "BYE.COM"):
        code = tables.readback(disk, name) if name == "BYE.COM" else (work / name).read_bytes()
        expected.extend([f"owner {gate} 00", f"entry F1A7 {gate} {code[:16].hex().upper()}"])
        if name == "XSUB.COM":
            expected.extend(f"test {pc} C6 {gate}" for pc in ("015B", "015D", "0179"))
        if name == "IN42.COM":
            expected.extend([f"input F1A7 {gate} 20", "returned 6 4D414E55414C"])
        if name != "BYE.COM":
            expected.append(f"warm F1A7 {gate}")
    trace_file = work / "submit.trace"
    if trace_file.read_text().splitlines() != expected:
        raise AssertionError(f"unexpected {gate} installation path")
    return dict(report, gateway=gate, owner_lengths=lengths, media=media, trace_sha256=sha(trace_file),
                outcome="Xsub Already Present at 0179h, MANUAL consumed, FINAL skipped")


def metrics(image):
    rom = image / "rom"
    receipt = json.loads((rom / "rom-xip-qualification.json").read_text())
    if not receipt["protected_xip_qualified"]:
        raise ValueError("missing qualification")
    return dict(image_sha256=receipt["image_sha256"], hex_sha256=receipt["hex_sha256"],
                system_disk_sha256=receipt["system_disk_sha256"], entry=receipt["entry"],
                qualification_sha256=sha(rom / "rom-xip-qualification.json"),
                capacities={k: [v["accepted"], v["rejected"]] for k, v in
                            receipt["guest_capacity"]["cases"].items() if "accepted" in v},
                ccp_bytes=(rom / "rom-ccp.rlm").stat().st_size, pds_bytes=(rom / "rom-pds.bin").stat().st_size)


def main(out, original, suite, revision):
    build = out / "source/build"
    sim = out / "monitor/cpmsim/cpmsim"
    returning.catalog_for(suite)
    files = submit.sources(suite, build / "full692", out)
    cases = ("pair", "pair692", "full692")
    fields = lookup.layout(build / "pair", build / "ccp/ccp.lst")
    fields.update(ccp.boot.layout(build / "pair"))
    observed = lookup.observer(original, out, fields, source=submit.HEADER, callback="observe_submit")
    results = {}
    for name in cases:
        image = build / name
        current = {**lookup.layout(image, build / "ccp/ccp.lst"), **ccp.boot.layout(image)}
        if current != fields or fields["TPATOP"] != 0xd665 or fields["WARM_VECTOR"] != 0xf1a7:
            raise ValueError("unexpected protected layout")
        results[name] = dict(metrics(image), **check(image, sim, observed, files, out / name))
        print(name, "DRI SUBMIT, XSUB, native BATCHIO, active and recovered capacity PASS")
    negatives = {label: nondefault(build / "pair", sim, observed, files, out / label, profile, gate)
                 for label, profile, gate in (("minimum", 1, "D5C6"), ("maximum", 2, "D1C6"))}
    print("Minimum and maximum DRI XSUB rejections reproduced")
    report = dict(nondefault_failures=negatives, scope="Isolated D506h prototype only. No change to the D501h cumulative ledger.",
                  revision=revision, suite_revision=returning.SUITE, shift_only=metrics(build / "shift"),
                  files={name: tables.digest(data) for name, data in files.items()},
                  inputs={p.name: sha(p) for p in [Path(__file__), HERE / "active.mac", HERE / "layout.patch",
                          HERE / "resident.patch", HERE.parents[3] / "tools/prototype_cpmsim_xsub.py"]},
                  simulator_sha256=sha(sim), observed_sha256=sha(observed), original_sha256=sha(original),
                  active_bytes=51712, recovered_bytes=54272, layout=fields, runs=results)
    (out / "rom-xsub.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:4]), sys.argv[4])
