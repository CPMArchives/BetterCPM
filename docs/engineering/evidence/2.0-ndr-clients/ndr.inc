        ; Enter with a folded tail. First fail a snapshot, then fail the
        ; final replacement chunk. A third execution must be able to retry.
        LD A,0C3H
        LD (0),A
        LD HL,RETURNED
        LD (1),HL
        LD A,1
RETRY:  LD (FAULT),A
        LD HL,COMMAND
        LD DE,NM_TAIL
        LD BC,ENDCMD-COMMAND
        LDIR
        JP NM_READY
COMMAND: DB 'INBOX C7:'
ENDCMD:
RETURNED:
        CALL LOOKED
        LD A,(FAULT)
        LD (PHASE),A
        XOR A
        LD (FAULT),A
        LD HL,NM_TABLE
        LD DE,NM_TABLE+1
        LD BC,319
        LD (HL),0
        LDIR
        LD HL,NM_TABLE
        LD A,2
        CALL CN_CALL
        OR A
        JP NZ,FAIL
        LD HL,NM_TABLE
        LD DE,SAVED
        LD B,20
        CALL MATCH
        LD A,(PHASE)
        CP 3
        JR Z,SUCCESS
        INC A
        PUSH AF
        LD BC,300
EMPTY:  LD A,(HL)
        OR A
        JP NZ,FAIL
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,EMPTY
        POP AF
        JR RETRY
SUCCESS:
        LD B,10
        CALL MATCH
        JR NDREND
SAVED:  DB 'ARCHIVES',1,0,'TOOLS   ',2,3,'INBOX   ',3,7
PHASE:  DB 0
FAULT:  DB 0
NDREND:
