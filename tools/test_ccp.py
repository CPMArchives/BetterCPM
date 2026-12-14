#!/usr/bin/env python3
"""Execute focused CCP parsing contracts from the assembled resident binary."""
from __future__ import annotations

import re
import struct
from pathlib import Path
from system_layout import LAYOUT

from test_bios import Z80, require

ROOT = Path(__file__).resolve().parents[1]
IMAGE = ROOT / "build/ccp/ccp.bin"
MODULE = ROOT / "build/ccp/ccp-inner.rlm"
LISTING = ROOT / "build/ccp/ccp.lst"
LINK_BASE = 0xBB00
# Keep the focused image below its C100h BDOS stand-in as the resident monitor
# grows.  This arbitrary relocation base is used only by the unit fixture.
BASE = 0x9000
CALLER = 0x7000


def symbol(name: str) -> int:
    matches = re.findall(rf"^([0-9a-f]{{4}})\s+.*\b{name}:",
                         LISTING.read_text(encoding="ascii"),
                         re.MULTILINE | re.IGNORECASE)
    require(matches, f"CCP listing lacks {name}")
    linked = int(matches[-1], 16)
    # The CCP is relocatable and has legitimately grown across C000h at its
    # arbitrary link origin. Focused tests must use a real safe runtime base.
    return (linked + BASE - LINK_BASE) & 0xFFFF


def cpu(bind=True) -> Z80:
    machine = Z80(b"")
    machine.mem[LAYOUT["BIOS"]+66] = 0xC9  # isolated prompt fixture: monitor reset is a no-op
    machine.mem[LAYOUT["EXTENSIONS"]+3:LAYOUT["EXTENSIONS"]+5] = bytes((0xAF, 0xC9))  # drive available
    module = MODULE.read_bytes()
    _magic, _version, header_sectors, link, size, _allocation, _entry, count = (
        struct.unpack_from("<4sBBHHHHH", module))
    payload = header_sectors * 512
    data = bytearray(module[payload:payload + size])
    delta = BASE - link
    for index in range(count):
        offset = struct.unpack_from("<H", module, 16 + index * 2)[0]
        value = int.from_bytes(data[offset:offset + 2], "little")
        data[offset:offset + 2] = ((value + delta) & 0xFFFF).to_bytes(2, "little")
    machine.mem[BASE:BASE + len(data)] = data
    from pds_layout import header
    machine.mem[LAYOUT['SYSTEM']-12:LAYOUT['SYSTEM']] = header()
    worker = (ROOT/'build/pds/worker.bin').read_bytes()
    machine.mem[0x1700:0x1700+len(worker)] = worker
    machine.sp = 0x7F00
    if bind:
        machine.setword(LAYOUT['SYSTEM']+0x8c,BASE)
        machine.ix=symbol('HF_MAIN');machine.hl=symbol('CCP_RAW')
        machine.run(0x1706,limit=20000)
        machine.run(symbol('V_INIT'),limit=20000)
        machine.a=machine.b=machine.c=machine.d=machine.e=machine.h=machine.l=machine.ix=0
        machine.z=machine.carry=False
    return machine


def call(machine: Z80, address: int) -> None:
    machine.mem[CALLER:CALLER + 4] = bytes(
        (0xCD, address & 0xFF, address >> 8, 0xC9))
    machine.run(CALLER, limit=20000)


def install_bdos(machine: Z80, code: bytes) -> None:
    address = LAYOUT["BDOS"]
    machine.mem[address:address + len(code)] = code
    machine.mem[5:8] = bytes((0xC3, address & 0xFF, address >> 8))


