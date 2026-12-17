#!/usr/bin/env python3
"""Build transient fallbacks directly from the RCP.CPX command code."""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

from build_ccp import assemble
from system_layout import expand_layout

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/cpx/rcp.mac"
BUILD = ROOT / "build/utilities"
ORIGIN = 0x0100
COMMANDS = {
    "DIR": "BC_DIR",
    "USER": "BC_USER",
    "CLS": "BC_CLR",
    "VER": "BC_VER",
    "COPY": "BC_COPY",
    "MOVE": "BC_MOVE",
}


def symbol(listing: Path, name: str) -> int:
    matches = re.findall(rf"^([0-9a-f]{{4}})\s+.*\b{name}:\s*(?:;.*)?$",
                         listing.read_text(encoding="ascii"),
                         re.MULTILINE | re.IGNORECASE)
    if not matches:
        raise SystemExit(f"RCP transient listing lacks {name}")
    return int(matches[-1], 16)


def transient(image: bytes, entry: int, check: int, banner: int) -> bytes:
    # CP/M supplies a blank-prefixed command tail. Strip its leading spaces,
    # call the very same routine used by RCP.CPX, then warm boot. Keeping the
    # complete command body is intentionally a first parity implementation;
    # later dead-code removal may reduce the files without changing behavior.
    prefix = bytes((
        0x11, banner & 0xFF, banner >> 8,
        0xCD, check & 0xFF, check >> 8,
        0x21, 0x81, 0x00,       # LD HL,0081h
        0x3A, 0x80, 0x00,       # LD A,(0080h)
        0x47,                   # LD B,A
        0x78, 0xB7, 0x28, 0x09, # skip: LD A,B / OR A / JR Z,ready
        0x7E, 0xFE, 0x20,       # LD A,(HL) / CP ' '
        0x20, 0x04,             # JR NZ,ready
        0x23, 0x05, 0x18, 0xF3, # INC HL / DEC B / JR skip
        0xCD, entry & 0xFF, entry >> 8,
        0x0E, 0x00,             # LD C,0
        0xC3, 0x05, 0x00,       # JP 0005h
    ))
    result = bytearray(image)
    result[:len(prefix)] = prefix
    return bytes(result)


def copy_source(text: str) -> str:
    """Replace only the transient COPY wildcard driver; keep CPX untouched."""
    from component_registry import load
    from component_identity import title
    from utility_versions import display_development
    row = load()['components']['utility:COPY']
    help_lines = [title('COPY', row['version'], row['revision'], development=display_development('utility:COPY')),
                  '  - - -', ' | BetterCP/M Utilities', ' | File Copying', ' |',
                  ' |   Usage: COPY source destination [options]',
                  ' |          COPY destination=source [options]', '',
                  '   Options:',
                  '     /O       Overwrite writable destination files.',
                  '     /S       Skip existing writable files (excludes /O).',
                  '     /B       Batch mode; collisions need /O or /S.',
                  '     /V       Verify copied data by reading it back.',
                  '     /BACKUP  Clear source archive flag after backup.', '',
                  '     /H /HELP Display this help.',
                  '     /VER     Display utility identification.',
                  'For detailed help, see HELP COPY']
    usage = "CT_USAGE: DB 13,10\n" + ''.join(
        ("        DB '" + line.replace("'", "''") + "',13,10\n") if line else "        DB 13,10\n" for line in help_lines)
    usage += "        DB '$'"
    from utility_help import query_source
    query = query_source(ROOT).replace('UH', 'CH')
    help_check = """CT_CHECK:
        PUSH DE
        LD HL,0081H
        LD A,(0080H)
        LD B,A
        LD DE,CT_USAGE
        CALL CH_QUERY
        POP DE
        JP C,0
        JP UV_CHECK
"""

    start = text.index("BC_WSTART:")
    end = text.index("BC_WCMP:", start)
    batch = (SOURCE.parent / "copy-batch.inc").read_text(encoding="ascii")
    text = text[:start] + batch + text[end:]
    # Only the transient accepts destination wildcards. Validation still owns
    # their legality; the batch driver owns concrete-name mapping and safety.
    old = "BC_CVDMODE:\n        XOR     A"
    assert text.count(old) == 1, "COPY wildcard hook changed"
    text = text.replace(old, "BC_CVDMODE:\n        LD      HL,(BC_COFCP)\n"
        "        LD      DE,BC_NEWFCB\n        OR      A\n        SBC     HL,DE\n"
        "        LD      A,0\n        JR      NZ,BC_CVMODE\n        INC     A", 1)
    start = text.index("BC_COPNAME:")
    end = text.index("BC_COPDONE:", start)
    text = text[:start] + "BC_COPNAME:\n" + text[end:]
    old = "        LD      A,(BC_CWILD)\n        OR      A\n        JP      NZ,BC_WSTART"
    assert text.count(old) == 1, "COPY batch entry changed"
    text = text.replace(old, "        JP      BC_WSTART", 1)
    text = re.sub(r"(?m)^(\s*)JR(\s+(?:(?:NZ|Z|NC|C),)?BC_CV\w+)", r"\1JP\2", text)
    start = text.index("BC_COPT:")
    end = text.index("BC_CVALID:", start)
    options = (SOURCE.parent / "copy-options.inc").read_text(encoding="ascii")
    text = text[:start] + options + text[end:]
    old = "        JR      Z,BC_CMAKE\n        LD      A,(BC_OVER)"
    assert text.count(old) == 1, "COPY destination-open hook changed"
    text = text.replace(old, "        JP      Z,BC_CMAKE\n        JP      CTEXIST\nCTALLOW:\n        LD      A,(BC_OVER)", 1)
    text = text.replace("destination=source [/O]", "destination=source [/O|/S] [/B] [/V]", 1)
    old = "        JP      Z,BC_CEXIST\n        LD      A,(BC_NEWFCB+9)"
    assert text.count(old) == 1, "COPY one-file overwrite entry changed"
    text = text.replace(old, "        JP      Z,BC_CEXIST\nCTYALLOW:\n        LD      A,(BC_NEWFCB+9)", 1)
    old = "        JR      Z,BCCLERR\n  ; Apply attributes"
    assert text.count(old) == 1, "COPY close verification hook changed"
    text = text.replace(old, "        JP      Z,BCCLERR\n        JP      CTVPOST\nCTVATTR:\n  ; Apply attributes", 1)
    old = "        CALL    BC_COPT\n        JP      C,BC_CSYNT\n        LD      A,B"
    assert text.count(old) == 1, "COPY option cursor hook changed"
    text = text.replace(old, "        CALL    BC_COPT\n        JP      C,BC_CSYNT\n        LD      (BC_CBASE),HL\n        LD      A,B", 1)
    old = "BC_CLOOP:                               ; cloop\n        CALL    BC_CSELS"
    assert text.count(old) == 1, "COPY transfer polling hook changed"
    text = text.replace(old, "BC_CLOOP:                               ; cloop\n        CALL    CTCHECK\n        JP      C,CTCANCEL\n        CALL    BC_CSELS", 1)
    for fcb in ("BC_FCB", "BC_NEWFCB"):
        old = "        LD      B,A\n        LD      DE," + fcb + "\n        CALL    BC_COPAR"
        assert text.count(old) == 1, "COPY operand trim hook changed"
        text = text.replace(old, "        LD      B,A\n        CALL    CTTRIM\n        JP      C,BC_CSYNT\n        LD      DE," + fcb + "\n        CALL    BC_COPAR", 1)
    # Shared set parser is linked only into COPY.COM, never into RCP/MOVE.
    start = text.index("BC_CPARSE:")
    end = text.index("BC_CSOK:", start)
    part = text[start:end].replace("CALL    BC_COPAR", "CALL    CTSCOPE", 1)
    text = text[:start] + part + text[end:]
    start = text.index("BC_CSOK:")
    end = text.index("BC_CDOK:", start)
    part = text[start:end].replace("CALL    BC_COPAR", "CALL    CTDSCOPE", 1)
    text = text[:start] + part + text[end:]
    old = "        DJNZ    BC_CATTR\n        LD      DE,BC_NEWFCB"
    assert text.count(old) == 1, "COPY destination attributes hook changed"
    text = text.replace(old, "        DJNZ    BC_CATTR\n        CALL    CTDATTR\n        LD      DE,BC_NEWFCB", 1)
    old = "        OR      A\n        JR      NZ,BCCLERR\n        XOR     A\n        LD      (BC_CMADE),A"
    assert text.count(old) == 1, "COPY metadata completion hook changed"
    text = text.replace(old, "        OR      A\n        JP      NZ,CTBMFAIL\n        XOR     A\n        LD      (BC_CMADE),A\n        CALL    CTBPOST\n        JP      C,BC_COK\n        CALL    CTR_OK", 1)
    start = text.index("BC_CFAIL:")
    end = text.index("BC_CPRINT:", start)
    text = text[:start] + (SOURCE.parent / "copy-error.inc").read_text(encoding="ascii") + text[end:]
    old = "        LD      DE,BC_NOSPACE\n        JP      BC_CFAIL\n\nBC_CCLOSE:"
    assert text.count(old) == 1, "COPY write status hook changed"
    text = text.replace(old, "        CP      2\n        LD      DE,BC_NOSPACE\n        JP      Z,BC_CFAIL\n        LD      DE,BC_WRITEERR\n        JP      BC_CFAIL\n\nBC_CCLOSE:", 1)
    old = "BC_CNOFILE:                             ; cnofile\n        LD      DE,BC_NOFILE\n        JR      BC_CPRINT"
    assert text.count(old) == 1, "COPY source-open failure hook changed"
    text = text.replace(old, "BC_CNOFILE:                             ; cnofile\n        LD      DE,BC_NOFILE\n        JP      BC_CFAIL", 1)
    text = re.sub(r"(?m)^(\s*)JR(\s+(?:(?:NZ|Z|NC|C),)?BC_C(?:PRINT|OK))", r"\1JP\2", text)
    scope = (SOURCE.parent / "copy-scope.inc").read_text(encoding="ascii")
    scope += (SOURCE.parent / "copy-report.inc").read_text(encoding="ascii")
    scope += (SOURCE.parent / "copy-backup.inc").read_text(encoding="ascii")
    scope += (SOURCE.parent / "copy-dest.inc").read_text(encoding="ascii")
    scope += (SOURCE.parent / "copy-verify.inc").read_text(encoding="ascii")
    scope += (SOURCE.parent / "copy-rename.inc").read_text(encoding="ascii")
    scope += (ROOT / "src/utilities/common/attrselect.inc").read_text(encoding="ascii")
    scope += (ROOT / "src/utilities/common/operandqual.inc").read_text(encoding="ascii")
    scope += (ROOT / "src/utilities/common/duselect.inc").read_text(encoding="ascii")
    from shared_ui import copy_ui_source
    scope += copy_ui_source()
    state = """
CT_BATCH: DB 0
CT_CHOICE: DB 0
CT_LINE: DS 48
CT_ASKM: DB ' [Destination exists. Overwrite? Y/N/O/S/R/?] $'
CT_HELPM: DB 'Y - Yes  N - No  O - Overwrite All  S - Skip All  R - Rename',13,10,'$'
CT_ABORTM: DB 13,10,'COPY ABORTED',13,10,'$'
CT_SKIP: DB 0
CT_SKIPS: DB 0
CT_FAILS: DB 0
CT_SKIPM: DB 13,10,'SKIPPED',13,10,'$'
CT_COUNT: DB 0
CT_LEFT: DB 0
CT_END: DW 0
CT_CURSOR: DW 0
CT_FULLMSG: DB 13,10,'COPY BATCH TOO LARGE',13,10,'$'
CT_NAMES: DS 64*11
CT_TARGETS: DS 64*11
CT_PATTERN: DS 11
CT_DCUR: DW 0
CTGPTR: DW 0
CTCKPTR: DW 0
CT_DONE: DB 0
CTSCAN: DB 0
CT_MAPMSG: DB 13,10,'COPY DESTINATION CONFLICT',13,10,'$'
CT_NAMEMSG: DB 13,10,'INVALID DESTINATION NAME',13,10,'$'
"""
    marker = "        .DEPHASE" if "        .DEPHASE" in text else "        END\n"
    return text.replace(marker, scope + state + usage + "\n" + help_check + query + marker, 1)


