; Fixed-profile DUP support. All transfers use ordinary public BIOS vectors.
; Snapshot/restore their private context around each complete record operation.
KG_BIND:
        LD HL,KG_CID
        LD DE,KG_ID
        LD B,16
KG_IDCMP:
        LD A,(DE)
        CP (HL)
        JP NZ,KG_WRONG
        INC DE
        INC HL
        DJNZ KG_IDCMP
        RET
KG_WRONG:
        LD HL,KG_BADID
        CALL PUTS
        JP DONE
KG_RECORD:
        CALL KG_SAVE
        CALL KG_BOOTPOS
        JR NZ,KG_NORMAL
        LD A,(PASSMODE)
        CP 3
        JR Z,KG_SKIPWR
        CP 4
        JR NZ,KG_NORMAL
        CALL RECORDIO
        OR A
        JR NZ,KG_RETURN
        LD HL,RECBUF
        LD B,128
KG_ZEROCK:
        LD A,(HL)
        OR A
        JR NZ,KG_ERROR
        INC HL
        DJNZ KG_ZEROCK
KG_SKIPWR:
        XOR A
        JR KG_RETURN
KG_ERROR:
        LD A,1
        JR KG_RETURN
KG_NORMAL:
        CALL RECORDIO
KG_RETURN:
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        CALL KG_RESTORE
        POP HL
        POP DE
        POP BC
        POP AF
        OR A
        RET
KG_SAVE:
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
        LD A,(KG_BDRV)
        LD (KG_DRIVE),A
        LD HL,(KG_BDMA)
        LD (KG_DMA),HL
        LD HL,(KG_BTRK)
        LD (KG_TRACK),HL
        LD HL,(KG_BSEC)
        LD (KG_SECTOR),HL
        POP HL
        POP DE
        POP BC
        POP AF
        RET
KG_RESTORE:
        LD A,(KG_DRIVE)
        LD C,A
        LD E,0
        LD A,27
        CALL BCALL
        LD BC,(KG_DMA)
        LD A,36
        CALL BCALL
        LD BC,(KG_TRACK)
        LD A,30
        CALL BCALL
        LD BC,(KG_SECTOR)
        LD A,33
        JP BCALL
; Z only for the destination's deferred boot record during raw copy.
KG_BOOTPOS:
        LD A,(MODE)
        CP 3
        JR NZ,KG_NOTBOOT
        LD A,(KG_PENDING)
        OR A
        JR Z,KG_NOTBOOT
        LD A,(DLOG)
        LD B,A
        LD A,(DEST)
        CP B
        JR NZ,KG_NOTBOOT
        LD HL,(RECNO)
        LD A,H
        OR L
        LD HL,DCYL
        OR (HL)
        LD HL,DSIDE
        OR (HL)
        RET
KG_NOTBOOT:
        LD A,1
        OR A
        RET
KG_COPYSTART:
        XOR A
        LD (KG_PENDING),A
        LD (DCYL),A
        LD (DSIDE),A
        LD HL,0
        LD (LTRACK),HL
        LD (FIRST),HL
        LD (RECNO),HL
        LD (CACHEEND),HL
        LD A,(SOURCE)
        LD (DLOG),A
        XOR A
        LD (PASSMODE),A
        CALL KG_RECORD
        RET NZ
        LD HL,RECBUF
        LD DE,KG_BOOT
        LD BC,128
        LDIR
        LD HL,KG_ZERO
        LD DE,KG_ZERO+1
        LD BC,127
        LD (HL),0
        LDIR
        LD A,(DEST)
        LD (DLOG),A
        LD HL,KG_ZERO
        LD (CPTR),HL
        CALL KG_WRITEV
        RET NZ
        LD A,1
        LD (KG_PENDING),A
        XOR A
        RET
KG_COMMIT:
        XOR A
        LD (KG_PENDING),A
        LD (MODE),A
        LD HL,0
        LD (LTRACK),HL
        LD (FIRST),HL
        LD (RECNO),HL
        LD A,(DEST)
        LD (DLOG),A
        LD HL,KG_BOOT
        LD (CPTR),HL
        JP KG_WRITEV
; Complete write and independent read-back. CPTR points at exactly 128 bytes.
KG_WRITEV:
        LD A,3
        LD (PASSMODE),A
        CALL KG_RECORD
        RET NZ
        XOR A
        LD (PASSMODE),A
        LD HL,0
        LD (CACHEEND),HL
        CALL KG_RECORD
        RET NZ
        LD HL,(CPTR)
        LD DE,RECBUF
        LD B,128
KG_COMPARE:
        LD A,(DE)
        CP (HL)
        RET NZ
        INC HL
        INC DE
        DJNZ KG_COMPARE
        XOR A
        RET
; Logical initialization of already formatted B: media. File data is retained.
KG_INIT:
        XOR A
        LD (MODE),A
        LD (KG_PENDING),A
        LD C,25
        CALL BDOS
        OR A
        JP NZ,KG_INITBAD
        LD E,0FFH
        LD C,32
        CALL BDOS
        OR A
        JP NZ,KG_INITBAD
        LD HL,KG_TITLE
        CALL HEADER
        LD HL,DFASK
        CALL ASKDRV
        CP 0FFH
        JP Z,DMAIN
        CP 1
        JP NZ,DPROTECT
        LD (DLOG),A
        LD HL,0
        LD (FIRST),HL
        LD (CACHEEND),HL
        LD HL,39
        LD (LTRACK),HL
        LD HL,KP_SPT-1
        LD (RECNO),HL
        LD A,0
        LD (PASSMODE),A
        CALL KG_RECORD
        JP NZ,KG_INITFAIL
        LD HL,KG_OFF
        LD (LTRACK),HL
        LD HL,0
        LD (RECNO),HL
        LD (CACHEEND),HL
        LD B,16
KG_PREFLIGHT:
        PUSH BC
        CALL KG_RECORD
        POP BC
        JP NZ,KG_INITFAIL
        LD HL,(RECNO)
        INC HL
        LD (RECNO),HL
        DJNZ KG_PREFLIGHT
        LD HL,KG_WARN
        CALL PUTS
        CALL DP_ASK
        CP 'Y'
        JP NZ,DMAIN
        LD HL,KG_ZERO
        LD DE,KG_ZERO+1
        LD BC,127
        LD (HL),0
        LDIR
        LD HL,KG_ZERO
        LD (CPTR),HL
        LD HL,0
        LD (LTRACK),HL
        LD (RECNO),HL
        CALL KG_WRITEV
        JP NZ,KG_INITFAIL
        LD HL,KG_ZERO
        LD DE,KG_ZERO+1
        LD BC,127
        LD (HL),0E5H
        LDIR
        LD HL,KG_OFF
        LD (LTRACK),HL
        LD B,16
KG_DIRECTORY:
        PUSH BC
        CALL KG_WRITEV
        POP BC
        JP NZ,KG_INITFAIL
        LD HL,(RECNO)
        INC HL
        LD (RECNO),HL
        DJNZ KG_DIRECTORY
        LD C,13
        CALL BDOS
        LD HL,KG_INITOK
        JP DREPORT
KG_INITBAD:
        LD HL,KG_USAGE
        JP DREPORT
KG_INITFAIL:
        LD HL,KG_FAILMSG
        JP DREPORT
KG_COPYFAIL:
        LD HL,STOPMSG
        JP DREPORT
KG_ID: DB BP_ID0,BP_ID1,BP_ID2,BP_ID3,BP_ID4,BP_ID5,BP_ID6,BP_ID7
       DB BP_ID8,BP_ID9,BP_ID10,BP_ID11,BP_ID12,BP_ID13,BP_ID14,BP_ID15
KG_BADID: DB 'DUP requires the matching Kaypro system.',13,10,0
KG_TITLE: DB 'Initialize a preformatted Kaypro disk',0
KG_WARN: DB 'B: must already have the matching sector format.',13,10
         DB 'Initialize B: directory and disable boot? [Y/N] ',0
KG_INITOK: DB 'KAYPRO INIT PASS: empty directory verified; boot disabled.',13,10,0
KG_USAGE: DB 'Initialize B: only from A0:.',13,10,0
KG_FAILMSG: DB 'Initialization failed; B: may be incomplete.',13,10,0
KG_FORMAT: DB 'Kaypro fixed SS/DS',0
KG_DRIVE: DB 0
KG_DMA: DW 0
KG_TRACK: DW 0
KG_SECTOR: DW 0
KG_PENDING: DB 0
KG_ZERO EQU 04000H
KG_BOOT EQU 04100H
