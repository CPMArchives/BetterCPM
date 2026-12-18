; Disposable linear mapper for 256 logical tracks of 256 records.
; Slot 0 uses the upper slice of unit 15. Unit 0 retains the system reader.
Z_MAP:  PUSH IX
        LD A,(BIO_DRIVE)
        CP 16
        JP NC,Z_BADIX
        CALL Z_DPH
        LD DE,16
        ADD HL,DE
        LD A,(HL)
        OR A
        JP Z,Z_BADIX
        CP 16
        JP NC,Z_BADIX
        LD (ZP_DRIVE),A
        OUT (10),A
        LD HL,(BIO_TRACK)
        LD DE,(BIO_SECTOR)
        LD A,H
        OR D
        JP NZ,Z_BADIX
        IF WIDE EQ 1
        ; 16,384 records per controller track, four tracks per 8 MiB slice.
        LD A,L
        AND 63
        LD D,A
        LD A,L
        RLCA
        RLCA
        AND 3
        LD L,A
        LD A,(BIO_DRIVE)
        CP 15
        JR Z,BASE0
        LD A,L
        OR 0FCH
        LD L,A
BASE0:
        ELSE
        SRL L
        RL D
        ENDIF
        INC DE
        LD A,E
        OUT (12),A
        LD A,D
        OUT (17),A
        IF WIDE EQ 0
        LD A,(BIO_DRIVE)
        OR A
        JR NZ,LOWER
        SET 7,L
LOWER:
        ENDIF
        LD A,L
        LD (ZP_TRACK),A
        LD HL,GEOM
        IF WIDE EQ 0
        LD A,(ZP_DRIVE)
        CP 15
        JR Z,FULLUNIT
        LD HL,HALFGEOM
FULLUNIT:
        ENDIF
        LD B,6
        LD C,0
SETG:   LD A,C
        OUT (18),A
        LD A,(HL)
        OUT (19),A
        INC HL
        INC C
        DJNZ SETG
        LD A,12
        OUT (18),A
        XOR A
        OUT (19),A
        POP IX
        RET
GEOM:
        IF WIDE EQ 1
        DW 256,16384,128
        ELSE
        DW 256,512,128
HALFGEOM: DW 128,512,128
        ENDIF
