; Kaypro II/IV native 80x24 mapped-video renderer.
; Native fixed-cell renderer. No terminal byte grammar is interpreted here.
        IF TYPEVT EQ 0
D_VISSET:
        RET
        ENDIF
D_PRINT:
        IF TYPEVT EQ 1
        LD A,C
        ELSE
        LD A,(D_REV)
        OR C
        ENDIF
        CALL K_CELL
        LD (HL),A
D_RIGHT:
        CALL D_GET
        IF TYPEVT EQ 1
        LD A,H
        CP 79
        RET Z
        ENDIF
        INC H
        LD A,H
        CP 80
        JR C,D_SET
        LD H,0
        JR D_NEXTROW
D_LEFT:
        CALL D_GET
        LD A,H
        OR A
        IF TYPEVT EQ 1
        RET Z
        ELSE
        JR NZ,D_PREVCOL
        OR L
        RET Z
        DEC L
        LD H,80
        ENDIF
D_PREVCOL:
        DEC H
        JR D_SET
D_TAB:
        IF TYPEVT EQ 1
        CALL D_GET
        LD A,H
        CP 72
        JP NC,D_RIGHT
        AND 0F8H
        ADD A,8
        LD H,A
        JP D_SET
        ELSE
        CALL D_RIGHT
        LD A,(CRT_COL)
        AND 7
        JR NZ,D_TAB
        RET
        ENDIF
D_DOWN:
        CALL D_GET
        IF TYPEVT EQ 1
        LD A,L
        CP 23
        RET Z
        INC L
        JR D_SET
D_LF:
        CALL D_GET
        ENDIF
D_NEXTROW:
        INC L
        LD A,L
        CP 24
        JR C,D_SET
        LD L,23
        PUSH HL
        CALL D_SCROLL
        POP HL
        JR D_SET
D_UP:
        CALL D_GET
        LD A,L
        OR A
        RET Z
        DEC L
        JR D_SET
D_HOME:
        LD HL,0
        JR D_SET
D_CR:
        CALL D_GET
        LD H,0
D_SET:
        LD A,H
        LD (CRT_COL),A
        LD A,L
        LD (CRT_ROW),A
        XOR A
        RET
D_OFF:
        XOR A
        IF TYPEVT EQ 1
        RET
        ELSE
        JR D_REVERSE
D_ON:
        LD A,128
        JR D_REVERSE
D_TOGGLE:
        LD A,(D_REV)
        XOR 128
D_REVERSE:
        LD (D_REV),A
        XOR A
        RET
        ENDIF
D_EOL:
        CALL K_CELL
        LD A,(CRT_COL)
        LD C,A
        LD A,80
        SUB C
        LD C,A
        LD B,0
        JP D_FILL
D_EOS:
        CALL D_EOL
        CALL D_GET
        LD A,23
        SUB L
        RET Z
        LD B,A
        INC L
        LD H,0
        CALL D_ADDRESS
D_EROW:
        PUSH BC
        PUSH HL
        LD BC,80
        CALL D_FILL
        POP HL
        LD DE,128
        ADD HL,DE
        POP BC
        DJNZ D_EROW
        XOR A
        RET
D_BELL:
        RET
        IF TYPEVT EQ 0
D_INSERT:
        CALL D_GET
        LD A,23
        SUB L
        JR Z,D_IBLANK
        LD B,A
        LD HL,03B4FH
        LD DE,03BCFH
D_IROW:
        PUSH BC
        LD BC,80
        LDDR
        LD BC,48
        OR A
        SBC HL,BC
        EX DE,HL
        OR A
        SBC HL,BC
        EX DE,HL
        POP BC
        DJNZ D_IROW
D_IBLANK:
        CALL D_LINE
        JR D_BLANK
D_DELETE:
        CALL D_GET
        LD A,23
        SUB L
        JR Z,D_BOTTOM
        LD B,A
        CALL D_LINE
        LD D,H
        LD E,L
        PUSH DE
        LD DE,128
        ADD HL,DE
        POP DE
        CALL D_ROWS
        JR D_BOTTOM
        ELSE
D_RSCROL:
        LD B,23
        LD HL,03B4FH
        LD DE,03BCFH
D_RROW:
        PUSH BC
        LD BC,80
        LDDR
        LD BC,48
        OR A
        SBC HL,BC
        EX DE,HL
        OR A
        SBC HL,BC
        EX DE,HL
        POP BC
        DJNZ D_RROW
        LD HL,03000H
        JR D_BLANK
        ENDIF
D_SCROLL:
        LD B,23
        LD HL,03080H
        LD DE,03000H
        CALL D_ROWS
D_BOTTOM:
        LD HL,03B80H
D_BLANK:
        LD BC,80
        JR D_FILL
; Copy only visible cells, leaving each 48-byte video gap untouched.
D_ROWS:
        PUSH BC
        LD BC,80
        LDIR
        LD BC,48
        ADD HL,BC
        EX DE,HL
        ADD HL,BC
        EX DE,HL
        POP BC
        DJNZ D_ROWS
        RET
D_LINE:
        CALL D_GET
        LD H,0
        JR D_ADDRESS
D_FILL:
        IF TYPEVT EQ 1
        LD A,32
        ELSE
        LD A,(D_REV)
        OR 32
        ENDIF
        LD (HL),A
        DEC BC
        LD A,B
        OR C
        RET Z
        LD D,H
        LD E,L
        INC DE
        LDIR
        XOR A
        RET
D_GET:
        LD A,(CRT_ROW)
        LD L,A
        LD A,(CRT_COL)
        LD H,A
        RET
K_CELL:
        PUSH AF
        CALL D_GET
        CALL D_ADDRESS
        POP AF
        RET
D_ADDRESS:
        LD E,H
        LD D,030H
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,DE
        RET
; Map low video only on a private high-memory stack. Raw input stays unmapped.
D_MAP:
        LD (D_OP),A
        LD A,I
        DI
        PUSH AF
        LD (D_SP),SP
        LD SP,D_TOP
        IN A,(01CH)
        PUSH AF
        OR 080H
        OUT (01CH),A
        LD A,(D_OP)
        CALL D_DISPATCH
        LD (D_RESULT),A
        POP AF
        OUT (01CH),A
        LD SP,(D_SP)
        POP AF
        JP PO,D_NOEI
        EI
D_NOEI:
        LD A,(D_RESULT)
        OR A
        RET
D_SP: DW 0
D_OP: DB 0
D_RESULT: DB 0
D_GUARD: DB 0A5H
D_STACK: DS 32,0
D_TOP:
