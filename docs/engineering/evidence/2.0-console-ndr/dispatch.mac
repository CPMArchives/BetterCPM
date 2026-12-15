; Bank 0. A successful private Function 182 resolution hands the CCP
; a bank 0 entry, never the public bank 1 gate. No transient grant here.
LOCALCALL:
        PUSH AF
        LD A,2
        LD (KIND),A
        POP AF
        OR A
        JR Z,LOCALFIND
        CP 1
        JR NZ,LOCALMISS
        IF ABI EQ 1
        JP LEAF
        ELSE
        PUSH HL
        CALL LEAF
        POP DE
        OR A
        RET NZ
        LD HL,WINDOW
        PUSH DE
        LD BC,8
        LDIR
        POP HL
        XOR A
        RET
        ENDIF
LOCALFIND:
        LD A,B
        DEC A
        CP 8
        JR NC,LOCALMISS
        PUSH BC
        LD C,B
        LD B,0
        LD DE,WINDOW
        LDIR
        POP BC
        XOR A
        JP LEAF
LOCALMISS:
        LD A,255
        OR A
        RET

; Only the outer dispatcher can reach this entry with a current grant.
TRANSIENT:
        LD A,2
        LD (KIND),A
        LD A,(SAVEA)
        JP NDRCALL

; Validate before a prompt and again immediately before COM handoff.
CHECKVIEW:
        IF ABI EQ 1
        LD A,3
        LD (KIND),A
        JP LEAF
        ELSE
        XOR A
        RET
        ENDIF
        END
