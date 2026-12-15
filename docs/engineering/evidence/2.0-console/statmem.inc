; Banked trial variant of MEMREPORT. Verify the CALL 5 and warm vectors
; before issuing the private console query. Check both return aliases.
MEMREPORT:
        LD A,(0)
        CP 0C3H
        JR NZ,BMFAIL
        LD HL,(1)
        LD DE,BMWARM
        OR A
        SBC HL,DE
        JR NZ,BMFAIL
        LD A,(5)
        CP 0C3H
        JR NZ,BMFAIL
        LD HL,(6)
        LD DE,BMGATE
        OR A
        SBC HL,DE
        JR NZ,BMFAIL
        LD HL,BMGATE
        LD DE,BMJUMPS
        LD B,78
BMLOOP: LD A,(DE)
        CP (HL)
        JR NZ,BMFAIL
        INC DE
        INC HL
        DJNZ BMLOOP
        LD DE,BMIDS
        LD C,0F3H
        CALL BDOS
        OR L
        JR NZ,BMFAIL
        LD A,H
        CP B
        JR NZ,BMFAIL
        LD DE,BMLOW
        CP 080H
        JR Z,BMSHOW
        LD DE,BMHIGH
        CP 0C0H
        JR NZ,BMFAIL
BMSHOW: CALL PRINT
        LD DE,BMBODY
        CALL PRINT
        JP FINISH
BMFAIL: LD DE,BMERROR
        CALL PRINT
        JP FINISH
BMERROR: DB 13,10,'STAT MEM requires matching BetterCP/M Banked build.',13,10,'$'
; @linked-map@
