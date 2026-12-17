"""Selected protected-memory addresses, shared by assemblers and host helpers."""
from pathlib import Path
import re
from build_profiles import selected_context, symbols

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/system/layout.inc"
CONTEXT = selected_context(SOURCE)
LAYOUT_TEXT = CONTEXT[1] if CONTEXT else SOURCE.read_text(encoding='ascii')
SYMBOLS = symbols(LAYOUT_TEXT)
PAIRED_XSUB = bool(re.search(r"^PL_XSUB\s+EQU\s+1\b", LAYOUT_TEXT, re.M))
CHECKED_XSUB = bool(re.search(r"^PL_XRAM\s+EQU\s+1\b", LAYOUT_TEXT, re.M))
CURRENT_ONLY = bool(re.search(r"^PL_LOCAL\s+EQU\s+1\b", LAYOUT_TEXT, re.M))
ALIASES = dict(SYSTEM="LY_SYS", BDOS="LY_BDOS", FILE="LY_FILE",
    RSX="LY_RSX", EXTENSIONS="LY_EXT", TABLES="LY_TAB", RELOADER="LY_LOAD",
    RSX_STATE="LY_RSTA", STACK_LOW="LY_STKL", STACK_TOP="LY_STKT",
    DIRBUF="LY_DIR", MODULEBUF="LY_BUF", DISK="LY_DISK", BIOS="LY_BIOS", CEILING="LY_LIMIT",
    HISTORY="LY_HIST", TPA="LY_TPA", BOOT_SECTORS="LY_SECTS", CONFIG="LY_CFG", CPX_CONTROL="LY_CPX", RAM_END="LY_RAMEND",
    RELOADER_CAPACITY="LY_RLCAP", RSX_SELECTOR="LY_RSSEL")
LAYOUT = {name: SYMBOLS[symbol] for name, symbol in ALIASES.items()}
LAYOUT.update(PDS_DESCRIPTOR=LAYOUT["SYSTEM"] + 0x80,
              PDS_DIRECTORY=LAYOUT["SYSTEM"]-12, PDS_TOP=LAYOUT["SYSTEM"], PDS_LOW=LAYOUT["HISTORY"],
              PDS_SIZE=LAYOUT["SYSTEM"] - LAYOUT["HISTORY"])