def dir_source(*, banked=False) -> str:
    """Self-contained DIR selectors with transient-only collection/reporting."""
    text = SOURCE.read_text(encoding="ascii")
    text = text.replace("CPXBASE         EQU     08000H",
                        "CPXBASE         EQU     00100H").replace(
        "        CSEG\n        .PHASE  ", "        ASEG\n        ORG     ").replace(
        "        .DEPHASE\n", "")
    text = expand_layout(text)
    text = text.replace('        LD BC,0\n        LD (RD_INDEX),BC',
                        '        LD A,(DW_MODE)\n        OR A\n        JP NZ,DW_START\n        LD BC,0\n        LD (RD_INDEX),BC', 1)
    text = text.replace('        CALL DU_NEXT\n        JP C,BC_DURST', '        CALL DU_NEXT\n        JP C,DX_FINISH', 1)
    text = text.replace('        CALL FS_PARSE\n        JP C,BC_DBAD\n',
                        '        CALL DP_PARSE\n        JP C,DP_REJECT\n', 1)
    text = text.replace('BC_DIR:\n', 'BC_DIR:\n        LD (DG_STACK),SP\n        PUSH HL\n        PUSH BC\n'
        '        XOR A\n        LD HL,DT_TOTAL\n        LD B,12\n'
        'DT_CLEAR:\n        LD (HL),A\n        INC HL\n        DJNZ DT_CLEAR\n'
        '        POP BC\n        POP HL\n', 1)
    text = text.replace('        LD C,31\n        CALL BDOS\n',
        '        LD C,31\n        CALL BDOS\n        LD (DT_DPB),HL\n', 1)
    start, end = text.index('RD_SEARCH:\n'), text.index('BC_DBAD:\n')
    text = text[:start] + (ROOT / 'src/utilities/dir-report.inc').read_text(
        encoding='ascii') + '\n' + text[end:]
    if banked:
        start = text.index('        ; Both supported platform bindings')
        end = text.index('        LD BC,0\n        LD (RD_INDEX),BC', start)
        domain = (ROOT / 'src/banked/dir-domain.inc').read_text(encoding='ascii')
        text = text[:start] + domain + text[end:]
    metrics = (ROOT / 'src/utilities/common/dirmetrics.inc').read_text(encoding='ascii')
    options = (ROOT / 'src/utilities/dir-options.inc').read_text(encoding='ascii')
    whereis = (ROOT / 'src/utilities/dir-whereis.inc').read_text(encoding='ascii')
    raw = (ROOT / 'src/utilities/common/eraraw.inc').read_text(encoding='ascii')
    raw = raw[:raw.index('; ER_WRITE:')] + raw[raw.index('ER_POS:'):]
    if banked:
        # Widen the global loop, physical-unit checks and ER_OPEN only.
        for prefix, count in (('        INC (HL)\n        LD A,(HL)', 1),
                              ('        LD A,(DW_BIND+1)', 2)):
            bound = prefix + '\n        CP 4'
            if whereis.count(bound) != count:
                raise ValueError('unexpected WHEREIS drive bounds')
            whereis = whereis.replace(bound, prefix + '\n        CP 16')
        if raw.count('ER_OPEN:\n        CP 4') != 1:
            raise ValueError('unexpected raw drive bound')
        raw = raw.replace('ER_OPEN:\n        CP 4', 'ER_OPEN:\n        CP 16')
    whereis += raw
    paging = (ROOT / 'src/utilities/dir-paging.inc').read_text(encoding='ascii')
    columns = (ROOT / 'src/utilities/dir-columns.inc').read_text(encoding='ascii')
    free = (ROOT / 'src/utilities/common/diskfree.inc').read_text(encoding='ascii')
    free += (ROOT / 'src/utilities/dir-free.inc').read_text(encoding='ascii')
    start = text.index('BC_PCHAR:')
    end = text.index('  ; DIR accepts', start)
    text = text[:start] + 'BC_PCHAR:\n        JP DG_CHAR\n\n' + text[end:]
    start = text.index('BC_PRINT:')
    end = text.index('BC_IFSPEC:', start)
    text = text[:start] + 'BC_PRINT:\n        JP DG_PRINT\n\n' + text[end:]
    hook = '''
; Transient-only selected totals over all visible physical entries.
DT_FILTER:
        CALL RD_FILTER
        RET NC
        LD A,(OQ_LEN)
        OR A
        JR NZ,DT_COUNT
        LD HL,(BC_DIREP)
        LD DE,10
        ADD HL,DE
        LD A,(HL)
        AND 80H
        LD HL,(BC_DIREP)
        RET NZ                     ; hidden SYS is not a displayed/selected file
DT_COUNT:
        LD HL,(BC_DIREP)
        LD DE,(DT_DPB)
        LD BC,DT_TOTAL
        CALL DM_ADD
        LD HL,(BC_DIREP)            ; preserve the caller's entry pointer
        SCF
        RET
DT_DPB: DW 0
DT_TOTAL: DS 12
'''
    decimal = (ROOT / 'src/cpx/copy-report.inc').read_text(encoding='ascii')
    decimal = decimal[decimal.index('CTR_DEC:\n'):decimal.index('CTR_RUN:')]
    decimal = decimal.replace('CTR_', 'DTD_')
    decimal = decimal.replace('        LD HL,(DTD_PTR)\nDTD_DIGIT:',
                              '        CALL DT_NUMPAD\n        LD HL,(DTD_PTR)\nDTD_DIGIT:')
    decimal += 'DTD_NUM: DS 4\nDTD_DIG: DS 10\nDTD_PTR: DW 0\nDT_BUFFER:\n'
    return text.replace('        END\n', hook + options + metrics + paging + columns + free + whereis + decimal + '\n        END\n', 1)


def release_banner(target=None) -> str:
    """ASCII sign-on identifying the release and its selected build target."""
    from version_metadata import rows
    release = next(row['implementation_version'] for row in rows()
                   if row['component'] == 'BetterCP/M')
    if target is None:
        import os
        from system_layout import CONTEXT
        target = CONTEXT[0]['target'] if CONTEXT else os.environ.get('BETTERCPM_IDENTITY_TARGET')
    platform = {'imsai':'IMSAI Z80', 'kaypro':'Kaypro II/IV', 'romwbw':'RomWBW', 'cromemco':'Cromemco', 'altair':'Altair', 'z80pack':'cpmsim',
                'trs80m2':'TRS-80 Model II', 'trs80gp':'TRS-80 Model 4'}.get(target)
    heading = f'BetterCP/M {release} - {platform}' if platform else 'BetterCP/M'
    width = 62
    edge = ' - - -' + ' ' * (width - 12) + '- - - '
    side = '|' + ' ' * (width - 2) + '|'
    lines = [edge, side, '|' + heading.center(width - 2) + '|']
    if not platform:
        lines.append(('Core OS ' + release).center(width).rstrip())
    lines += ['',
             'CP/M 2.2 Compatible System'.center(width).rstrip(), '',
             'Type TYPE README.TXT for more'.center(width).rstrip(),
             side, edge]
    return '\r\n' + '\r\n'.join(lines) + '\r\n'


