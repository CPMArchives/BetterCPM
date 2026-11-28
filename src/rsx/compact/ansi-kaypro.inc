; Kaypro ANSI fixed-cell atoms. The shared controller owns margins/wrap/SGR.
D_BELL:
D_VISSET:
D_SAVEATTR:
D_RESTATTR:
        RET
D_PRINT:
        LD A,(D_REV)
        AND 128
        OR C
        CALL K_CELL
        LD (HL),A
        XOR A
        RET
D_HOME:
        LD HL,0
        JR D_SET
D_CR:
        CALL D_GET
        LD H,0
D_SET:
        LD A,H
        LD H,L
        LD L,A
        LD (CRT_COL),HL
        XOR A
        LD (A_WRAP),A
        RET
D_OFF:
        XOR A
        JR D_REVERSE
D_ON:
        LD A,128
D_REVERSE:
        LD (D_REV),A
        XOR A
        RET
D_EOL:
        CALL K_CELL
        LD A,(CRT_COL)
        LD C,A
        LD A,80
        SUB C
        LD C,A
        LD B,0
        JR D_FILL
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
        LD BC,80
        CALL D_FILL
        LD DE,49
        ADD HL,DE
        POP BC
        DJNZ D_EROW
        XOR A
        RET
D_FILL:
        LD A,(D_REV)
        AND 128
        OR 32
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
; Region moves retain the original cursor and leave rows outside the margins.
D_SCROLL:
        CALL D_GET
        PUSH HL
        CALL K_REGION
        PUSH HL
        LD DE,128
        ADD HL,DE
        POP DE
        CALL D_ROWS
        EX DE,HL
        JR K_BLANK
D_RSCROL:
        CALL D_GET
        PUSH HL
        CALL K_REGION
        LD A,(A_BOTTOM)
        LD L,A
        LD H,0
        CALL D_ADDRESS
        LD DE,79
        ADD HL,DE
        PUSH HL
        LD DE,128
        SBC HL,DE
        POP DE
K_RROW:
        PUSH BC
        LD BC,80
        LDDR
        LD BC,48
        SBC HL,BC
        EX DE,HL
        SBC HL,BC
        EX DE,HL
        POP BC
        DJNZ K_RROW
        EX DE,HL
        LD A,L
        SUB 79
        LD L,A
K_BLANK:
        LD BC,80
        CALL D_FILL
        POP HL
        JP D_SET
K_REGION:
        LD HL,(A_TOP)
        LD A,H
        SUB L
        LD B,A
        LD H,0
        JR D_ADDRESS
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
D_GET:
        LD HL,(CRT_COL)
        LD A,H
        LD H,L
        LD L,A
        RET
K_CELL:
        PUSH AF
        CALL D_GET
        CALL D_ADDRESS
        POP AF
        RET
D_ADDRESS:
        LD A,L
        SRL A
        LD E,A
        LD A,0
        RRA
        OR H
        LD L,A
        LD A,E
        ADD A,030H
        LD H,A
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
D_OP:
D_RESULT: DB 0
D_GUARD: DB 0A5H
; Deepest mapped path uses 22 bytes; the guard and spare byte are checked.
D_STACK: DS 23,0
D_TOP:
