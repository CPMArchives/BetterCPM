; Private Bank 2 RAM. The stream runs entirely within one F0h request.
; E=record index for RECEIVE or total count for PACKAGE.
INBOX   EQU 0100H
IMAGE   EQU 02900H
WIDE    EQU 039H
BACKUP  EQU 04E00H

CHUNK:  LD A,E
        CP 29
        JP NC,ERROR
        CALL BYTES
        LD DE,INBOX
        ADD HL,DE
        EX DE,HL
        LD HL,WINDOW
        LD BC,128
        LDIR
        XOR A
        RET
BYTES:  LD H,A
        LD L,0
        SRL H
        RR L
        RET

; An unwrapped single large carrier occupies exactly four records.
; BRSG has a full record header. Bound the entire stream independently
; of all its contents, including any embedded record counts.
PACKAGE:
        LD A,E
        CP 30
        JP NC,ERROR
        CP 2
        JP C,ERROR
        LD (LEFT),A
        LD A,(OP)
        SUB 18
        ADD A,A
        ADD A,7
        LD (OP),A
        LD HL,INBOX
        LD DE,GROUPID
        LD B,5
        CALL MATCH
        LD A,(LEFT)
        JR Z,GROUP
        CP 4
        JP NZ,ERROR
        LD HL,INBOX
        LD DE,IMAGE
        LD BC,512
        LDIR
        JP LARGE

GROUP:  CP (HL)
        RET NZ
        CP 3
        JP C,ERROR
        DEC A
        LD (LEFT),A
        CALL BYTES
        LD B,H
        LD C,L
        LD DE,INBOX+128
        LD HL,0FFFFH
        CALL CRC16
        LD DE,(INBOX+6)
        OR A
        SBC HL,DE
        JP NZ,ERROR
        LD HL,INBOX+8
        LD B,120
        XOR A
PADDED: OR (HL)
        INC HL
        DJNZ PADDED
        RET NZ
        LD (CURSOR),HL
        ; No public projection changes during staging. Only fresh pages
        ; can be written. Save every record including pending operations.
        LD HL,CHECKSUM
        LD DE,BACKUP
        LD BC,7*STRIDE+3
        LDIR
        CALL MEMBERS
        RET Z
        LD HL,BACKUP
        LD DE,CHECKSUM
        LD BC,7*STRIDE+3
        LDIR
        JP ERROR

MEMBERS:
        XOR A
        LD (NITEMS),A
GNEXTM: LD HL,(CURSOR)
        LD DE,60
        ADD HL,DE
        LD A,(HL)
        LD C,1
        OR A
        JR NZ,SHORTM
        LD C,4
SHORTM: LD A,(LEFT)
        SUB C
        JP C,ERROR
        LD (LEFT),A
        LD A,C
        CALL BYTES
        LD B,H
        LD C,L
        LD HL,(CURSOR)
        LD DE,IMAGE
        LDIR
        LD (CURSOR),HL
        LD A,D
        CP IMAGE/256
        CALL ADDSIZE
        RET NZ
        LD HL,NITEMS
        INC (HL)
        LD A,(LEFT)
        OR A
        JR NZ,GNEXTM
        LD A,(NITEMS)
        CP 2
        JP C,ERROR
        JP VERIFY

; Cold entry and legacy management always supply exactly one record.
SINGLE: LD HL,WINDOW
        LD DE,IMAGE
        LD BC,128
        LDIR
        XOR A
ADDSIZE:
        JR NZ,LARGE
        LD HL,128
        LD A,'1'
        JR PROFILE
LARGE:  LD HL,512
        LD A,'2'
PROFILE:
        LD (BINDING),A
        LD (FILELEN),HL
        ; One extra page stores the state and any unused tail.
        INC H
        LD L,0
        LD (ALLOCATION),HL
        JP LOAD

; Physical base pages are 32h..38h for compact leaves or 39h,3Ch,...
; for extended leaves. Both use the same seven public ordinals.
ORDINAL:
        CP WIDE
        JR NC,EXTID
        SUB FIRST-1
        RET
EXTID:  SUB WIDE
        LD C,0
IDLOOP: INC C
        SUB 3
        JR NC,IDLOOP
        LD A,C
        RET
NEWPAGE:
        LD A,(FILELEN+1)
        OR A
        LD A,(SERIAL)
        JR NZ,EXTADDR
        ADD A,FIRST
        RET
EXTADDR:
        LD C,A
        ADD A,A
        ADD A,C
        ADD A,WIDE
        RET
; A=page. State immediately follows the immutable carrier.
STATEPTR:
        LD H,A
        LD L,128
        CP WIDE
        RET C
        INC H
        INC H
        LD L,0
        RET
; A=page. Adjust the complete little-endian fixup in the scratch copy.
RELOC:  LD H,A
        LD A,(ENTRYOFF)
        LD L,A
        EX DE,HL
        LD HL,(RELATIVE)
        ADD HL,DE
        EX DE,HL
        LD HL,(FIXPTR)
        LD (HL),E
        INC HL
        LD (HL),D
        RET
EQUAL:  LD A,(DE)
        CP (HL)
        RET NZ
        INC DE
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,EQUAL
        RET
GROUPID: DB 'BRSG',1
CURSOR: DW 0
LEFT:   DB 0
NITEMS: DB 0
FIXPTR: DW 0
RELATIVE: DW 0
