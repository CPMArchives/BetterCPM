#!/usr/bin/env python3
"""Execute the U01-U06 foundation of the compact replacement BDOS."""
from __future__ import annotations

import re
from pathlib import Path
from system_layout import LAYOUT

from test_bios import BASE as BIOS_BASE, Z80, install_drive_tables, require

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "build/bdos/bdos.bin"
LISTING = ROOT / "build/bdos/bdos.lst"
BIOS = ROOT / "build/bios/bios.bin"
BASE = LAYOUT["BDOS"]
FCB = 0x7000
FIXTURE = 0x7500
TEST_DPH = LAYOUT["TABLES"]
TEST_DPB = LAYOUT["TABLES"] + 17


def symbols() -> dict[str, int]:
    result: dict[str, int] = {}
    pattern = re.compile(r"^([0-9a-f]{4})\s+.*\s([A-Z][A-Z0-9_]*):", re.I)
    for line in LISTING.read_text(encoding="utf-8", errors="replace").splitlines():
        match = pattern.match(line)
        if match:
            result[match.group(2).upper()] = int(match.group(1), 16)
    return result


def main() -> None:
    cpu = Z80(BIOS.read_bytes())
    cpu.sp = 0xA800  # caller stack below the packed protected image
    install_drive_tables(cpu)
    # BDOS aborts through the public page-zero WBOOT jump.
    cpu.mem[0] = 0xC3
    cpu.setword(1, BIOS_BASE + 3)
    image = IMAGE.read_bytes()
    cpu.mem[BASE:BASE + len(image)] = image

    # Keep the production BIOS mapping and replace only its platform reader
    # with a deterministic 512-byte physical-sector fixture.
    read_impl = cpu.word(BIOS_BASE + 13 * 3 + 1)
    prepare = cpu.word(read_impl + 1)
    read_calls = [address for address in range(prepare, prepare + 11)
                  if cpu.mem[address] == 0xCD]
    require(len(read_calls) >= 2, "BIOS physical-read call was not found")
    platform_read = 0x7B00
    cpu.setword(read_calls[1] + 1, platform_read)
    read_success = bytes((
        0xF5, 0x3A, 0x03, 0x73, 0x3C, 0x32, 0x03, 0x73, 0xF1,
        0x32, 0x00, 0x73, 0x78, 0x32, 0x01, 0x73,
        0x79, 0x32, 0x02, 0x73,
        0x21, FIXTURE & 0xFF, FIXTURE >> 8,
        0x11, LAYOUT["MODULEBUF"] & 255, LAYOUT["MODULEBUF"] >> 8, 0x01, 0x00, 0x02,
        0xED, 0xB0, 0xAF, 0xC9,
    ))
    cpu.mem[platform_read:platform_read + len(read_success)] = read_success
    initial_sp = cpu.sp
    state = symbols()
    lowest_stack = [state["UB_STKTOP"]]
    original_push = cpu.push

    def checked_push(value: int) -> None:
        original_push(value)
        if state["UB_STACK"] - 64 <= cpu.sp < state["UB_STKTOP"]:
            lowest_stack[0] = min(lowest_stack[0], cpu.sp)
            require(cpu.sp >= state["UB_STACK"], "BDOS private stack overflow")

    cpu.push = checked_push

    def call(function: int, parameter: int = 0) -> int:
        cpu.ix = 0xA55A
        cpu.c, cpu.de = function, parameter
        cpu.run(BASE, limit=50000)
        require(cpu.sp == initial_sp, f"function {function} unbalanced stack")
        require(cpu.ix == 0xA55A, f"function {function} failed to restore IX")
        return cpu.a

    def expect_warm_restart(function: int, parameter: int) -> None:
        # Stop at the public WBOOT boundary.  The emulator campaign below
        # separately verifies that the real loader reconstructs the CCP.
        vector = bytes(cpu.mem[BIOS_BASE + 3:BIOS_BASE + 6])
        output = bytes(cpu.mem[BIOS_BASE + 12:BIOS_BASE + 15])
        # The earlier one-byte console recorder occupies the FCB address.
        # Disconnect that instrument during diagnostics, preserving the FCB.
        cpu.mem[BIOS_BASE + 12] = 0xC9
        cpu.mem[BIOS_BASE + 3:BIOS_BASE + 6] = bytes((0xC3, 0x00, 0x7A))
        cpu.mem[0x7A00:0x7A08] = bytes((0x3E, 1, 0x32, 0x10, 0x7A, 0xC3, 0xFF, 0xFF))
        cpu.mem[0x7A10] = 0
        cpu.c, cpu.de = function, parameter
        try:
            cpu.run(BASE, limit=50000)
            require(cpu.mem[0x7A10] == 1,
                    f"function {function} returned instead of entering WBOOT")
        finally:
            cpu.mem[BIOS_BASE + 3:BIOS_BASE + 6] = vector
            cpu.mem[BIOS_BASE + 12:BIOS_BASE + 15] = output
            cpu.sp = initial_sp

    # Isolate BDOS character-I/O contracts with deterministic BIOS providers.
    # Monitor hooks changed the instruction shape behind these public vectors;
    # decoding a presumed CALL operand there patched unrelated memory. Disk I/O
    # above still traverses the production BIOS mapping to its physical leaf.
    platform_const, platform_conin, platform_conout = 0x7B40, 0x7B50, 0x7B60
    conin_impl = platform_conin  # restore this provider after scripted line input
    for offset, target in ((6,platform_const),(9,platform_conin),(12,platform_conout)):
        cpu.mem[BIOS_BASE+offset:BIOS_BASE+offset+3] = bytes((0xC3,target & 255,target >> 8))
    cpu.mem[BIOS_BASE+15] = 0xC9  # independent nonblocking LIST sink
    cpu.mem[platform_const:platform_const + 2] = bytes((0xAF, 0xC9))
    require(call(11) == 0, "function 11 reported a false key")
    cpu.mem[platform_const:platform_const + 3] = bytes((0x3E, 0xFF, 0xC9))
    require(call(11) == 0xFF, "function 11 did not return the ready BIOS status")
    cpu.mem[platform_conin:platform_conin + 3] = bytes((0x3E, 0x41, 0xC9))
    require(call(6, 0xFF) == 0x41, "function 6 did not return the BIOS input byte")
    cpu.mem[platform_conout:platform_conout + 5] = bytes(
        (0x79, 0x32, 0x00, 0x70, 0xC9))
    cpu.mem[0x7000] = 0
    require(call(6, 0xB2) == 0 and cpu.mem[0x7000] == 0xB2,
            "function 6 output changed its byte")
    cpu.mem[platform_const:platform_const + 2] = bytes((0xAF, 0xC9))
    cpu.mem[state["UB_COLUMN"]] = 0
    require(call(2, ord("A")) == 0 and cpu.mem[0x7000] == ord("A") and
            cpu.mem[state["UB_COLUMN"]] == 1,
            "function 2 did not emit/count a graphic")
    call(2, 9)
    require(cpu.mem[0x7000] == ord(" ") and cpu.mem[state["UB_COLUMN"]] == 8,
            "function 2 did not expand tab")
    cpu.mem[0x7050:0x7055] = b"A\tB$Z"
    cpu.mem[state["UB_COLUMN"]] = 0
    require(call(9, 0x7050) == 0 and cpu.mem[0x7000] == ord("B") and
            cpu.mem[state["UB_COLUMN"]] == 9,
            "function 9 did not use cooked output")
    for key, output, column in ((8, 8, 8), (9, 32, 16), (13, 13, 0), (10, 10, 0)):
        cpu.mem[platform_conin:platform_conin + 3] = bytes((0x3E, key, 0xC9))
        require(call(1) == key and cpu.mem[0x7000] == output and
                cpu.mem[state["UB_COLUMN"]] == column,
                f"cooked input failed to echo layout control {key}")
    cpu.mem[3] = 0xA5
    require(call(7) == 0xA5, "function 7 did not return IOBYTE")
    require(call(8, 0x5A) == 0 and cpu.mem[3] == 0x5A,
            "function 8 did not set IOBYTE")

    # Scripted BIOS input verifies the fixed BDOS's bounded counted-line
    # buffer. Rich cursor/history editing intentionally belongs to the CCP.
    cpu.mem[0x7060:0x706A] = bytes((
        0x2A, 0x70, 0x70, 0x7E, 0x23, 0x22, 0x70, 0x70, 0xC9, 0))
    cpu.mem[BIOS_BASE + 9:BIOS_BASE + 12] = bytes((0xC3, 0x60, 0x70))

    def read_line(script: bytes, maximum: int) -> bytes:
        cpu.mem[0x8000:0x8000 + len(script)] = script
        cpu.setword(0x7070, 0x8000)
        cpu.mem[0x7200] = maximum
        call(10, 0x7200)
        return bytes(cpu.mem[0x7202:0x7202 + cpu.mem[0x7201]])

    require(read_line(b"AB\x08C\r", 8) == b"AC",
            "function 10 backspace failed")
    require(read_line(b"AB\x15C\r", 8) == b"C",
            "function 10 Ctrl-U failed")
    require(read_line(b"A\x05B\x12C\r", 8) == b"ABC",
            "function 10 Ctrl-E/Ctrl-R retention failed")
    require(read_line(b"AB\x18C\n", 8) == b"C",
            "function 10 Ctrl-X deletion failed")
    require(read_line(b"A\x03B\r", 8) == b"A\x03B",
            "function 10 noninitial Ctrl-C retention failed")
    cpu.mem[state["UB_LISTE"]] = 0
    require(read_line(b"\x10A\r", 8) == b"A" and
            cpu.mem[state["UB_LISTE"]] == 0xFF,
            "function 10 Ctrl-P printer toggle failed")
    require(read_line(b"QZ", 1) == b"Q" and cpu.word(0x7070) == 0x8001,
            "function 10 consumed beyond a full buffer")
    cpu.mem[BIOS_BASE + 9:BIOS_BASE + 12] = bytes(
        (0xC3, conin_impl & 0xFF, conin_impl >> 8))

    require(call(12) == 0x22 and cpu.hl == 0x22,
            "function 12 did not return CP/M 2.2")
    reset_result = call(13)
    require(reset_result == 0,
            f"disk reset failed: A={reset_result:02X} "
            f"valid={cpu.mem[state['UB_VALID']]} pos={cpu.mem[state['UB_ITPOS']]} "
            f"reads={cpu.mem[0x7303]} cache={cpu.mem[state['UBS_COK']]}")
    require(call(24) == 1 and cpu.hl == 1, "reset did not log drive A")
    require(call(25) == 0, "reset did not select drive A")

    call(31)
    dpb = cpu.hl
    require(dpb and cpu.word(dpb) == 80, "function 31 returned no live DPB")
    call(27)
    require(cpu.hl != 0 and cpu.hl != dpb, "function 27 returned no live ALV")

    require(call(14, 1) == 0 and call(25) == 1,
            "drive B selection failed")
    require(call(24) == 3, "drive B selection did not extend login vector")
    require(call(28) == 0 and call(29) == 2,
            "drive B software write protection failed")

    require(call(32, 7) == 7 and call(32, 0xFF) == 7,
            "user set/query failed")
    require(call(32, 0x3F) == 31 and call(32, 0xFF) == 31,
            "public user selection did not use the CP/M modulo-32 contract")
    call(32, 7)

    require(call(37, 2) == 0, "selective drive reset failed")
    require(call(24) == 1 and call(29) == 0,
            "selective reset did not clear drive B login/protection")
    require(call(14, 4) == 0xFF and call(25) == 1,
            "unavailable drive changed current drive")
    require(call(38) == 0 and call(39) == 0,
            "reserved standard functions did not return zero")
    fcbdrv = symbols()["UB_FCBDRV"]
    cpu.mem[FCB] = 0
    cpu.de = FCB
    cpu.run(fcbdrv)
    require(not cpu.carry and cpu.c == 1,
            "default FCB drive did not resolve to current drive B")
    cpu.mem[FCB] = 3
    cpu.de = FCB
    cpu.run(fcbdrv)
    require(not cpu.carry and cpu.c == 2, "explicit FCB drive did not resolve")
    cpu.mem[FCB] = 17
    cpu.de = FCB
    cpu.run(fcbdrv)
    require(cpu.carry, "invalid FCB drive was accepted")
    cpu.mem[FCB] = 5
    cpu.de = FCB
    cpu.run(fcbdrv)
    require(cpu.carry and not cpu.z,
            "unsupported drive E must reject both carry and NZ context callers")

    # Shared U05 iterator and U06 DPH-backed cache: wildcard Search First/Next
    # must retain one cursor, return containing records, and avoid rereading a
    # cached directory sector between adjacent slots.
    cpu.mem[FIXTURE:FIXTURE + 512] = bytes((0xE5,)) * 512
    cpu.mem[FIXTURE:FIXTURE + 12] = bytes((7,)) + b"ONE     COM"
    cpu.mem[FIXTURE + 32:FIXTURE + 44] = bytes((7,)) + b"TWO     COM"
    cpu.mem[FIXTURE + 12] = cpu.mem[FIXTURE + 44] = 0
    cpu.mem[FIXTURE + 45:FIXTURE + 64] = bytes(19)
    cpu.mem[FIXTURE + 13:FIXTURE + 16] = bytes((0x55, 2, 0x22))
    cpu.mem[FIXTURE + 16:FIXTURE + 32] = bytes(
        value for block in range(1, 9) for value in (block, 0))
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB] = 0
    cpu.mem[FCB + 1:FCB + 12] = b"???????????"
    call(32, 7)
    cpu.mem[0x7303] = 0
    cpu.run(state["UB_DIRCOUNT"])
    require(cpu.b == 32, f"directory geometry returned {cpu.b} records")
    require(call(14, 1) == 0, "reselection after failed drive selection failed")
    cpu.a = 0
    cpu.run(state["UB_DIRLOAD"], limit=10000)
    require(cpu.a == 0, f"directory cache load failed with {cpu.a:02X}")
    search_first = call(17, FCB)
    require(search_first == 0,
            f"Search First missed slot zero: A={search_first:02X} "
            f"reads={cpu.mem[0x7303]} mapped={bytes(cpu.mem[0x7300:0x7303]).hex()} "
            f"buffer={bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF'] + 13]).hex()} "
            f"pos={cpu.mem[state['UB_ITPOS']]} "
            f"cache={cpu.mem[state['UBS_COK']]} dph={cpu.word(state['UB_DPH']):04X}")
    dma = cpu.word(symbols()["UB_DMA"])
    require(bytes(cpu.mem[dma:dma + 12]) == bytes((7,)) + b"ONE     COM",
            "Search First did not copy the containing directory record")
    reads = cpu.mem[0x7303]
    require(call(18) == 1, "Search Next did not retain slot continuation")
    require(cpu.mem[0x7303] > reads,
            "Search Next reused a clean directory cache across public calls")

    # Drive-B login rebuilt its ALV through the iterator: AL0/AL1 reserve the
    # directory blocks and the live 16-bit allocation entries add blocks 1..8.
    call(27)
    alv = cpu.hl
    require(bytes(cpu.mem[alv:alv + 2]) == bytes((0xFF, 0x80)),
            f"U07 did not reconstruct reserved and file-owned allocation bits: "
            f"{bytes(cpu.mem[alv:alv + 2]).hex()} at {alv:04X}")
    cpu.de = cpu.word(state["UB_DPBC"] + 5) + 1  # first block beyond this DPB
    cpu.run(state["UB_ALMARK"])
    require(cpu.a != 0, "U07 accepted an allocation block beyond DSM")
    cpu.run(state["UB_ALFREE"])
    require(cpu.a == 0 and cpu.de == 9,
            "U07 did not find the first free allocation block")
    cpu.run(state["UB_ALMARK"])
    require(cpu.a == 0, "U07 could not reserve the selected free block")
    cpu.run(state["UB_ALFREE"])
    require(cpu.a == 0 and cpu.de == 10,
            "U07 returned a block that had just been reserved")
    cpu.run(state["UB_ALLOGIN"], limit=50000)
    require(cpu.a == 0, "U07 could not reconstruct allocation ownership")
    # Open uses the same iterator in exact-name mode, filters EX/S2 with the
    # live DPB's EXM, and activates bytes 1..31 without changing drive or CR.
    cpu.mem[FCB:FCB + 33] = bytes((0xA5,)) * 33
    cpu.mem[FCB] = 0
    cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
    cpu.mem[FCB + 12] = 0
    cpu.mem[FCB + 14] = 2
    cpu.mem[FCB + 32] = 9
    require(call(15, FCB) == 0, "Open missed an exact existing extent")
    require(cpu.mem[FCB] == 0 and cpu.mem[FCB + 32] == 9,
            "Open changed the caller's drive byte or current record")
    activated = bytearray(cpu.mem[FIXTURE + 1:FIXTURE + 32])
    activated[13] |= 0x80
    require(cpu.mem[FCB + 1:FCB + 32] == activated,
            "Open did not activate directory bytes 1..31")

    # The legacy mutation fixture below edits DIRBUF directly and counts
    # WRITE calls; it does not implement a backing disk for cache refills.
    # Isolate those filesystem tests from the new media-change layer. The
    # real-image media regression separately checks refills, CSV updates,
    # write rejection and reset. Fresh public reads were checked above.
    entry = BASE
    clear = next(a for a in range(entry, entry + 48)
                 if bytes(cpu.mem[a:a+3]) == bytes((0x32,
                    state["UBS_COK"] & 255, state["UBS_COK"] >> 8)))
    cpu.mem[clear:clear+3] = bytes(3)
    for drive in range(4):
        dpb = cpu.word(LAYOUT["TABLES"] + drive * 80 + 10)
        cpu.mem[dpb + 11:dpb + 13] = bytes(2)
    cpu.mem[state["UB_DPBC"] + 11:state["UB_DPBC"] + 13] = bytes(2)

    # Make is the first mutation client. Replace only the BIOS WRITE vector
    # with a success/count stub; mapping and cache selection remain real.
    cpu.mem[BIOS_BASE + 14 * 3:BIOS_BASE + 14 * 3 + 3] = bytes((0xC3, 0x00, 0x74))
    cpu.mem[0x7400:0x7409] = bytes((
        0x3A, 0x04, 0x73, 0x3C, 0x32, 0x04, 0x73, 0xAF, 0xC9))

    # BCPM-AUD-001: the first unsupported drive (E:, byte 5) used to leave
    # Z set, so FCTX/MCTX clients reused the previously selected drive B.
    # Exercise every unsupported byte, including all mutation entry points,
    # against a live, matching directory and an already established context.
    saved = bytes(cpu.mem)
    for drive in range(5, 256):
        if drive == ord('?'):           # documented Search First wildcard
            continue
        for function in (15, 16, 17, 19, 20, 21, 22, 23, 30, 33, 34, 35, 40):
            cpu.mem[:] = saved
            cpu.mem[FCB:FCB + 36] = bytes(36)
            cpu.mem[FCB] = drive
            cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
            cpu.mem[FCB + 17:FCB + 28] = b"RENAMED COM"
            directory = bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF'] + 512])
            reads, writes = cpu.mem[0x7303], cpu.mem[0x7304]
            require(call(function, FCB) == 0xFF,
                    f"function {function} accepted unsupported FCB drive {drive}")
            require((cpu.mem[0x7303], cpu.mem[0x7304]) == (reads, writes),
                    f"function {function} performed disk I/O for drive {drive}")
            require(bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF'] + 512]) == directory,
                    f"function {function} changed directory for drive {drive}")
    cpu.mem[:] = saved

    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"NEW     COM"
    # DRI PIP reuses this allocation-map space for its rename target.
    cpu.mem[FCB + 15:FCB + 32] = b"\x09\x50PWOLD   DA\xd4\x00\x04\x80\x09"
    made = call(22, FCB)
    require(made == 2,
            f"Make did not select the first free slot: A={made:02X} writes={cpu.mem[0x7304]} "
            f"mode={cpu.mem[state['UB_ITMODE']]} pos={cpu.mem[state['UB_ITPOS']]} "
            f"dirty={cpu.mem[state['UB_DIRTY']]}")
    require(cpu.mem[0x7304] == 1, "Make did not flush exactly one directory sector")
    require(bytes(cpu.mem[FCB + 15:FCB + 32]) == bytes(17) and
            bytes(cpu.mem[LAYOUT['DIRBUF'] + 79:LAYOUT['DIRBUF'] + 96]) == bytes(17),
            "Make published stale RC/allocation bytes from a reused FCB")
    require(bytes(cpu.mem[LAYOUT['DIRBUF'] + 64:LAYOUT['DIRBUF'] + 76]) ==
            bytes((7,)) + b"NEW     COM",
            "Make did not initialize the cached directory entry")
    require(call(22, FCB) == 0xFF and cpu.mem[0x7304] == 1,
            "Make accepted a duplicate or wrote during duplicate rejection")
    cpu.mem[FCB + 1:FCB + 12] = b"RO      COM"
    call(28)
    expect_warm_restart(22, FCB)
    require(cpu.mem[0x7304] == 1,
            "Make mutated a software write-protected drive")

    # Constrain the fixture to one directory record and verify Delete's
    # preflight/mutation passes through the same cache and iterator.
    require(call(37, 2) == 0, "could not clear drive-B write protection")
    dpb = cpu.word(state["UB_DPB"])
    cpu.mem[dpb + 7] = 3          # DRM=3: four entries, one directory record
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
    writes = cpu.mem[0x7304]
    require(call(19, FCB) == 0, "Delete missed an exact existing file")
    require(cpu.mem[LAYOUT['DIRBUF']] == 0xE5 and cpu.mem[LAYOUT['DIRBUF'] + 32] == 7,
            "Delete changed the wrong cached directory entries")
    require(cpu.mem[0x7304] == writes + 1,
            "Delete did not flush its dirty directory sector exactly once")
    require(call(19, FCB) == 0xFF,
            "Delete reported success when no matching entry remained")

    # A read-only extent found during preflight must prevent every mutation.
    cpu.mem[LAYOUT['DIRBUF']] = 7
    cpu.mem[LAYOUT['DIRBUF'] + 9] |= 0x80
    cpu.mem[FCB + 1:FCB + 12] = b"???????????"
    snapshot = bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF']+128])
    writes = cpu.mem[0x7304]
    require(call(19, FCB) == 0xFF,
            "Delete accepted a set containing a read-only extent")
    require(bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF']+128]) == snapshot and
            cpu.mem[0x7304] == writes,
            "Delete partially mutated a set rejected during preflight")

    # Rename changes all matching source extents through the same two-pass
    # path, retaining the directory attribute bits on each name/type byte.
    cpu.mem[LAYOUT['DIRBUF'] + 9] &= 0x7F
    cpu.mem[LAYOUT['DIRBUF'] + 33] |= 0x80
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"TWO     COM"
    cpu.mem[FCB + 17:FCB + 28] = b"SECOND  COM"
    writes = cpu.mem[0x7304]
    require(call(23, FCB) == 0, "Rename missed an exact existing source")
    require(bytes(value & 0x7F for value in cpu.mem[LAYOUT['DIRBUF'] + 33:LAYOUT['DIRBUF'] + 44]) ==
            b"SECOND  COM" and cpu.mem[LAYOUT['DIRBUF'] + 33] & 0x80,
            "Rename did not replace the name while preserving attributes")
    require(cpu.mem[0x7304] == writes + 1,
            "Rename did not flush its dirty directory sector exactly once")

    cpu.mem[FCB + 1:FCB + 12] = b"SECOND  COM"
    cpu.mem[FCB + 17:FCB + 28] = b"ONE     COM"
    snapshot = bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF']+128])
    writes = cpu.mem[0x7304]
    require(call(23, FCB) == 0xFF,
            "Rename accepted an already-existing target")
    require(bytes(cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF']+128]) == snapshot and
            cpu.mem[0x7304] == writes,
            "Rename mutated the directory while rejecting its target")

    # Set Attributes copies only high bits from the FCB name/type fields.
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"SECOND  COM"
    cpu.mem[FCB + 9] |= 0x80    # T1 read-only on; first-name high bit off
    tail = bytes(cpu.mem[LAYOUT['DIRBUF'] + 44:LAYOUT['DIRBUF'] + 64])
    writes = cpu.mem[0x7304]
    require(call(30, FCB) == 0, "Set Attributes missed an existing file")
    require(not cpu.mem[LAYOUT['DIRBUF'] + 33] & 0x80 and
            cpu.mem[LAYOUT['DIRBUF'] + 41] & 0x80,
            "Set Attributes did not copy the requested high bits")
    require(bytes(cpu.mem[LAYOUT['DIRBUF'] + 44:LAYOUT['DIRBUF'] + 64]) == tail,
            "Set Attributes changed extent or allocation fields")
    require(cpu.mem[0x7304] == writes + 1,
            "Set Attributes did not flush exactly one dirty sector")
    cpu.mem[FCB + 1:FCB + 12] = b"ABSENT  COM"
    writes = cpu.mem[0x7304]
    require(call(30, FCB) == 0xFF and cpu.mem[0x7304] == writes,
            "Set Attributes wrote while reporting no matching file")

    # Compute File Size reduces multiple exact-name extents to the largest
    # exclusive 128-byte record number and stores it in R0..R2.
    cpu.mem[LAYOUT['DIRBUF'] + 32 + 12] = 3
    cpu.mem[LAYOUT['DIRBUF'] + 32 + 14] = 1
    cpu.mem[LAYOUT['DIRBUF'] + 32 + 15] = 5
    cpu.mem[LAYOUT['DIRBUF'] + 64] = 7
    cpu.mem[LAYOUT['DIRBUF'] + 65:LAYOUT['DIRBUF'] + 76] = b"SECOND  COM"
    cpu.mem[LAYOUT['DIRBUF'] + 64 + 12] = 4
    cpu.mem[LAYOUT['DIRBUF'] + 64 + 14] = 1
    cpu.mem[LAYOUT['DIRBUF'] + 64 + 15] = 10
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"SECOND  COM"
    require(call(35, FCB) == 0, "Compute File Size missed existing extents")
    require(bytes(cpu.mem[FCB + 33:FCB + 36]) == bytes((0x0A, 0x12, 0x00)),
            "Compute File Size did not select the largest logical end record")
    cpu.mem[FCB + 1:FCB + 12] = b"ABSENT  COM"
    require(call(35, FCB) == 0xFF,
            "Compute File Size reported success for a missing file")

    # Function 36 must use the identical S2:EX:record conversion, taking CR
    # rather than a directory entry's RC as its low record component.
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 12] = 4
    cpu.mem[FCB + 14] = 1
    cpu.mem[FCB + 32] = 10
    require(call(36, FCB) == 0 and
            bytes(cpu.mem[FCB + 33:FCB + 36]) == bytes((0x0A, 0x12, 0x00)),
            "Set Random Record diverged from shared extent arithmetic")

    # Close uses a non-copying canonical lookup and commits a dirty FCB's
    # extent state and allocator-produced map. Conflicting owned blocks fail
    # without changing either the caller or directory.
    cpu.mem[LAYOUT['DIRBUF'] + 41] &= 0x7F
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"SECOND  COM"
    cpu.mem[FCB + 12] = 3
    cpu.mem[FCB + 14] = 1
    cpu.mem[FCB + 15] = 6
    cpu.mem[FCB + 32] = 9
    writes = cpu.mem[0x7304]
    require(call(16, FCB) == 1, "Close missed the canonical extent")
    require(cpu.mem[LAYOUT['DIRBUF'] + 32 + 15] == 6 and cpu.mem[FCB + 15] == 6,
            "Close did not commit and preserve the caller's RC")
    require(cpu.mem[0x7304] == writes + 1,
            "Close did not flush one dirty directory sector")
    cpu.mem[LAYOUT['DIRBUF'] + 32 + 16] = 8
    cpu.mem[FCB + 14] &= 0x7F
    cpu.mem[FCB + 15] = 7
    cpu.mem[FCB + 16] = 9
    writes = cpu.mem[0x7304]
    require(call(16, FCB) == 1,
            "base Close rejected an FCB requiring optional SAFEFS validation")
    require(cpu.mem[LAYOUT['DIRBUF'] + 32 + 15] == 7 and
            cpu.mem[LAYOUT['DIRBUF'] + 32 + 16] == 9 and
            cpu.mem[0x7304] == writes + 1,
            "base Close did not publish the caller's active FCB")
    cpu.mem[LAYOUT['DIRBUF'] + 32 + 16] = 8
    cpu.run(state["UB_ALLOGIN"], limit=50000)

    # Sequential Read maps CR through EXM, BSH/BLM, the 16-bit allocation map,
    # SPT/OFF and BIOS translation, transfers one record, then advances CR.
    for quarter, marker in enumerate((0x10, 0x20, 0x30, 0x40)):
        cpu.mem[FIXTURE + quarter * 128:FIXTURE + (quarter + 1) * 128] = \
            bytes((marker,)) * 128
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 12] = 0
    cpu.mem[FCB + 15] = 2
    cpu.mem[FCB + 16:FCB + 18] = bytes((1, 0))
    cpu.mem[FCB + 32] = 1
    dma = 0x7800
    call(26, dma)
    require(call(20, FCB) == 0 and cpu.mem[FCB + 32] == 2,
            "Sequential Read failed or did not advance CR")
    require(bytes(cpu.mem[dma:dma + 128]) == bytes((0x20,)) * 128,
            "Sequential Read mapped or transferred the wrong logical record")
    require(call(20, FCB) == 1,
            "Sequential Read did not report EOF when CR reached RC")

    cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF'] + 32] = bytes(32)
    cpu.mem[LAYOUT['DIRBUF']:LAYOUT['DIRBUF'] + 12] = bytes((7,)) + b"ONE     COM"
    cpu.mem[LAYOUT['DIRBUF'] + 15] = 2
    cpu.mem[LAYOUT['DIRBUF'] + 16:LAYOUT['DIRBUF'] + 18] = bytes((1, 0))
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
    cpu.mem[FCB + 33:FCB + 36] = bytes((1, 0, 0))
    cpu.mem[dma:dma + 128] = bytes(128)
    random_result = call(33, FCB)
    require(random_result == 0,
            f"Random Read failed to activate and read the decoded extent: {random_result:02X} "
            f"EX={cpu.mem[FCB+12]} S2={cpu.mem[FCB+14]} RC={cpu.mem[FCB+15]} "
            f"CR={cpu.mem[FCB+32]} AL={bytes(cpu.mem[FCB+16:FCB+20]).hex()}")
    require(cpu.mem[FCB + 12] == 0 and cpu.mem[FCB + 14] == 0x80 and
            cpu.mem[FCB + 32] == 1,
            "Random Read must leave CR at the requested record")
    require(bytes(cpu.mem[dma:dma + 128]) == bytes((0x20,)) * 128,
            "Random Read did not reuse the sequential record mapper")
    for high in (1, 4, 255):
        cpu.mem[FCB + 35] = high
        saved_fcb = bytes(cpu.mem[FCB:FCB + 36])
        for function in (33, 34, 40):
            require(call(function, FCB) == 6,
                    f"Random function {function} accepted R2={high}")
            require(bytes(cpu.mem[FCB:FCB + 36]) == saved_fcb,
                    "Out-of-range random I/O changed the FCB")

    # Sequential Write uses the same record mapper, allocating only when its
    # current map element is empty.  It advances CR and grows RC in the FCB;
    # Block ownership is published immediately for shared-ALV rebuilds;
    # Close remains responsible for publishing the final record count.
    cpu.mem[LAYOUT['DIRBUF'] + 64:LAYOUT['DIRBUF'] + 96] = bytes(32)
    cpu.mem[LAYOUT['DIRBUF'] + 64:LAYOUT['DIRBUF'] + 76] = bytes((7,)) + b"NEW     COM"
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"NEW     COM"
    cpu.mem[dma:dma + 128] = bytes((0x5A,)) * 128
    writes = cpu.mem[0x7304]
    require(call(21, FCB) == 0,
            "Sequential Write could not allocate and map its first record")
    require(cpu.word(FCB + 16) == 9 and cpu.mem[FCB + 32] == 1 and
            cpu.mem[FCB + 15] == 1,
            "Sequential Write did not install its allocation or advance CR/RC")
    require(cpu.mem[0x7304] == writes + 2,
            "new allocation must publish ownership and write its first record")
    require(cpu.word(LAYOUT['DIRBUF'] + 64 + 16) == 9 and
            cpu.mem[LAYOUT['DIRBUF'] + 64 + 15] == 0 and
            not cpu.mem[FCB + 14] & 0x80,
            "allocation publication must retain the unclosed record count")
    writes = cpu.mem[0x7304]
    require(call(21, FCB) == 0 and cpu.word(FCB + 16) == 9 and
            cpu.mem[0x7304] == writes + 1,
            "Sequential Write reallocated an existing block")
    writes = cpu.mem[0x7304]
    close_result = call(16, FCB)
    require(close_result == 2 and cpu.word(LAYOUT['DIRBUF'] + 64 + 16) == 9 and
            cpu.mem[LAYOUT['DIRBUF'] + 64 + 15] == 2,
            f"Close did not publish allocator-produced map and record state: "
            f"A={close_result:02X} dir={bytes(cpu.mem[LAYOUT['DIRBUF']+64:LAYOUT['DIRBUF']+96]).hex()}")
    require(cpu.mem[0x7304] == writes + 1 and cpu.mem[FCB + 14] & 0x80,
            "Close did not flush once and mark the active FCB clean")

    # Random Write shares both the random-record decoder and Sequential
    # Write's transfer core.  Activating record one of the existing extent
    # must reuse block one rather than allocate another block.
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
    cpu.mem[FCB + 33:FCB + 36] = bytes((1, 0, 0))
    writes = cpu.mem[0x7304]
    require(call(34, FCB) == 0 and cpu.word(FCB + 16) == 1,
            "Random Write did not activate and reuse the decoded extent")
    require(cpu.mem[FCB + 12] == 0 and cpu.mem[FCB + 14] == 0 and
            cpu.mem[FCB + 32] == 1 and cpu.mem[FCB + 15] == 2,
            "Random Write diverged from shared decode/write bookkeeping")
    require(cpu.mem[0x7304] == writes + 1,
            "Random Write did not issue exactly one physical write")

    # A random write to a missing extent creates it through the same free-entry
    # service as Make. A sequential write at CR=128 then closes that dirty
    # extent, advances, creates the next extent, and continues there.
    cpu.mem[LAYOUT['DIRBUF'] + 32] = 0xE5
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"NEW     COM"
    cpu.mem[FCB + 33:FCB + 36] = bytes((128, 0, 0))
    writes = cpu.mem[0x7304]
    require(call(34, FCB) == 0 and cpu.mem[FCB + 12] == 1 and
            cpu.mem[FCB + 32] == 0,
            "Random Write did not create and use a missing extent")
    require(cpu.mem[0x7304] == writes + 3,
            "missing-extent Random Write must create, reserve, and transfer")
    extent1 = [offset for offset in range(0, 128, 32)
               if bytes(cpu.mem[LAYOUT['DIRBUF'] + offset + 1:LAYOUT['DIRBUF'] + offset + 12]) ==
               b"NEW     COM" and cpu.mem[LAYOUT['DIRBUF'] + offset + 12] == 1]
    require(len(extent1) == 1, "Random Write did not publish extent one")
    cpu.mem[FCB + 32] = 128
    writes = cpu.mem[0x7304]
    rollover_result = call(21, FCB)
    require(rollover_result == 0 and cpu.mem[FCB + 12] == 2 and
            cpu.mem[FCB + 32] == 1,
            f"Sequential Write did not roll over into a new extent: "
            f"A={rollover_result:02X} EX={cpu.mem[FCB+12]} "
            f"S2={cpu.mem[FCB+14]:02X} CR={cpu.mem[FCB+32]} RC={cpu.mem[FCB+15]} "
            f"RB={cpu.mem[state['UB_RBNO']]} AL={bytes(cpu.mem[FCB+16:FCB+24]).hex()} "
            f"AV={bytes(cpu.mem[alv:alv+8]).hex()}")
    require(cpu.mem[0x7304] == writes + 4,
            "extent rollover must close, create, reserve, and transfer")
    extent2 = [offset for offset in range(0, 128, 32)
               if bytes(cpu.mem[LAYOUT['DIRBUF'] + offset + 1:LAYOUT['DIRBUF'] + offset + 12]) ==
               b"NEW     COM" and cpu.mem[LAYOUT['DIRBUF'] + offset + 12] == 2]
    require(len(extent2) == 1, "Sequential Write did not publish extent two")

    # Function 40 uses the same Random Write path, but a newly allocated map
    # element first receives a complete zero-filled block.  This fixture has
    # BLM=15, so the initializer performs 16 writes plus the requested one.
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"ONE     COM"
    cpu.mem[FCB + 33:FCB + 36] = bytes((16, 0, 0))
    writes = cpu.mem[0x7304]
    zero_result = call(40, FCB)
    require(zero_result == 0 and cpu.word(FCB + 18) == 12,
            f"zero-fill Random Write did not allocate its target block: "
            f"A={zero_result:02X} AL={bytes(cpu.mem[FCB+16:FCB+22]).hex()} "
            f"CR={cpu.mem[FCB+32]} RC={cpu.mem[FCB+15]} writes={cpu.mem[0x7304]-writes}")
    require(cpu.mem[FCB + 32] == 16 and cpu.mem[FCB + 15] == 17,
            "zero-fill Random Write did not retain its target record")
    require(cpu.mem[0x7304] == writes + 18,
            "zero-fill must reserve, initialize one block, and write the record")
    require(cpu.mem[state["UBS_COK"]] == 0,
            "zero-fill scratch use left the directory cache falsely valid")
    call(28)
    writes = cpu.mem[0x7304]
    expect_warm_restart(21, FCB)
    require(cpu.mem[0x7304] == writes,
            "Sequential Write ignored software write protection")
    saved_fcb = bytes(cpu.mem[FCB:FCB + 36])
    expect_warm_restart(16, FCB)
    require(cpu.mem[0x7304] == writes and
            bytes(cpu.mem[FCB:FCB + 36]) == saved_fcb,
            "dirty Close ignored software protection or changed the FCB")
    cpu.setword(state["UB_RDONLY"], 0)
    cpu.mem[FCB:FCB + 36] = bytes(36)
    cpu.mem[FCB + 1:FCB + 12] = b"MISSING DAT"
    require(call(16, FCB) == 0xFF and cpu.mem[0x7304] == writes,
            "missing dirty Close wrote through a stale directory pointer")

    # Shared ALV storage must be rebuilt, not carried across drive contexts.
    # Give each selected drive a different synthetic allocation map.
    alvs = []
    for drive, block in ((0, 5), (1, 6), (0, 5)):
        cpu.mem[FIXTURE:FIXTURE + 512] = bytes([0xE5]) * 512
        entry = bytearray(32)
        entry[1:12] = b"OWNER   DAT"
        entry[15] = 1
        entry[16:18] = block.to_bytes(2, "little")
        cpu.mem[FIXTURE:FIXTURE + 32] = entry
        cpu.mem[state["UB_VALID"]] = 0 if not alvs else cpu.mem[state["UB_VALID"]]
        require(call(14, drive) == 0, "ALV ownership drive selection failed")
        call(27)
        alvs.append(cpu.hl)
        require(cpu.mem[cpu.hl] & 0x06 == (0x80 >> block),
                f"drive {drive} retained another drive's allocation bits")
    require(len(set(alvs)) == 1, "fixture no longer exercises shared ALV storage")
    print("shared allocation workspace rebuilt correctly across A/B/A switches")

    print(f"BDOS private stack high-water: {state['UB_STKTOP'] - lowest_stack[0]} bytes")
    print(f"unified BDOS U01-U09 foundation passed ({len(image)} bytes)")
    print("disk, directory, allocation, extent, and record-transfer mapping passed")


if __name__ == "__main__":
    main()
