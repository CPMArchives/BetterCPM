; Isolated cpmsim trial. Record positions and maximum lengths belong to
; the probe. The plan cannot choose destinations or entry points.
ADMIT:  LD DE,PLANPOS
        LD HL,PLAN
        LD B,PLANLEN/128
        CALL READ
        JP NZ,BADPLAN
        LD DE,PLAN
        LD BC,PLANLEN-2
        LD HL,0FFFFH
        CALL CRC16
        LD DE,(PLAN+PLANLEN-2)
        OR A
        SBC HL,DE
        JP NZ,BADPLAN
        LD HL,(PLAN)
        LD DE,0152H              ; 'R', version 1
        OR A
        SBC HL,DE
        JP NZ,BADPLAN
        LD A,(PLAN+2)            ; system letter index
        CP 16
        JP NC,BADPLAN
        LD E,A
        LD D,0
        LD HL,SELECTORS
        ADD HL,DE
        LD A,(HL)
        CP 0FFH
        JP Z,BADPLAN
        LD (SYSTEMUNIT),A
        LD A,(PLAN+3)            ; FDF supplied
        CP 2
        JP NC,BADPLAN

; Validate each private slot before letting the mapper see a drive.
; Mark dependent selectors by their actual binding, not a host-supplied mask.
        LD HL,SELECTORS
        LD B,16
SCAN:   LD A,(HL)
        CP 0FFH
        JR Z,ADVANCE
        DEC A
        CP 3
        JP NC,BADPLAN
        INC A
        LD C,A
        LD E,A
        LD D,0
        LD IX,SEEN
        ADD IX,DE
        LD A,(IX+0)
        OR A
        JP NZ,BADPLAN
        LD (IX+0),C
        LD A,C
        LD IX,LY_TAB+16
        LD DE,80
SLOT:   ADD IX,DE
        DEC A
        JR NZ,SLOT
        LD A,(IX+0)
        CP C
        JP NZ,BADPLAN
        PUSH IX
        POP DE
        INC DE                    ; DPH+10 must address this slot's DPB
        LD A,(IX-6)
        CP E
        JP NZ,BADPLAN
        LD A,(IX-5)
        CP D
        JP NZ,BADPLAN
        LD A,(IX+19)
        AND 15
        OR (IX+52)
        JR Z,ADVANCE
        SET 7,(HL)
        LD A,(SYSTEMUNIT)
        CP C
        JR NZ,ADVANCE
        LD (REQUIRED),A           ; nonzero physical unit
ADVANCE: INC HL
        DJNZ SCAN

; Query the installed mapper only after checking the complete fixed slot.
        LD DE,MAPPOS
        LD HL,LY_DISK
        LD B,MAPLEN/128
        CALL READ
        JP NZ,BADMAP
        LD DE,LY_DISK
        LD HL,0FFFFH
        LD BC,MAPLEN
        CALL CRC16
        LD DE,(PLAN+4)
        OR A
        SBC HL,DE
        JP NZ,BADMAP
        LD B,0
        CALL LY_DISK
        PUSH HL
        LD DE,LY_DISK
        OR A
        SBC HL,DE
        JP C,BADMAP
        LD DE,MAPLEN-16+1         ; all sixteen descriptor bytes must fit
        OR A
        SBC HL,DE
        POP HL
        JP NC,BADMAP
        LD DE,DESCRIPTOR
        LD B,8
COMPARE: LD A,(DE)
        CP (HL)
        JP NZ,BADMAP
        INC HL
        INC DE
        DJNZ COMPARE
        INC HL
        INC HL
        LD E,(HL)
        INC HL
        LD D,(HL)
        LD HL,LY_TAB
        OR A
        SBC HL,DE
        JP NZ,BADMAP

; The reader still owns page zero. Probe Function 183 operation 0 at
; the private candidate entry before publishing a CALL 5 route.
        LD A,(PLAN+3)
        OR A
        JR Z,RESOLVE
        LD DE,FDFPOS
        LD HL,FDFBASE
        LD B,FDFCOUNT
        CALL READ
        JR NZ,RESOLVE
        LD DE,FDFBASE
        LD BC,FDFCOUNT*128
        LD HL,0FFFFH
        CALL CRC16
        LD DE,(PLAN+6)
        OR A
        SBC HL,DE
        JR NZ,RESOLVE
        LD BC,183
        CALL FDFBASE+8
        LD DE,04644H
        OR A
        SBC HL,DE
        JR NZ,RESOLVE
        LD A,1
        LD (READY),A

; No logical read until every dependency of the system drive is met.
RESOLVE: LD A,(READY)
        OR A
        JR NZ,UNMARK
        LD A,(REQUIRED)
        OR A
        JP NZ,BADFDF
UNMARK: LD HL,SELECTORS
        LD B,16
DECIDE: LD A,(HL)
        CP 0FFH
        JR Z,SKIP
        BIT 7,A
        JR Z,SKIP
        RES 7,(HL)
        LD A,(READY)
        OR A
        JR NZ,SKIP
        LD (HL),0FFH
        LD A,'~'
        OUT (1),A
SKIP:   INC HL
        DJNZ DECIDE
        IF INSTALLED EQ 2
        LD A,(ACTION)
        CP 'V'
        JP Z,VERIFIED
        ENDIF
        LD HL,FAILED
        LD A,(READY)
        OR A
        JR Z,PUBLISH
        LD HL,DISPATCH
PUBLISH: LD (6),HL
        LD A,0C3H
        LD (5),A
        RET

; A '*' in the trace proves the mapper requested an actual conversion.
DISPATCH: LD A,C
        CP 183
        JP NZ,FAILED
        LD A,B
        CP 1
        JP NZ,FAILED
        LD A,'*'
        OUT (1),A
        JP FDFBASE+8
BADPLAN: LD A,'I'
        JR REJECT
BADMAP: LD A,'M'
        JR REJECT
BADFDF: LD A,'F'
REJECT:
        IF INSTALLED EQ 2
        JP RETRYERROR
        ELSE
        OUT (1),A
        JP DONE
        ENDIF
SYSTEMUNIT: DB 0
REQUIRED: DB 0
SEEN:   DB 0,0,0,0
READY:  DB 0
STATEEND:
DESCRIPTOR: DB 'BDCF',5,4,4,64
