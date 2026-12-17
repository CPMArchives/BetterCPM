; CONFIG /PROMPT saves a single record on the fixed B0 boot volume.
POPT:   DB '/PROMPT',0
PSAVE:  CALL SPACES
        LD A,B
        CP 64
        JP NC,USAGE
        OR A
        JR Z,PZERO
        LD C,B
        LD B,0
        LD DE,PTEXT
        LDIR
PZERO:  CALL IDENTIFY
        LD E,255
        LD C,32
        CALL 5
        PUSH AF
        LD E,0
        LD C,32
        CALL 5
        LD DE,PREC
        LD C,26
        CALL 5
        LD C,15
        CALL PFILE
        INC A
        JR Z,PCREATE
        ; Only replace a record owned by this CONFIG version.
        LD DE,OLDREC
        LD C,26
        CALL 5
        LD C,20
        CALL PFILE
        OR A
        JR NZ,PFAIL
        LD HL,OLDREC
        LD DE,PREC
        LD B,3
        CALL SAME
        JR NZ,PFAIL
        XOR A
        LD (PFCB+32),A
        LD DE,PREC
        LD C,26
        CALL 5
        JR PWRITE
PCREATE:
        LD C,22
        CALL PFILE
        INC A
        JR Z,PFAIL
PWRITE: LD C,21
        CALL PFILE
        OR A
        JR NZ,PFAIL
        LD C,16
        CALL PFILE
        INC A
        JR Z,PFAIL
        LD HL,POK
        JR PRESTORE
PFAIL:  LD HL,PERR
PRESTORE:
        POP AF
        PUSH HL
        LD E,A
        LD C,32
        CALL 5
        POP DE
        JP DONE
PFILE:  LD DE,PFCB
        JP 5
PFCB:   DB 2,'PROMPT  SYS'
        DS 24,0
PREC:   DB 'PR1'
PTEXT:  DS 125,0
OLDREC: DS 128,0
POK:    DB 'Prompt saved for cold boot.',13,10,'$'
PERR:   DB 'Cannot save B0:PROMPT.SYS',13,10,'$'
