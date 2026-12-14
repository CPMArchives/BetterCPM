; Test-only copy failures in the OS mapping. Offset 256 starts chunk three.
PUT:    LD A,(FAULT)
        CP 1
        JP NZ,REALPUT
        JP COPYFAIL
GET:    LD A,(FAULT)
        CP 2
        JP NZ,REALGET
COPYFAIL:
        PUSH DE
        PUSH HL
        LD DE,NM_TABLE+256
        OR A
        SBC HL,DE
        POP HL
        POP DE
        JR Z,INJECT
        LD A,(FAULT)
        CP 1
        JP Z,REALPUT
        JP REALGET
INJECT: LD A,255
        RET
