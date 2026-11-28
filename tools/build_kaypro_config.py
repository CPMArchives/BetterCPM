"""Bind the shared CONFIG startup/PDS/IO menus to fixed two-drive Kaypro media."""
from pathlib import Path
from build_z80pack_image import symbols
import re
from build_config import expanded_source, build_image, validate_layout
from checked_build_contract import assembly_constants
from checked_carriers import selected_contract
from config_validation import validation_record,assembly
from iobyte_config import descriptor,assembly as io_assembly
from system_layout import LAYOUT as L
ROOT=Path(__file__).resolve().parents[1]


def build(assembler,spt):
    out=ROOT/'build/utilities';out.mkdir(exist_ok=True)
    platform=ROOT/'build/kaypro';resident=(platform/'resident.bin').read_bytes()
    (out/'config-validation.inc').write_text(assembly([validation_record(resident,L['SYSTEM'],52,8,spt,physical_count=2,logical_count=2)]))
    (out/'config-iobyte.inc').write_text(io_assembly([descriptor(resident,L['SYSTEM'],(platform/'bios.lst').read_text(encoding='latin1'),spt,8)]))
    text=expanded_source().replace("DB 'BDCF',5,4,4,64","DB 'BDCF',5,2,2,64")
    # These cardinalities belong only to CONFIG's saved-resident reconstruction.
    a=text.index('SYSGEN: LD A,(CF_MODE)');b=text.index('SGTITLE:',a)
    domain=text[a:b].replace('LD BC,320','LD BC,160').replace('LD BC,24','LD BC,12')
    text=text[:a]+domain+text[b:]
    text=text.replace('        LD A,4\nSGMASK:', '        LD A,2\nSGMASK:')
    text=text.replace('        CP 4\n        JR NZ,SGLIVE','        CP 2\n        JR NZ,SGLIVE')
    # Fixed geometry: retain parsers as unsupported paths but remove editor menus.
    a=text.index('PHYSMENU:');b=text.index('RESETLOG:',a)
    labels=re.findall(r'^([A-Z][A-Z0-9_]*):',text[a:b],re.M)
    text=text[:a]+''.join(name+': JP KC_UNSUPPORTED\n' for name in labels)+text[b:]
    text=text.replace("        CP 'C'\n        JR Z,PHYSMENU",'')
    text=text.replace("        CP 'D'\n        JP Z,LOGMENU",'')
    text=text.replace("        CP 'E'\n        JP Z,EDITDRIVE",'')
    # All remaining CLI geometry paths are refused before touching work records.
    text=text.replace('        CALL INIT\n','        CALL INIT\n        CALL KC_MODE\n',1)
    a=text.index('CF_SHOW:');b=text.index('CF_SDRIVES:',a)
    part=text[a:b].replace('CP 4','CP 2')
    text=text[:a]+part+text[b:]
    a=text.index('CF_SDRIVES:');b=text.index('CF_BADMSG:',a)
    part=text[a:b].replace('CP 4','CP 2').replace('LD A,4','LD A,2').replace('LD BC,24','LD BC,12')
    text=text[:a]+part+text[b:]
    text=text.replace('FDBCURNAME:', 'FDBCURNAME: LD HL,KC_FORMAT\n        JP PUTS\nKC_OLDNAME:',1)
    text=text.replace('FDBLOAD:', 'FDBLOAD: RET\nKC_FDB_UNUSED:',1)
    # Save fields use the ordinary two-record BCST and verified cold operand.
    a=text.index('MAINMSG:');b=text.index('PHYHEAD:',a)
    menu=['[ A ] Startup command','[ B ] Cold-boot IOBYTE','[ F ] Command environment / PDS',
          '[ S ] Save configuration','Kaypro: fixed A/B geometry; Ctrl-C exits.']
    text=text[:a]+'MAINMSG:\n'+''.join("        DB '"+line+"',13,10\n" for line in menu)+'        DB 0\n'+text[b:]
    backend='''KC_MODE:
        LD A,(CF_MODE)
        CP 3
        JP Z,KC_UNSUPPORTED
        CP 4
        JP Z,KC_UNSUPPORTED
        CP 5
        JP Z,KC_UNSUPPORTED
        CP 6
        JP Z,KC_UNSUPPORTED
        CALL KC_MATCH
        RET Z
        LD HL,SGWRONGMSG
        CALL PUTS
        JP DONE
KC_MATCH:
        CALL SGDISKSET
        RET NZ
        XOR A
        LD (SGHEAD+7),A
        LD A,KC_IDREC
        LD (SGINDEX),A
        LD HL,SGDMA
        LD (SGIOBUF),HL
        XOR A
        CALL SGIO
        RET NZ
        LD HL,SGDMA+KC_IDAT
        LD DE,KC_ID
        LD B,16
KC_IDCMP:
        LD A,(DE)
        CP (HL)
        RET NZ
        INC HL
        INC DE
        DJNZ KC_IDCMP
        XOR A
        RET
KC_PDS:
        LD A,(STSTATE)
        CP 2
        RET Z
        LD HL,KC_PDSTXT
        CALL PUTS
        LD HL,STPEND+145
        LD B,3
KC_PLOOP:
        PUSH BC
        PUSH HL
        LD A,(HL)
        CALL DECOUT
        LD A,' '
        CALL PUTC
        POP HL
        INC HL
        POP BC
        DJNZ KC_PLOOP
        JP CRLF
KC_ID: DB BP_ID0,BP_ID1,BP_ID2,BP_ID3,BP_ID4,BP_ID5,BP_ID6,BP_ID7
       DB BP_ID8,BP_ID9,BP_ID10,BP_ID11,BP_ID12,BP_ID13,BP_ID14,BP_ID15
KC_PDSTXT: DB 'Saved H/M/V choices: ',0
KC_UNSUPPORTED:
        LD HL,KC_FIXED
        CALL PUTS
        JP DONE
KC_FIXED: DB 'Kaypro A/B geometry is fixed for this disk set.',13,10,0
'''
    record,within=divmod(8*128+L['BIOS']-16-L['SYSTEM'],128)
    backend=f'KC_IDREC EQU {record}\nKC_IDAT EQU {within}\n'+backend
    text=text.replace('CF_SUMMARY:\n','CF_SUMMARY:\n        CALL KC_PDS\n',1)
    backend+="KC_FORMAT: DB 'Kaypro fixed "+('SS' if spt==40 else 'DS')+"',0\n"
    text=text.replace('CF_MAIN_END:',backend+'\nCF_MAIN_END:')
    # Only the generated help domain is replaced; keep the common identification.
    a=text.index('CQ_TEXT:')
    help_lines=['CONFIG: /SHOW /STARTUP="text" /DEFAULT /IOBYTE=n',
                'No arguments: shared startup, IOBYTE and PDS menus.',
                'Kaypro A/B geometry is fixed; SYSGEN B: installs an empty disk.']
    text=text[:a]+'CQ_TEXT:\n'+''.join("        DB '"+line+"',13,10\n" for line in help_lines)+"        DB '$'\n        END\n"
    image=build_image(assembler,assembly_constants(selected_contract(assembler))+text,out)
    validate_layout(image,(out/'config.lst').read_text(encoding='latin1'))
    return [('CONFIG.COM',image),('PDSCONF.OVL',(out/'PDSCONF.OVL').read_bytes())]
