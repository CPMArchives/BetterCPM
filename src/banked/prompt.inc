; PROMPT is a CPX in the default command profile. The template and the
; rendered line are separate. The editor replays the latter without I/O
; other than character output and optional direct TCAP operations.
P_FMT EQU 01718H
P_LINE EQU 01758H
P_COLD:
        LD HL,P_CPX
        LD (CCP_CPXNEW),HL
        XOR A
        LD (P_FMT),A
        LD A,(SKIPCMD)
        OR A
        RET NZ
        LD E,0
        LD C,32
        CALL BDOS
        LD DE,P_FILE
        LD C,15
        CALL BDOS
        INC A
        JR Z,P_RESTORE
        LD DE,0080H
        LD C,26
        CALL BDOS
        LD DE,P_FILE
        LD C,20
        CALL BDOS
        OR A
        JR NZ,P_RESTORE
        LD HL,(0080H)
        LD DE,05250H
        OR A
        SBC HL,DE
        JR NZ,P_RESTORE
        LD A,(0082H)
        CP '1'
        JR NZ,P_RESTORE
        LD HL,0083H
        LD DE,P_FMT
        LD BC,63
        LDIR
        XOR A
        LD (DE),A
P_RESTORE:
        LD E,31
        LD C,32
        JP BDOS
; The header is followed by at most 63 bytes and a zero terminator.
P_FILE: DB 2,'PROMPT  SYS'
        DS 24,0
        INCLUDE prompt-cpx.inc
P_DEFAULT: DB '$D$U$N>',0
P_OS:   DB 'BetterCP/M Banked',0
P_VER:  DB '1.0',0
P_RENDER:
        CALL V_READY
        LD HL,P_FMT
        JR P_START
P_FALL: LD HL,P_DEFAULT
P_START:
        LD IY,P_LINE
        XOR A
        LD (P_BOLD),A
P_NEXT: LD A,(HL)
        INC HL
        OR A
        JR Z,P_DONE
        CP '$'
        JR NZ,P_PUT
        LD A,(HL)
        OR A
        JR Z,P_DONE
        INC HL
        CP '['
        JR NZ,P_SIMPLE
        CALL P_VAR
        JR P_NEXT
P_SIMPLE:
        PUSH HL
        CALL P_FIELD
        POP HL
        JR P_NEXT
P_PUT:  CALL P_CHAR
        JR P_NEXT
P_DONE: PUSH IY
        POP HL
        LD A,L
        SUB P_LINE AND 255
        JR Z,P_FALL
        CP 63
        JR NC,P_FALL
        LD (HL),' '
        INC HL
        LD (HL),0
        RET
P_CHAR: CP 32
        RET C
        CP 127
        RET NC
        LD (IY+0),A
        PUSH IY
        POP DE
        LD A,E
        CP (P_LINE AND 255)+63
        RET NC
        INC IY
        RET
P_FIELD:
        CP '$'
        JR Z,P_CHAR
        AND 05FH
        CP 'D'
        JR Z,P_DRIVE
        CP 'U'
        JR Z,P_USER
        CP 'N'
        JR Z,P_DIR
        CP 'T'
        JP Z,P_TIME
        CP 'A'
        JP Z,P_DATE
        LD HL,P_OS
        CP 'O'
        JR Z,P_STR
        LD HL,P_VER
        CP 'V'
        JR Z,P_STR
        CP 'B'
        RET NZ
        LD (P_BOLD),A
        RET
P_STR:  LD A,(HL)
        INC HL
        OR A
        RET Z
        CALL P_CHAR
        JR P_STR
P_DRIVE:
        LD C,25
        CALL BDOS
        ADD A,'A'
        JP P_CHAR
P_USER: LD E,255
        LD C,32
        CALL BDOS
        CP 10
        JR C,P_DIGIT
        JP P_TWO
P_DIGIT:
        ADD A,'0'
        JP P_CHAR
P_DIR:  CALL CN_LOOK
        RET NZ
        LD C,25
        CALL BDOS
        INC A
        PUSH AF
        LD E,255
        LD C,32
        CALL BDOS
        LD E,A
        POP AF
        LD D,A
        LD HL,CN_REQUEST+12
        LD A,1
        CALL CN_CALL
        OR A
        RET NZ
        LD A,' '
        CALL P_CHAR
        LD A,'['
        CALL P_CHAR
        LD B,8
P_NAMELOOP:
        LD A,(HL)
        CP ' '
        JR Z,P_CLOSE
        CALL P_CHAR
        INC HL
        DJNZ P_NAMELOOP
P_CLOSE:
        LD A,']'
        JP P_CHAR
P_VAR:  LD B,0
        PUSH HL
P_SCAN: LD A,(HL)
        OR A
        JR Z,P_LOOK
        INC HL
        CP ']'
        JR Z,P_LOOK
        INC B
        JR P_SCAN
P_LOOK: POP DE
        PUSH HL
        EX DE,HL
        CALL P_SUBST
        POP HL
        RET
P_SUBST:
        CALL V_IDENT
        RET C
        CALL V_FIND
        RET Z
        LD E,(HL)
        LD D,0
        INC HL
        LD B,(HL)
        INC HL
        ADD HL,DE
        LD A,B
        OR A
        RET Z
P_VALUE:
        LD A,(HL)
        CALL P_CHAR
        INC HL
        DJNZ P_VALUE
        RET
; cpmsim RTC80 accepts binary or BCD. Leave the selected mode intact.
P_DATE: LD B,7
        LD C,'-'
        JR P_CLOCK
P_TIME: LD B,2
        LD C,':'
P_CLOCK:
        IN A,(25)
        CP 2
        RET NC
        CALL P_READ
        LD A,C
        CALL P_CHAR
        DEC B
        CALL P_READ
        LD A,C
        CALL P_CHAR
        DEC B
P_READ: LD A,B
        OUT (25),A
        IN A,(25)
        OR A
        IN A,(26)
        JR NZ,P_BINARY
        LD E,A
        LD A,B
        CP 6
        LD A,E
        JR NZ,P_BCD
        ADD A,1                         ; RTC80 exposes zero-based tm_mon
        DAA
P_BCD:
        PUSH AF
        RRCA
        RRCA
        RRCA
        RRCA
        AND 15
        CP 10
        JR C,P_HIGH
        SUB 10
P_HIGH: CALL P_DIGIT
        POP AF
        AND 15
        JP P_DIGIT
P_BINARY:
        LD E,A
        LD A,B
        CP 6
        LD A,E
        JR NZ,P_YEAR
        INC A
P_YEAR: CP 100
        JR C,P_TWO
        SUB 100
P_TWO:  LD D,0
P_TEN:  CP 10
        JR C,P_PAIR
        SUB 10
        INC D
        JR P_TEN
P_PAIR: PUSH AF
        LD A,D
        CALL P_DIGIT
        POP AF
        JP P_DIGIT
P_BOLD: DB 0
CCP_INPUTPROMPT:
        LD A,(P_BOLD)
        OR A
        LD A,4
        CALL NZ,04EC0H
        LD HL,P_LINE
P_PAINT:
        LD A,(HL)
        INC HL
        OR A
        JR Z,P_NORM
        PUSH HL
        LD E,A
        LD C,2
        CALL BDOS
        POP HL
        JR P_PAINT
P_NORM: LD A,(P_BOLD)
        OR A
        RET Z
        LD A,5
        JP 04EC0H