def expand_layout(text: str) -> str:
    """Inline selected generated inputs, or the unchanged canonical default."""
    text=text.replace('; @var-ccp@',(ROOT/'src/ccp/var.inc').read_text())
    for inc in ('command-record.inc','pds-directory.inc','mcl-worker.inc'):
        text = re.sub(r'^[ \t]*INCLUDE[ \t]+'+re.escape(inc)+r'[ \t]*$',
                      lambda _, inc=inc: (ROOT/'src/system'/inc).read_text(),
                      text, flags=re.M|re.I)
    if '; @mcl-runtime-fixups@' in text:
        text=text.replace('; @mcl-runtime-fixups@',(ROOT/'build/pds/mcl-fixups.inc').read_text())
        import json
        count=json.loads((ROOT/'build/pds/mcl-runtime.json').read_text())['size']
        text=text.replace('; @mcl-runtime-workspace@','        REPT '+str(count)+'\n        DB 0\n        ENDM')
    if '; @ndr-ccp@' in text:
        text = text.replace('; @ndr-ccp@', (ROOT/'src/ccp/ndr.inc').read_text(encoding='ascii'))
    if '; @ndr-lookup@' in text:
        client = (ROOT/'src/utilities/common/ndr-client.inc').read_text(encoding='ascii')
        text = text.replace('; @ndr-lookup@', client[:client.index('CN_REQUEST:')])
    if '; @ndr-client@' in text:
        text = text.replace('; @ndr-client@', (ROOT/'src/utilities/common/ndr-client.inc').read_text(encoding='ascii'))
    if '; @package-record-map@' in text:
        mapping = ((ROOT/'src/platform/trs80m2/package-map.inc').read_text()
                   if CONTEXT and CONTEXT[0]['target'] == 'trs80m2' else '')
        text = text.replace('; @package-record-map@', mapping)
    from rsx_container import constants
    text = text.replace('; @rsx-container-slots@', constants())
    from utility_versions import expand_versions
    text = expand_versions(text)
    text = re.sub(r"^\s*INCLUDE\s+layout\.inc\s*$",
                  lambda _: LAYOUT_TEXT.rstrip(),
        text, flags=re.MULTILINE | re.IGNORECASE)
    if re.search(r'^\s*INCLUDE\s+profile\.inc\s*$', text, re.MULTILINE | re.IGNORECASE):
        text = re.sub(r'^\s*INCLUDE\s+profile\.inc\s*$',
                      lambda _: CONTEXT[2].rstrip() if CONTEXT else 'BP_CHECKED EQU 0', text,
                      flags=re.MULTILINE | re.IGNORECASE)
    for name in ('checked-load.inc', 'checked-crc.inc', 'checked-identity.inc'):
        text = re.sub(r'^\s*INCLUDE\s+'+re.escape(name)+r'\s*$',
                      lambda _, name=name: (ROOT/'src/platform/z80pack'/name).read_text(encoding='ascii'),
                      text, flags=re.MULTILINE | re.IGNORECASE)
    text = re.sub(r'^\s*INCLUDE\s+private-utility\.inc\s*$',
                  lambda _: (ROOT/'src/utilities/common/private-utility.inc').read_text(),
                  text, flags=re.MULTILINE | re.IGNORECASE)
    if '; @rsx-source-parser@' in text:
        text = text.replace('; @rsx-source-parser@', (ROOT/'src/utilities/common/rsxsource.inc').read_text(encoding='ascii'))
    if '; @bounded-filespec@' in text:
        text = text.replace('; @bounded-filespec@',
            (ROOT / 'src/utilities/common/filespec.inc').read_text(encoding='ascii'))

    if '; @rcp-shared-selector@' in text:
        start = text.index('BC_DIR:')
        end = text.index('BC_FFIX:', start)
        directory = text[start:end]
        search = directory.index('  ; Search all physical directory extents.')
        directory = ((ROOT / 'src/cpx/dir-select.inc').read_text(encoding='ascii') +
                     '\nRD_SEARCH:\n' + directory[search:])
        if 'CPXBASE         EQU     00100H' not in text:
            setup_start = directory.index('        LD (BC_DARGP),HL')
            setup_end = directory.index('        JP C,BC_DBAD', setup_start)
            directory = directory[:setup_start] + '        CALL RE_VALIDATE\n' + directory[setup_end:]
            domain_start = directory.index('        LD HL,DU_MAP+16')
            domain_end = directory.index('        DJNZ RD_DOMAIN', domain_start) + len('        DJNZ RD_DOMAIN')
            directory = directory[:domain_start] + '        CALL RE_DVALID\n        JP C,BC_BDERR' + directory[domain_end:]
        directory = directory.replace('        LD      A,1                     ; stock NO FILE',
            '        CALL    RD_FILTER\n        JR      NC,BC_DSKIP\n'
            '        LD      A,1                     ; stock NO FILE', 1)
        directory = directory.replace("        ADD     A,'A'\n        CALL    BC_PCHAR\n",
            "        ADD     A,'A'\n        CALL    BC_PCHAR\n        CALL    RD_PRINTUSER\n", 1)
        # Each DU gets its own completed listing; restore the caller only at end.
        done = directory.index('BC_DDONE:')
        directory = directory[:done] + directory[done:].replace(
            '        JP      BC_DURST', '        JP      RD_NEXT', 2)
        directory = directory.replace('        LD      HL,(BC_DIREP)\n        LD      DE,10',
            '        LD      A,(OQ_LEN)\n        OR      A\n        JR      NZ,RD_VISIBLE\n'
            '        LD      HL,(BC_DIREP)\n        LD      DE,10', 1)
        directory = directory.replace('        LD      A,(BC_DCOL)\n',
            'RD_VISIBLE:\n        LD      A,(BC_DCOL)\n', 1)
        text = text[:start] + directory + text[end:]
        if 'CPXBASE         EQU     00100H' not in text:
            ren_start = text.index('BC_REN:')
            ren_end = text.index('BC_RNOQ:', ren_start)
            text = text[:ren_start] + (ROOT / 'src/cpx/ren-select.inc').read_text(encoding='ascii') + text[ren_end:]
            copy_start = text.index('BC_CPARSE:')
            copy_end = text.index('BC_COPEN:', copy_start)
            text = text[:copy_start] + (ROOT / 'src/cpx/copy-select.inc').read_text(encoding='ascii') + text[copy_end:]
            # Resident commands now use the shared selector/scanner. Keep the
            # legacy parser and wildcard driver only in transient expansions.
            text = text[:text.index('BC_COPAR:')] + text[text.index('BC_COPT:'):]
            text = text[:text.index('BC_CVALID:')] + text[text.index('; Shared bounded 8.3 validator.'):]
            text = text[:text.index('BC_WSTART:')] + text[text.index('BC_WCMP:'):]
            text = text.replace('BC_CDSAV', 'BC_DSAVE').replace('BC_CUSAV', 'BC_USAVE')
            text = text.replace('BC_CSDRV', 'RF_DRIVE').replace('BC_CSUSR', 'RF_USER')
            text = re.sub(r'^RF_DRIVE:.*COPY source drive.*\n|^RF_USER:.*COPY source user.*\n', '', text, flags=re.MULTILINE)
            text = re.sub(r'^BC_W(?:FCB|LAST|BEST|NAME):.*\n', '', text, flags=re.MULTILINE)
            text = re.sub(r'^BC_DSAVE:.*COPY saved drive.*\n|^BC_USAVE:.*COPY saved user.*\n', '', text, flags=re.MULTILINE)
            capture_start = text.index('        LD      C,25', text.index('BC_COPY:'))
            capture_end = text.index('        LD      A,B\n        OR      A', capture_start)
            text = text[:capture_start] + '        CALL RE_CAPTURE\n' + text[capture_end:]
            text = text.replace('        LD      (BC_CWILD),A\n', '')
            text = text.replace('        LD      A,(BC_MVFLAG)\n        AND     1\n        LD      (BC_MVFLAG),A\n', '')
        if 'CPXBASE         EQU     00100H' not in text:
            type_start = text.index('BC_TYPE:')
            type_end = text.index('; ================================================================================', type_start)
            text = text[:type_start] + (ROOT / 'src/cpx/type-select.inc').read_text(encoding='ascii') + '\n' + text[type_end:]
            # TYPE was the final resident caller of the legacy DU parser.
            text = text[:text.index('BC_DUSEL:')] + text[text.index('BC_BDERR:'):]
            text = text[:text.index('BC_RNOQ:')] + text[text.index('; ================================================================================', text.index('BC_RNOQ:')):]
            era_start = text.index('BC_ERA:')
            era_end = text.index('; ================================================================================', era_start)
            text = text[:era_start] + (ROOT / 'src/cpx/era-resident.inc').read_text(encoding='ascii') + '\n' + text[era_end:]
        else:
            text = text.replace('BC_ERA:                                 ; execute ERA command\n',
            'BC_ERA:                                 ; execute ERA command\n'
            '        CALL    RE_VALIDATE\n        JP      C,RE_REJECT\n', 1)
        common = ROOT / 'src/utilities/common'
        predicate = (common / 'attrselect.inc').read_text(encoding='ascii')
        predicate = predicate[:predicate.index('; Destination modification list:')]
        selector = ('DU_MAP: DS 64\nDU_WORK: DS 12\n' +
                    (common / 'duselect.inc').read_text(encoding='ascii') +
                    (common / 'operandqual.inc').read_text(encoding='ascii') + predicate +
                    (common / 'rcpselect.inc').read_text(encoding='ascii') +
                    ('\nRE_REJECT:\n        LD A,(FS_ERROR)\n        OR A\n'
                      '        JP NZ,BC_DBAD\n        JP BC_DURST\n' +
                      (ROOT / 'src/cpx/era-select.inc').read_text(encoding='ascii')
                     if 'CPXBASE         EQU     00100H' in text else ''))
        text = text.replace('; @rcp-shared-selector@', selector)

    if '; @pds-fetch@' in text:
        listing = (ROOT/'build/bios/bios.lst').read_text(errors='replace')
        address = re.search(r'^([0-9a-f]{4})[^\n]*\bM4_FETCH:', listing, re.M|re.I)
        if not address:
            raise ValueError('build Model 4 BIOS before its PDS-aware reloader')
        text = text.replace('; @pds-fetch@', 'M4_FETCH EQU 0'+address[1]+'H')
    if '; @startup-default@' in text:
        from startup_record import build as startup_record
        record=startup_record(system_base=LAYOUT['SYSTEM'])
        text=text.replace('; @startup-default@', '\n'.join(
            '        DB '+','.join(str(x) for x in record[i:i+16])
            for i in range(0,256,16)))
    order = (1,3,5,7,9,2,4,6,8,10)
    def table(start, count):
        return "\n".join(f"        DB {n//20},{n//10%2},{order[n%10]}" for n in range(start, start+count))
    return text.replace("; @resident-sector-table@", table(2, LAYOUT["BOOT_SECTORS"])) .replace(
        "; @command-sector-table@", '\n'.join(
            f'        DB {n//20*32+n//10%2*16+order[n%10]}'
            for n in range(14+LAYOUT['BOOT_SECTORS'],27+LAYOUT['BOOT_SECTORS']))).replace(
        '; @pds-sector-table@', table(8+LAYOUT['BOOT_SECTORS'],4)).replace(
        "; @reloader-sector-table@", table(2 + LAYOUT["BOOT_SECTORS"], 2)).replace(
        "; @control-sector-table@", table(4 + LAYOUT["BOOT_SECTORS"], 2)).replace(
        "; @rsx-sector-table@", table(6 + LAYOUT["BOOT_SECTORS"], 2)).replace(
        "; @rsx-validator-sector-table@", table(8 + LAYOUT["BOOT_SECTORS"], 2)).replace(
        "; @rsx-publisher-sector-table@", table(10 + LAYOUT["BOOT_SECTORS"], 2)).replace(
        "; @rsx-resolver-sector-table@", table(12 + LAYOUT["BOOT_SECTORS"], 2))
