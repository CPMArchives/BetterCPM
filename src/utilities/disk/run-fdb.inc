 ; FDB.COM takes over the transient area. Keep the current drive/user
 ; context and reject short/oversize loads before replacing CONFIG.
EDITDRIVE:
        LD A,(LDDIRTY)
        OR A
        JR Z,FDGO
        LD HL,FDWARN
        CALL PUTS
        CALL KEY
        CP 'Y'
        JP NZ,LDTABLE
FDGO:   LD HL,FDFCB+12
        LD DE,FDFCB+13
        LD BC,23
        LD (HL),0
        LDIR
        LD HL,(6)
        LD DE,0D400H
        OR A
        SBC HL,DE
        JP C,FDMISSING
        LD E,0
        CALL CFUSER
        LD DE,FDFCB
        LD C,15
        CALL 5
        CP 4
        JP NC,FDFAIL
        LD HL,8000H
FDNEXT: PUSH HL
        EX DE,HL
        LD C,26
        CALL 5
        LD DE,FDFCB
        LD C,20
        CALL 5
        POP HL
        CP 1
        JR Z,FDEOF
        OR A
        JR NZ,FDFAIL
        LD DE,128
        ADD HL,DE
        LD A,H
        CP 0D4H
        JR C,FDNEXT
        JR FDFAIL
FDEOF:  LD DE,8000H
        OR A
        SBC HL,DE
        LD DE,FDSIZE
        OR A
        SBC HL,DE
        JR NZ,FDFAIL
        CALL CFREST
        XOR A
        LD (80H),A
        LD HL,5CH
        LD (HL),A
        INC HL
        LD B,11
FDFILL: LD (HL),' '
        INC HL
        DJNZ FDFILL
        LD HL,FDJUMP
        LD DE,06000H
        LD BC,FDEND-FDJUMP
        LDIR
        JP 06000H
FDJUMP: LD HL,8000H
        LD DE,100H
        LD BC,FDSIZE
        LDIR
        LD SP,08000H
        LD HL,0
        PUSH HL
        JP 100H
FDEND:
FDFAIL: CALL CFREST
FDMISSING:
        LD HL,FDMISS
        CALL PUTS
        CALL PAUSE
        JP LDTABLE
FDWARN: DB 'Discard pending settings and run FDB? [Y/N] ',0
