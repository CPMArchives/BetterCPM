; A=physical drive 0..3, D=track 0..76, E=sector ID 1..26,
; HL=128-byte DMA buffer. DE preserved, BC clobbered.
; Success A=0/Z, HL advanced 128; failure A=1/NZ.
; All requests reject sector zero and DMA wrap BEFORE issuing any FIF OUT.
; The raw result remains in IM_RESULT (FFh denotes local validation failure).
IM_READ:
        LD C,020H
        JR IM_TRANSFER
IM_WRITE:
        LD C,010H
IM_TRANSFER:
        LD (IM_COMMAND),A
        LD A,0FFH
        LD (IM_RESULT),A
        LD A,(IM_COMMAND)
        CP 4
        JP NC,IM_IOBAD
        LD B,A
        LD A,D
        CP 77
        JP NC,IM_IOBAD
        LD A,E
        DEC A
        CP 26
        JP NC,IM_IOBAD
        PUSH BC
        PUSH HL
        LD BC,127
        ADD HL,BC
        POP HL
        POP BC
        JP C,IM_IOBAD
        LD (IM_DD+5),HL
        LD A,C
        LD (IM_COMMAND),A
        INC B
        LD A,080H
IM_UNIT:
        RLCA
        DJNZ IM_UNIT
        LD C,A
        LD A,(IM_COMMAND)
        OR C
        LD (IM_DD),A
        LD A,D
        LD (IM_DD+3),A
        LD A,E
        LD (IM_DD+4),A
        LD A,11                       ; first request plus ten retries
        LD (IM_ATTEMPTS),A
IM_RETRY:
        XOR A
        LD (IM_DD+1),A
        LD (IM_DD+2),A
        LD (IM_RESULT),A                ; zero denotes an issued, still-pending request
        LD A,010H
        OUT (IM_FIF),A
        LD A,LOW IM_DD
        OUT (IM_FIF),A
        LD A,HIGH IM_DD
        OUT (IM_FIF),A
        XOR A
        OUT (IM_FIF),A
        LD BC,0
IM_WAIT:
        LD A,(IM_DD+1)
        OR A
        JR NZ,IM_DONE
        DEC BC
        LD A,B
        OR C
        JR NZ,IM_WAIT
        JP IM_IOBAD
IM_DONE:
        LD (IM_RESULT),A
        CP 1
        JR Z,IM_SUCCESS
        LD HL,IM_ATTEMPTS
        DEC (HL)
        JR NZ,IM_RETRY
        JP IM_IOBAD
IM_SUCCESS:
        LD HL,(IM_DD+5)
        LD BC,128
        ADD HL,BC
        XOR A
        RET
IM_IOBAD:
        LD A,1
        OR A
        RET
IM_ATTEMPTS: DB 0
IM_COMMAND: DB 0
IM_RESULT: DB 0
IM_DD: DB 0,0,0,0,0,0,0