def transient_source() -> str:
    """Prepare the shared transient body identically for both assemblers."""
    text = SOURCE.read_text(encoding="ascii")
    text = text.replace('; @rcp-shared-selector@', '')
    text = text.replace("CPXBASE         EQU     08000H",
                        "CPXBASE         EQU     00100H")
    # Banner belongs to the transient; keep RCP relocation and allocation limits.
    banner_code, banner_data = (SOURCE.parent / "ver-banner.inc").read_text(
        encoding="ascii").split("; @banner-data@\n")
    text = text.replace("BC_VERLONG:                             ; verlong\n",
                        "BC_VERLONG:                             ; verlong\n" + banner_code)
    lines = release_banner().split('\r\n')[1:-1]
    data = '\n'.join("               DB '" + line + "',13,10" if line
                     else "               DB 13,10" for line in lines)
    banner_data = banner_data.replace('; @release-banner@', data)
    text = text.replace("BC_VERSION:", banner_data + "BC_VERSION:", 1)
    from system_layout import CONTEXT
    if CONTEXT:
        text=text.replace('        JP      LY_BIOS+66', '        LD HL,(1)\n        LD DE,63\n        ADD HL,DE\n        JP (HL)')
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--assembler", type=Path,
                        default=Path("/Users/nathanael/bin/z80asm"))
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    text = transient_source()
    text = text.replace("        CSEG\n        .PHASE  ",
                        "        ASEG\n        ORG     ").replace(
                            "        .DEPHASE\n", "")
    listing = BUILD / "rcp-transient.lst"
    base = assemble(args.assembler, text, BUILD / "rcp-transient.bin",
                    listing, ORIGIN)
    for command, entry_name in COMMANDS.items():
        command_base, command_listing = base, listing
        if command == "DIR":
            command_listing = BUILD / "dir-transient.lst"
            command_base = assemble(args.assembler, dir_source(),
                                    BUILD / "dir-transient.bin", command_listing, ORIGIN)
        if command == "COPY":
            copy_text = copy_source(text)
            command_listing = BUILD / "copy-transient.lst"
            command_base = assemble(args.assembler, copy_text,
                                    BUILD / "copy-transient.bin", command_listing, ORIGIN)
        data = transient(command_base, symbol(command_listing, entry_name),
                         symbol(command_listing, "CT_CHECK" if command == "COPY" else "UV_CHECK"), symbol(command_listing, "UV_T" + command))
        output = BUILD / f"{command}.COM"
        output.write_bytes(data)
        print(f"{hashlib.sha256(data).hexdigest()}  {output.relative_to(ROOT)}")
        print(f"{command} transient bytes: {len(data)}")


if __name__ == "__main__":
    main()
