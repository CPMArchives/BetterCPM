        INCLUDE hardware.inc
IO_COLD:
PL_INIT:
        LD A,095H
        LD (0003H),A
        XOR A
        LD (LY_RSTA),A
        LD (KP_X),A
        LD (KP_Y),A
        LD (KP_ESC),A
        LD C,28
        JP PL_CONOT
PL_CONST:
        IN A,(KP_KSTAT)
        AND 1
        RET
PL_CONIN:
        CALL PL_CONST
        JR Z,PL_CONIN
        IN A,(KP_KDATA)
        RET
PL_CURSOR:
        XOR A
        RET
; The caller can have a stack anywhere in RAM, including under the overlay.
; Save it before mapping video and run on a dedicated protected BIOS stack.
PL_CONOT:
        PUSH BC
        PUSH DE
        PUSH HL
        LD (KP_SP),SP
        LD SP,KP_STEND
        IN A,(KP_SYSTEM)
        PUSH AF
        OR 080H
        OUT (KP_SYSTEM),A
        LD A,C
        CALL KP_CHAR
        POP AF
        OUT (KP_SYSTEM),A
        LD SP,(KP_SP)
        POP HL
        POP DE
        POP BC
        RET
KP_CHAR:
        LD B,A
        LD A,(KP_ESC)
        OR A
        LD A,B
        JR Z,KP_NORMAL
        CP 32
        RET C
        SUB 32
        LD B,A
        LD A,(KP_ESC)
        DEC A
        JR Z,KP_ESC1
        DEC A
        JR Z,KP_ROW
        LD A,B
        CP 80
        RET NC
        LD (KP_X),A
        XOR A
        JR KP_ESCSET
KP_ROW:
        LD A,B
        CP 24
        RET NC
        LD (KP_Y),A
        LD A,3
        LD (KP_ESC),A
        RET
KP_ESC1:
        LD A,B
        ADD A,32
        CP '='
        LD A,2
        JR Z,KP_ESCSET
        XOR A
KP_ESCSET:
        LD (KP_ESC),A
        RET
KP_NORMAL:
        CP 27
        JR NZ,KP_CTRL
        LD A,1
        JR KP_ESCSET
KP_CTRL:
        CP 13
        JR NZ,KP_NOTCR
        XOR A
        LD (KP_X),A
        RET
KP_NOTCR:
        CP 10
        JR Z,KP_LF
        CP 8
        JR NZ,KP_NOTBS
        LD A,(KP_X)
        OR A
        RET Z
        DEC A
        LD (KP_X),A
        RET
KP_NOTBS:
        CP 12
        JR Z,KP_CLEAR
        CP 26
        JR Z,KP_CLEAR
        CP 28
        JR Z,KP_CLEAR
        CP 32
        RET C
        CALL KP_ADDR
        LD (HL),A
        LD A,(KP_X)
        INC A
        CP 80
        JR C,KP_SAVEX
        XOR A
        LD (KP_X),A
KP_LF:
        LD A,(KP_Y)
        INC A
        CP 24
        JR C,KP_SAVEY
; Video lines have 128-byte stride, with 80 visible bytes.
        LD HL,03080H
        LD DE,03000H
        LD A,23
KP_SCROLL:
        LD BC,80
        LDIR
        LD BC,48
        ADD HL,BC
        EX DE,HL
        ADD HL,BC
        EX DE,HL
        DEC A
        JR NZ,KP_SCROLL
        LD HL,03B80H
        LD B,80
KP_BLANK:
        LD (HL),' '
        INC HL
        DJNZ KP_BLANK
        LD A,23
KP_SAVEY:
        LD (KP_Y),A
        RET
KP_SAVEX:
        LD (KP_X),A
        RET
KP_CLEAR:
        LD HL,03000H
        LD D,24
KP_CLINE:
        LD B,80
KP_CCHAR:
        LD (HL),' '
        INC HL
        DJNZ KP_CCHAR
        LD BC,48
        ADD HL,BC
        DEC D
        JR NZ,KP_CLINE
        XOR A
        LD (KP_X),A
        LD (KP_Y),A
        LD (KP_ESC),A
        RET
; Preserve A while computing 3000H + y*128 + x.
KP_ADDR:
        PUSH AF
        LD A,(KP_Y)
        LD L,A
        LD H,0
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        ADD HL,HL
        LD A,(KP_X)
        LD E,A
        LD D,030H
        ADD HL,DE
        POP AF
        RET
KP_X: DB 0
KP_Y: DB 0
KP_ESC: DB 0
KP_SP: DW 0
        DS 16
KP_STEND:
        INCLUDE checked-load.inc
