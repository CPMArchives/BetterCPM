; ABI-5 FM write-track stream, translated to FIF single-sector writes.
; Two passes: validate the entire stream (including IDs and bounds), then write.
; No destructive FIF FMT_TRACK command: it unlinks images on track zero.
IF_FMT:
        LD A,(IX+0)
        OR A
        JP Z,IC_UNSUP
        CALL ID_DPH
        LD DE,16
        ADD HL,DE
        LD A,(HL)
        OR A
        JP Z,IC_UNSUP                  ; never erase physical A through an alias
        CP 4
        JP NC,IC_BAD
        LD (IF_PHYS),A
        LD A,(IX+1)
        CP 77
        JP NC,IC_BAD
        LD A,(IX+2)
        OR A
        JP NZ,IC_UNSUP
        LD L,(IX+5)
        LD H,(IX+6)
        LD A,H
        OR A
        JP Z,IC_BAD
        LD E,(IX+3)
        LD D,(IX+4)
        LD A,D
        OR E
        JP Z,IC_BAD
        ADD HL,DE
        JP C,IC_BAD
        LD (IF_END),HL
        LD DE,LY_TPA
        OR A
        SBC HL,DE
        JR C,IF_RANGE
        JP NZ,IC_BAD
IF_RANGE:
        PUSH IX
        LD DE,0FFFFH
        LD C,37
        CALL LY_BDOS
        POP IX
        XOR A
        LD (IF_PASS),A
IF_BEGIN:
        LD L,(IX+5)
        LD H,(IX+6)
        LD (IF_PTR),HL
        LD HL,IF_SEEN
        LD DE,IF_SEEN+1
        LD BC,25
        LD (HL),0
        LDIR
        LD A,26
        LD (IF_COUNT),A
IF_IDMARK:
        CALL IF_BYTE
        CP 0FEH
        JR Z,IF_HEADER
        CALL IF_GAP
        JR IF_IDMARK
IF_HEADER:
        CALL IF_BYTE
        CP (IX+1)
        JP NZ,IC_BAD
        CALL IF_BYTE
        OR A
        JP NZ,IC_BAD
        CALL IF_BYTE
        DEC A
        CP 26
        JP NC,IC_BAD
        LD E,A
        LD D,0
        LD HL,IF_SEEN
        ADD HL,DE
        LD A,(HL)
        OR A
        JP NZ,IC_BAD
        INC (HL)
        INC E
        LD A,E
        LD (IF_ID),A
        CALL IF_BYTE
        OR A
        JP NZ,IC_UNSUP                 ; only size code zero
        CALL IF_BYTE
        CP 0F7H
        JP NZ,IC_BAD
IF_DATAMK:
        CALL IF_BYTE
        CP 0FBH
        JR Z,IF_DATA
        CALL IF_GAP
        JR IF_DATAMK
IF_DATA:
        LD HL,(IF_PTR)
        LD (IF_BUF),HL
        LD DE,128
        ADD HL,DE
        JP C,IC_BAD
        LD (IF_PTR),HL
        CALL IF_BYTE                   ; also bounds-checks all 128 skipped bytes
        CP 0F7H
        JP NZ,IC_BAD
        LD A,(IF_PASS)
        OR A
        JR Z,IF_NEXT
        LD D,(IX+1)
        LD A,(IF_ID)
        LD E,A
        LD HL,(IF_BUF)
        LD A,(IF_PHYS)
        CALL IM_WRITE
        JP NZ,IC_BAD
IF_NEXT:
        LD A,(IF_COUNT)
        DEC A
        LD (IF_COUNT),A
        JP NZ,IF_IDMARK
IF_TAIL:
        LD HL,(IF_PTR)
        LD DE,(IF_END)
        OR A
        SBC HL,DE
        JR Z,IF_DONE
        CALL IF_BYTE
        CALL IF_GAP
        JR IF_TAIL
IF_DONE:
        LD A,(IF_PASS)
        OR A
        JP NZ,IC_OK
        INC A
        LD (IF_PASS),A
        JP IF_BEGIN
IF_GAP:
        OR A
        RET Z
        CP 0FFH
        RET Z
        POP HL                         ; discard this helper's return address
        JP IC_BAD
IF_BYTE:
        LD HL,(IF_PTR)
        LD DE,(IF_END)
        OR A
        SBC HL,DE
        JR NC,IF_SHORT
        LD HL,(IF_PTR)
        LD A,(HL)
        INC HL
        LD (IF_PTR),HL
        RET
IF_SHORT:
        POP HL                         ; only called directly by the parser
        JP IC_BAD
IF_PTR: DW 0
IF_END: DW 0
IF_BUF: DW 0
IF_PASS: DB 0
IF_PHYS: DB 0
IF_COUNT: DB 0
IF_ID: DB 0
IF_SEEN:
        REPT 26
        DB 0
        ENDM
