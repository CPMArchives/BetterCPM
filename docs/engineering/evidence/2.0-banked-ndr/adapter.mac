; Bank 0. Entry from an authorized Function 182 slot in the outer dispatcher.
; All 16-bit addresses supplied by the transient belong to bank 1.
NDRCALL:
        OR A
        JR Z,FIND
        CP 1
        JR Z,REVERSE
        CP 2
        JR Z,SNAPSHOT
        CP 3
        JR NZ,MISS
        CALL SPAN320
        JR NC,MISS
        LD A,5
        CALL CHUNKS
        OR A
        RET NZ
        LD A,3
        JP LEAF

FIND:   LD A,B
        DEC A
        CP 8
        JR NC,MISS
        LD C,B
        PUSH BC
        CALL GET
        POP BC
        OR A
        RET NZ
        JP LEAF

REVERSE:
        LD A,D
        DEC A
        CP 16
        JR NC,MISS
        LD A,E
        CP 32
        JR NC,MISS
        LD A,1
        IF ABI EQ 1
        JP LEAF
        ELSE
        PUSH HL
        CALL LEAF
        POP HL
        OR A
        RET NZ
        LD C,8
        PUSH HL
        CALL PUT
        POP HL
        RET
        ENDIF

SNAPSHOT:
        CALL SPAN320
        JR NC,MISS
        PUSH HL
        LD A,2
        CALL LEAF
        POP HL
        OR A
        RET NZ
        LD A,4
        JR CHUNKS
MISS:   LD A,255
        RET

; Last legal start is F900h - 320. Check the full span before any writes.
SPAN320:
        PUSH DE
        PUSH HL
        LD DE,GATE-319
        OR A
        SBC HL,DE
        POP HL
        POP DE
        RET

; Private leaf operations 4 and 5 transfer one chunk of the bank 2 stage.
; No caller can select them directly. Keep progression in bank 0.
CHUNKS: LD (MODE),A
        LD (ADDR),HL
        LD HL,0
        LD (OFFSET),HL
CHUNK:  LD A,(OFFSET+1)
        OR A
        LD C,128
        JR Z,COUNTOK
        LD C,64
COUNTOK:
        LD A,C
        LD (COUNT),A
        LD A,(MODE)
        CP 4
        JR Z,READPART
        LD HL,(ADDR)
        CALL GET
        OR A
        RET NZ
        CALL PART
        JR ADVANCE
READPART:
        CALL PART
        OR A
        RET NZ
        LD HL,(ADDR)
        LD A,(COUNT)
        LD C,A
        CALL PUT
ADVANCE:
        OR A
        RET NZ
        LD HL,(OFFSET)
        LD A,H
        OR A
        JR NZ,COMPLETE
        LD DE,128
        ADD HL,DE
        LD (OFFSET),HL
        LD HL,(ADDR)
        ADD HL,DE
        LD (ADDR),HL
        JR CHUNK
COMPLETE:
        XOR A
        RET
PART:   LD DE,(OFFSET)
        LD A,(COUNT)
        LD C,A
        LD B,0
        LD A,(MODE)
        JP LEAF
MODE:   DB 0
COUNT:  DB 0
ADDR:   DW 0
OFFSET: DW 0
ADEND:
