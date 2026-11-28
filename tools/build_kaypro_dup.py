"""Adapt the common DUP walker to fixed native Kaypro bindings and logical INIT."""
from pathlib import Path
from build_dup import expanded_source
from build_ccp import assemble
from build_z80pack_image import symbols
from checked_carriers import selected_contract
from checked_build_contract import assembly_constants
from component_build import recorded_build
from system_layout import LAYOUT as L
ROOT=Path(__file__).resolve().parents[1]


def replace_once(text,old,new):
    if text.count(old)!=1:
        raise ValueError(f'Kaypro DUP source hook changed: {old[:70]!r}')
    return text.replace(old,new,1)


@recorded_build('utility:DUP')
def build(assembler,destination):
    contract=selected_contract(assembler)
    if not contract:raise ValueError('Kaypro DUP requires its checked profile')
    from system_layout import CONTEXT
    sides=1 if CONTEXT[0]['profile']=='kaypro-ii' else 2
    bs=symbols(ROOT/'build/kaypro/bios.lst')
    text=replace_once(expanded_source(),"DB 'BDCF',5,4,4,64","DB 'BDCF',5,2,2,64")
    from utility_help import source as help_source
    from utility_versions import banner
    lines=[banner('DUP'),'  - - -',' | Kaypro disk utilities',' |',
           ' |   Usage: DUP [operation]','','   Options:',
           '     /INIT B:       Empty the directory and disable boot on B:.',
           '     /COPY A: B:    Copy and verify the complete disk; commit boot last.',
           '     /CHECK d:      Read-check A: or B: without writing.',
           '     /H /HELP       Display this help.',
           '     /VER           Display utility identification.','',
           'INIT requires A0: and matching, already formatted B: media.',
           'INIT retains old file data. It is not a physical format or secure erase.',
           'Physical /FORMAT is unavailable with this emulator disk backend.',
           'No operation opens the interactive menu.']
    assert len(lines)<=23 and max(map(len,lines))<=79
    help_text='UH_TEXT:\n'+''.join("        DB '"+line.replace("'","''")+"',13,10\n" for line in lines)+"        DB '$'\n"
    text=replace_once(text,help_source('DUP','UH_TEXT'),help_text)
    # The public binding is already cylinder-based on both fixed drives.
    a=text.index('  ; Bootstrap A counts cylinders.');b=text.index('CPCOMP:',a)
    text=text[:a]+text[b:]
    a=text.index('CPDIFF:');b=text.index('; -------------------------------------------------------------------------------\n; Destructive Confirmation',a)
    text=text[:a]+'CPDIFF: JP DUNSUP\n\n'+text[b:]
    a=text.index('  ; A cylinder-based source can be copied');b=text.index('RIOPOS:',a)
    text=text[:a]+text[b:]
    # Physical formatting is unavailable on the supplied sector-image backend.
    a=text.index('DFORMAT:');b=text.index('DPROTECT:',a)
    text=text[:a]+'DFORMAT: JP KG_INIT\n\n'+text[b:]
    text=replace_once(text,"DCFMT: DB 'FORMAT'","DCFMT: DB 'INIT'")
    text=replace_once(text,'LD DE,DCFMT\n        LD B,6','LD DE,DCFMT\n        LD B,4')
    text=text.replace('BetterCP/M 2.2 Disk Utility Program version 1.14','BetterCP/M Kaypro disk utility')
    text=text.replace('/FORMAT A:', '/INIT B:').replace('[ A ] Format a disk','[ A ] Initialize preformatted B:')
    text=text.replace('[ A - D ]','[ A - B ]').replace('[ B - D ]','[ B ]')
    for a,b in [('CP 4\n        JR NC,DCFAIL','CP 2\n        JR NC,DCFAIL'),
                ('CP 4\n        JR NC,ASKBAD','CP 2\n        JR NC,ASKBAD'),
                ('CP 4\n        JR NC,GETBAD','CP 2\n        JR NC,GETBAD'),
                ('CP 4\n        JP NC,DERR','CP 2\n        JP NC,DERR')]:text=text.replace(a,b)
    text=text.replace("DU_DLIST: DB 'ABCD?'","DU_DLIST: DB 'AB?'").replace('LD B,5\nDU_SETUP:', 'LD B,3\nDU_SETUP:')
    text=text.replace('FDBLOAD:', 'FDBLOAD: RET\nKG_OLDFDB:',1)
    text=text.replace('FDBCURNAME:', 'FDBCURNAME: LD HL,KG_FORMAT\n        JP PUTS\nKG_OLDNAME:',1)
    text=replace_once(text,'        CALL INIT\n','        CALL INIT\n        CALL KG_BIND\n')
    # The target boot record remains invalid until every surface is verified.
    needle='        CALL CRLF\n        CALL STARTDISK\n        CALL TRACKPOS'
    text=replace_once(text,needle,'        CALL CRLF\n        CALL KG_COPYSTART\n        JP NZ,KG_COPYFAIL\n        CALL STARTDISK\n        CALL TRACKPOS')
    text=replace_once(text,'        LD HL,COPYDONE\n','        CALL KG_COMMIT\n        JP NZ,KG_COPYFAIL\n        LD HL,COPYDONE\n')
    text=replace_once(text,'        CALL RECORDIO\n','        CALL KG_RECORD\n')
    text=replace_once(text,'        LD HL,(CPTR)\n        LD DE,RECBUF\n        LD B,128\n\n; -------------------------------------------------------------------------------\n; Compare Pass',
        '        CALL KG_BOOTPOS\n        JP Z,WNEXT\n        LD HL,(CPTR)\n        LD DE,RECBUF\n        LD B,128\n\n; -------------------------------------------------------------------------------\n; Compare Pass')
    text=text.replace("IOERR:  DB 13,10,'Format failed; controller status: ',0", "IOERR:  DB 13,10,'Disk I/O failed; controller status: ',0")
    backend=(ROOT/'src/platform/kaypro/dup.inc').read_text()
    defs=f'KG_CID EQU {L["BIOS"]-16}\nKG_OFF EQU {5 if sides==1 else 3}\nKP_SPT EQU {40*sides}\n'
    defs+=''.join(f'{name} EQU {bs[symbol]}\n' for name,symbol in [('KG_BDRV','BIO_DRIVE'),('KG_BDMA','BIO_DMA'),('KG_BTRK','BIO_TRACK'),('KG_BSEC','BIO_SECTOR')])
    text=text.replace('        END\n',defs+backend+'\n        END\n')
    data=assemble(assembler,assembly_constants(contract)+text,destination/'DUP.COM',destination/'dup.lst',0x100)
    if len(data)>0x3d00:raise ValueError('Kaypro DUP overlaps private stack')
    return data
