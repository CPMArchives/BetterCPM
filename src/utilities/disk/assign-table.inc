; D drive selector shared by writable and fixed profiles.
LDTABLE:LD HL,LDHEAD
        CALL HEADER
        XOR A
LDROW:  LD (LDLETTER),A
        CALL LFILL
        LD A,(LDLETTER)
        CALL LDLABEL
        CALL LDUNITNO
        CALL LROWINFO
        CALL CRLF
        LD A,(LDLETTER)
        INC A
        CP VDCOUNT
        JR C,LDROW
        LD HL,LDASK
        CALL PUTS
        CALL CHOICE
        CP 3
        JP Z,MAIN
        CP 'X'
        JP Z,EDITDRIVE
        SUB 'A'
        CP VDCOUNT
        JR NC,LDTABLE
        LD (LDLETTER),A
        JP LDOPEN
LDLABEL:ADD A,'A'
        PUSH AF
        LD A,'['
        CALL PUTC
        POP AF
        CALL PUTC
        LD HL,LDEND
        JP PUTS
LDEND:  DB ']  ',0
LDUNITNO:
        LD A,(LDUNIT)
        CP VDCOUNT
        LD HL,LDDASH
        JP NC,PUTS
        CP 10
        JR NC,LDNUM
        LD A,'0'
        CALL PUTC
LDNUM:  LD A,(LDUNIT)
        CALL VDDEC
        LD HL,LDGAP
        JP PUTS
LDLETTER:DB 0
LDUNIT: DB 0
LDHEAD: DB 'Disk formats',0
LDDASH: DB '--',32,32,0
LDGAP:  DB '  ',0
