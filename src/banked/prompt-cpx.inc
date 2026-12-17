; Standard four-word CPX descriptor and dispatch contract.
; Accept PROMPT [format]. A bare command restores the numeric default.
P_CPX:  DW 0,P_COMMAND,0,0
P_NAME: DB 'PROMPT'
P_COMMAND:
        LD HL,P_NAME
        LD C,6
P_MATCH:
        LD A,B
        OR A
        RET Z
        LD A,(DE)
        CP (HL)
        JR NZ,P_MISS
        INC DE
        INC HL
        DEC B
        DEC C
        JR NZ,P_MATCH
        LD A,B
        OR A
        JR Z,P_RESET
        LD A,(DE)
        CP ' '
        JR NZ,P_MISS
        DEC B
        LD A,B
        CP 64
        JR NC,P_RESET
        LD HL,CCP_RAW+7
        LD DE,P_FMT
        OR A
        JR Z,P_END
        LD C,B
        LD B,0
        LDIR
        JR P_END
P_RESET:
        LD DE,P_FMT
P_END:  XOR A
        LD (DE),A
        SCF
        RET
P_MISS: OR A
        RET