def main() -> None:
    # Compatibility 0020 uses the folded copy for transient tails. Keep RAW intact.
    command = b'go Test.txt tEsT.TxT'
    machine = cpu()
    install_bdos(machine, bytes((0xAF, 0xC9)))
    data = symbol("CCP_DATA")
    machine.mem[data:data+len(command)] = command
    machine.mem[symbol("CCP_COUNT")] = len(command)
    call(machine, symbol("CCP_UPPER"))
    require(bytes(machine.mem[data:data+len(command)]) == command.upper(),
            "dispatch buffer did not fold case")
    require(bytes(machine.mem[symbol("CCP_RAW"):symbol("CCP_RAW")+len(command)]) == command,
            "original command spelling was lost")
    machine.hl, machine.b = data+3, len(command)-3
    call(machine, symbol("CCP_MKTAIL"))
    tail = command[3:].upper()
    require(machine.mem[0x80] == len(tail) and bytes(machine.mem[0x81:0x81+len(tail)]) == tail,
            "GO/JUMP command tail must match the folded command")
    require(bytes(machine.mem[0x5d:0x68]) == b'TEST    TXT',
            "first default FCB was not uppercase")
    require(bytes(machine.mem[0x6d:0x78]) == b'TEST    TXT',
            "second default FCB was not uppercase")

    # POKE may borrow the saved raw tail: it reads the folded command and
    # consumes dispatch. A bad token must neither loop nor partially commit.
    for line, expected in [(b'POKE 7400 41 42 "TEXT', b'ABTEXT'),
                           (b'POKE 7400 41 G', bytes(6)),
                           (b'POKE 7400 "' + b'X'*116, b'X'*116)]:
        machine = cpu()
        install_bdos(machine, bytes((0xAF, 0xC9)))
        data = symbol("CCP_DATA")
        machine.mem[data:data+len(line)] = line
        machine.mem[symbol("CCP_COUNT")] = len(line)
        call(machine, symbol("CCP_UPPER"))
        call(machine, symbol("CCP_CORE"))
        require(machine.mem[0x7400:0x7400+len(expected)] == expected and machine.carry,
                f"POKE failed to validate and consume {line!r}")

    # A CCP-prompt Ctrl-C visibly acknowledges the key before invoking the
    # non-returning warm-boot service. Four direct-output calls avoid adding a
    # pointer to the CCP's already-full one-sector relocation directory.
    machine = cpu()
    install_bdos(machine, bytes((
        0x79, 0xB7, 0x28, 0x0C,        # LD A,C / OR A / JR Z,wboot
        0xFE, 0x02, 0xC0,              # CP 2 / RET NZ
        0x21, 0x00, 0x76, 0x34,        # INC output-call count
        0x7B, 0x32, 0x02, 0x76, 0xC9,  # record E / RET
        0x3E, 0xA5, 0x32, 0x01, 0x76, 0xC9,
    )))
    handler = symbol("CCP_EDWBOOT")
    expected = bytes((
        0x1E, ord("^"), 0x0E, 0x02, 0xCD, 0x05, 0x00,
        0x1E, ord("C"), 0x0E, 0x02, 0xCD, 0x05, 0x00,
        0x1E, 13,       0x0E, 0x02, 0xCD, 0x05, 0x00,
        0x1E, 10,       0x0E, 0x02, 0xCD, 0x05, 0x00,
    ))
    require(bytes(machine.mem[handler+3:handler+3 + len(expected)]) == expected,
            "CCP Ctrl-C acknowledgement is not ^C followed by CR/LF")
    call(machine, handler)
    require(machine.mem[0x7600] == 4 and
            machine.mem[0x7602] == 10 and
            machine.mem[0x7601] == 0xA5,
            "CCP Ctrl-C did not echo ^C/CR/LF before Function 0")

    # Stub Open as "not found" so CCP_LOAD returns after constructing its
    # private lookup FCB. This directly guards the 2026-09-01 stale-Z flag bug.
    for command, drive, expected in (
        (b"HELLO WORLD", 1, b"HELLO   COM"),
        (b"MINRET22 X", 1, b"MINRET22COM"),
        (b"A:CPX LIST", 1, b"CPX     COM"),
    ):
        machine = cpu()
        install_bdos(machine, bytes((0x3E, 0xFF, 0xC9)))
        head, shutdown = 0x8000, 0x8010
        machine.mem[head:head + 8] = (
            bytes(6) + shutdown.to_bytes(2, "little"))
        machine.mem[shutdown:shutdown + 5] = bytes(
            (0x21, 0x03, 0x76, 0x34, 0xC9))
        machine.mem[(LAYOUT["SYSTEM"] + 0x86):
                    (LAYOUT["SYSTEM"] + 0x88)] = head.to_bytes(2, "little")
        machine.mem[symbol("CCP_COUNT")] = len(command)
        start = symbol("CCP_DATA")
        machine.mem[start:start + len(command)] = command
        call(machine, symbol("CCP_LOAD"))
        fcb = symbol("CCP_FCB")
        require(machine.mem[fcb] == drive and
                bytes(machine.mem[fcb + 1:fcb + 12]) == expected,
                f"lookup FCB is wrong for {command!r}")
        require(machine.mem[0x7603] == 0 and
                machine.word(LAYOUT["SYSTEM"] + 0x86) == head,
                "missing transient shut down the live CPX chain")

    # A combined DU prefix temporarily selects its user for the file lookup,
    # encodes its drive in the loader FCB, and restores the caller's user even
    # when Open reports that the transient is absent.
    machine = cpu()
    du_bdos = bytes((
        0x79, 0xFE, 32, 0x28, 0x03, 0x3E, 0xFF, 0xC9,
        0x7B, 0xFE, 0xFF, 0x28, 0x05,
        0x32, 0x01, 0x75, 0xAF, 0xC9,
        0x3A, 0x01, 0x75, 0xC9,
    ))
    install_bdos(machine, du_bdos)
    machine.mem[0x7501] = 7
    command = b"A0:CPX LIST"
    machine.mem[symbol("CCP_COUNT")] = len(command)
    start = symbol("CCP_DATA")
    machine.mem[start:start + len(command)] = command
    call(machine, symbol("CCP_LOAD"))
    fcb = symbol("CCP_FCB")
    require(machine.mem[fcb] == 1 and
            bytes(machine.mem[fcb + 1:fcb + 12]) == b"CPX     COM" and
            machine.mem[0x7501] == 7,
            "combined DU command lookup did not encode drive and restore user")

    # History belongs to protected persistent DATA, not the reloadable CCP.
    # Store several complete variable-length commands, then retrieve both an
    # interior and newest record through the CCP's public history helpers.
    machine = cpu()
    for command in (b"DIR", b"TYPE README.TXT", b"B:", b"HELLO WORLD"):
        machine.mem[symbol("CCP_COUNT")] = len(command)
        start = symbol("CCP_DATA")
        machine.mem[start:start + len(command)] = command
        call(machine, symbol("CCP_HADD"))
    require(bytes(machine.mem[LAYOUT["HISTORY"]:(LAYOUT["HISTORY"] + 4)]) == b"BH\x01\x04",
            "persistent history header or record count is wrong")
    for index, expected in ((1, b"TYPE README.TXT"), (3, b"HELLO WORLD")):
        machine.a = index
        call(machine, symbol("CCP_HGET"))
        count = machine.mem[symbol("CCP_COUNT")]
        require(bytes(machine.mem[symbol("CCP_DATA"):symbol("CCP_DATA") + count]) == expected,
                f"persistent history retrieval failed for record {index}")

    # Invoke editing actions with an Enter-returning direct-console stub. Each
    # action flows through the real redraw/finalization path before returning.
    editor_bdos = bytes((
        0x79, 0xFE, 182, 0x20, 3, 0x3E, 1, 0xC9,  # NDR absent
        0x79, 0xFE, 6, 0x28, 0x02, 0xAF, 0xC9,
        0x3A, 0x00, 0x75, 0xC9,
    ))
    for routine, text, cursor, expected, expected_cursor in (
        ("CCP_EDWLEFT", b"ONE TWO", 7, b"ONE TWO", 4),
        ("CCP_EDWRIGHT", b"ONE TWO", 0, b"ONE TWO", 4),
        ("CCP_EDDEL", b"ABC", 1, b"AC", 1),
        ("CCP_EDBS", b"ABC", 2, b"AC", 1),
        ("CCP_EDDWORD", b"ONE  TWO X", 0, b"TWO X", 0),
        ("CCP_EDNEW", b"KEEP", 2, b"KEEP", 2),
        ("CCP_EDCLEAR", b"DISCARD", 4, b"", 0),
    ):
        machine = cpu()
        install_bdos(machine, editor_bdos)
        machine.mem[0x7500] = 13
        machine.mem[symbol("CCP_COUNT")] = len(text)
        machine.mem[symbol("CCP_EDCUR")] = cursor
        start = symbol("CCP_DATA")
        machine.mem[start:start + len(text)] = text
        call(machine, symbol(routine))
        count = machine.mem[symbol("CCP_COUNT")]
        require(bytes(machine.mem[start:start + count]) == expected and
                machine.mem[symbol("CCP_EDCUR")] == expected_cursor,
                f"editor action {routine} produced the wrong line or cursor")

    # Exercise the ordinary two-operand default-FCB parser independently of
    # disk access. The second operand is the DRI profile fixture.
    machine = cpu()
    text = b"/0012 SECOND.BIN"
    source = 0x7200
    machine.mem[source:source + len(text)] = text
    machine.hl, machine.b, machine.de = source, len(text), 0x005C
    call(machine, symbol("CCP_PFCB"))
    call(machine, symbol("CCP_PSKIP"))
    machine.de = 0x006C
    call(machine, symbol("CCP_PFCB"))
    require(bytes(machine.mem[0x006C:0x0078]) == b"\x00SECOND  BIN",
            "second default FCB is not drive-zero SECOND.BIN")

    # A bare drive operand is how tools such as Montezuma Micro MDIR request
    # another disk. A file-qualified prefix uses the same CP/M encoding.
    for text, expected in (
        (b"B:", b"\x02           "),
        (b"D:FILE.DAT", b"\x04FILE    DAT"),
        (b"P:LAST.BIN", b"\x10LAST    BIN"),
        (b"B:*.COM", b"\x02????????COM"),
        (b"AB*.D*", b"\x00AB??????D??"),
        (b"Q?.BIN", b"\x00Q?      BIN"),
    ):
        machine = cpu()
        source = 0x7200
        machine.mem[source:source + len(text)] = text
        machine.hl, machine.b, machine.de = source, len(text), 0x005C
        call(machine, symbol("CCP_PFCB"))
        require(bytes(machine.mem[0x005C:0x0068]) == expected,
                f"drive-qualified default FCB is wrong for {text!r}")

    # Model 4 LF preserves the current column. PEEK rows therefore use the
    # retained shared CR/LF string rather than a bare line feed.
    newline = symbol("CCP_NEWLINE")
    require(bytes(machine.mem[newline:newline + 3]) == b"\r\n$",
            "PEEK line separator is not CP/M CR/LF")

    # PEEK appends a fixed-position ASCII field without allocating a row
    # buffer. Printable seven-bit bytes survive; controls and high-bit bytes
    # become dots. A bounded partial row retains the omitted hex columns so
    # its ASCII field starts in the same terminal column as a full row.
    direct_output_bdos = bytes((
        0x79, 0xFE, 0x02, 0x20, 0x10,  # LD A,C / CP 2 / JR NZ,other
        0x2A, 0x00, 0x75,              # LD HL,(7500h)
        0x73, 0x23,                    # LD (HL),E / INC HL
        0x22, 0x00, 0x75,              # LD (7500h),HL
        0x01, 0x00, 0x00,              # LD BC,0 (BDOS may clobber BC)
        0x21, 0x00, 0x00,              # LD HL,0 (and HL)
        0xAF, 0xC9,                    # XOR A / RET
        0xAF, 0xC9,                    # other: XOR A / RET
    ))
    for payload, expected in (
        (bytes((0xC3, 0x03, 0x01, 0x31, 0x00, 0x05, 0x11, 0xFF,
                0xFF, 0x0E, 0x25, 0xCD, 0xBC, 0xD6, 0x0E, 0x00)),
         b"  |...1......%.....|"),
        (bytes((ord("A"), 0x1F, ord("~"), 0x80)),
         b" " * 36 + b"  |A.~.|"),
    ):
        machine = cpu()
        install_bdos(machine, direct_output_bdos)
        source, output = 0x7200, 0x7600
        machine.mem[source:source + len(payload)] = payload
        machine.mem[0x7500:0x7502] = output.to_bytes(2, "little")
        machine.mem[symbol("CCP_PROW"):symbol("CCP_PROW") + 2] = (
            source.to_bytes(2, "little"))
        machine.mem[symbol("CCP_PLEN")] = len(payload)
        machine.mem[symbol("CCP_PCOL")] = 16 - len(payload)
        call(machine, symbol("CCP_PKASCII"))
        end = int.from_bytes(machine.mem[0x7500:0x7502], "little")
        require(bytes(machine.mem[output:end]) == expected,
                f"PEEK ASCII field is wrong for {payload!r}")

    # The initial image has an empty CPX chain. Install two synthetic headers:
    # the first declines and the second claims the command. This verifies the
    # public ordering and carry contract without making a test CPX resident.
    machine = cpu()
    head, second = 0xBFC0, 0xBFC4
    decline, accept = 0x7300, 0x7310
    machine.mem[(LAYOUT["SYSTEM"] + 0x86):(LAYOUT["SYSTEM"] + 0x88)] = head.to_bytes(2, "little")
    machine.mem[head:head + 4] = (second.to_bytes(2, "little")
                                  + decline.to_bytes(2, "little"))
    machine.mem[second:second + 4] = (bytes(2)
                                      + accept.to_bytes(2, "little"))
    machine.mem[decline:decline + 2] = bytes((0xB7, 0xC9))  # OR A; RET
    machine.mem[accept:accept + 5] = bytes((0x3E, 0xA5, 0x32, 0x00, 0x74))
    machine.mem[accept + 5:accept + 7] = bytes((0x37, 0xC9))  # SCF; RET
    command = b"IF EXIST TEST"
    machine.mem[symbol("CCP_COUNT")] = len(command)
    data = symbol("CCP_DATA")
    machine.mem[data:data + len(command)] = command
    call(machine, symbol("CPX_DISPATCH"))
    require(machine.mem[0x7400] == 0xA5,
            "CPX chain did not pass a declined command to its successor")

    # Initialization walks the prospective chain in profile order and publishes
    # it only after every callback succeeds.  A later failure must shut down the
    # completed prefix in reverse order and leave the active head empty.
    def ordered_callback(expected: int, failure: int = 0) -> bytes:
        if failure:
            return bytes((
                0x3A, 0x00, 0x75,       # LD A,(7500h)
                0xFE, expected,          # CP expected
                0x20, 0x03,              # JR NZ,error
                0x3E, failure, 0xC9,     # LD A,failure / RET
                0x3E, 0xEE, 0xC9,        # error: LD A,EEh / RET
            ))
        return bytes((
            0x3A, 0x00, 0x75,           # LD A,(7500h)
            0xFE, expected,              # CP expected
            0x20, 0x06,                  # JR NZ,error
            0x3C,                        # INC A
            0x32, 0x00, 0x75,           # LD (7500h),A
            0xAF, 0xC9,                  # XOR A / RET
            0x3E, 0xEE, 0xC9,            # error: LD A,EEh / RET
        ))

    def install_lifecycle(machine: Z80, bases: list[int], fail_last: bool,
                          absent_shutdown: set[int] | None = None) -> int:
        absent = absent_shutdown or set()
        completed = range(len(bases) - 1 if fail_last else len(bases))
        shutdown_expected = {}
        final_value = len(bases) - 1 if fail_last else len(bases)
        for index in reversed(list(completed)):
            if index not in absent:
                shutdown_expected[index] = final_value
                final_value += 1
        for index, base in enumerate(bases):
            following = bases[index + 1] if index + 1 < len(bases) else 0
            init = base + 8
            shutdown = 0 if index in absent else base + 32
            machine.mem[base:base + 8] = (
                following.to_bytes(2, "little") + bytes(2) +
                init.to_bytes(2, "little") + shutdown.to_bytes(2, "little"))
            failure = 7 if fail_last and index == len(bases) - 1 else 0
            init_code = ordered_callback(index, failure)
            machine.mem[init:init + len(init_code)] = init_code
            # The failing module is excluded from rollback.  Successful
            # predecessors therefore observe values N and N+1 in reverse.
            rollback_expected = shutdown_expected.get(index, 0)
            shutdown_code = ordered_callback(rollback_expected)
            if shutdown:
                machine.mem[shutdown:shutdown + len(shutdown_code)] = shutdown_code
        machine.mem[0x004B:0x004D] = bases[0].to_bytes(2, "little")
        return final_value

    machine = cpu()
    success_chain = [0x8000, 0x8100]
    shutdown_result = install_lifecycle(machine, success_chain, False)
    call(machine, symbol("CPX_INITIALIZE"))
    require(machine.mem[0x7500] == 2 and
            machine.word(LAYOUT["SYSTEM"] + 0x86) == success_chain[0],
            "CPX initialization did not preserve order and publish atomically")
    call(machine, symbol("CPX_SHUTDOWN"))
    require(machine.mem[0x7500] == shutdown_result and
            machine.word(LAYOUT["SYSTEM"] + 0x86) == 0,
            "CPX shutdown did not run in reverse order and clear the live chain")

    machine = cpu()
    partial_chain = [0x8000, 0x8100, 0x8200]
    shutdown_result = install_lifecycle(
        machine, partial_chain, False, absent_shutdown={1})
    call(machine, symbol("CPX_INITIALIZE"))
    call(machine, symbol("CPX_SHUTDOWN"))
    require(machine.mem[0x7500] == shutdown_result and
            machine.word(LAYOUT["SYSTEM"] + 0x86) == 0,
            "CPX shutdown did not skip an absent lifecycle entry")

    machine = cpu()
    failing_chain = [0x8000, 0x8100, 0x8200]
    install_lifecycle(machine, failing_chain, True)
    try:
        call(machine, symbol("CPX_INITIALIZE"))
    except AssertionError as error:
        stack = bytes(machine.mem[machine.sp:machine.sp + 12]).hex()
        raise AssertionError(
            f"CPX rollback stopped at {machine.pc:04X}h SP={machine.sp:04X}h "
            f"log={machine.mem[0x7500]:02X} stack={stack}") from error
    require(machine.mem[0x7500] == 4 and
            machine.word(LAYOUT["SYSTEM"] + 0x86) == 0,
            "CPX initialization failure did not roll back in reverse order")

    # GO and JUMP are monitor commands, but both transfer control to TPA code
    # that may reclaim the command environment. They share the same shutdown
    # boundary as a disk-loaded transient.
    for routine, argument in (("CCP_GO", b""), ("CCP_JUMP", b"0100")):
        machine = cpu()
        install_bdos(machine, bytes((0xAF, 0xC9)))
        install_lifecycle(machine, [0x8000], False)
        call(machine, symbol("CPX_INITIALIZE"))
        machine.mem[0:3] = bytes((0xC3, 0x00, 0xF1))
        machine.mem[0xF100] = 0xC9
        machine.mem[0x0100:0x0106] = bytes(
            (0x3E, 0xA5, 0x32, 0x04, 0x76, 0xC9))
        source = 0x7200
        machine.mem[source:source + len(argument)] = argument
        machine.hl, machine.b = source, len(argument)
        call(machine, symbol(routine))
        require(machine.mem[0x7604] == 0xA5 and
                machine.mem[0x7500] == 2 and
                machine.word(LAYOUT["SYSTEM"] + 0x86) == 0,
                f"{routine} did not shut down CPXs before TPA execution")

    # Navigation syntax is owned by the CCP but its state is owned by BDOS.
    # This tiny BDOS stand-in exposes four physical drives and records current
    # drive/user state, allowing the three public forms to be checked without
    # involving a disk image.
    nav_bdos = bytes((
        0x79,                   # LD A,C
        0xFE, 14, 0x28, 0x06,  # CP 14 / JR Z,select
        0xFE, 32, 0x28, 0x0F,  # CP 32 / JR Z,user
        0xAF, 0xC9,             # XOR A / RET
        0x7B, 0xFE, 4,          # select: LD A,E / CP 4
        0x30, 0x05,             # JR NC,bad
        0x32, 0x00, 0x75,       # LD (7500h),A
        0xAF, 0xC9,             # XOR A / RET
        0x3E, 0xFF, 0xC9,       # bad: LD A,FFh / RET
        0x7B, 0xFE, 0xFF,       # user: LD A,E / CP FFh
        0x28, 0x05,             # JR Z,get-user
        0x32, 0x01, 0x75,       # LD (7501h),A
        0xAF, 0xC9,             # XOR A / RET
        0x3A, 0x01, 0x75, 0xC9  # get-user: LD A,(7501h) / RET
    ))
    machine = cpu()
    install_bdos(machine, nav_bdos)
    machine.mem[0x7500], machine.mem[0x7501] = 0, 0
    for command, drive, user in (
        (b"B:", 1, 0),
        (b"5:", 1, 5),
        (b"C31:", 2, 31),
        (b"E3:", 2, 31),       # unavailable drive must not alter either
    ):
        machine.mem[symbol("CCP_COUNT")] = len(command)
        start = symbol("CCP_DATA")
        machine.mem[start:start + len(command)] = command
        call(machine, symbol("CCP_NAVIGATE"))
        require((machine.mem[0x7500], machine.mem[0x7501]) == (drive, user),
                f"navigation state is wrong after {command!r}")

    print("CCP parsing, DU execution, navigation, monitor commands, and CPX dispatch passed")


if __name__ == "__main__":
    main()
