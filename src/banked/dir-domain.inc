; Validate every selected DU before changing the current drive or user.
; WHEREIS handles explicit holes itself so it can report partial results.
        LD BC,181
        CALL BDOS
        LD A,H
        OR L
        JP Z,BC_BDERR
        LD DE,RD_EXPECT
        LD B,8
RD_CHECK:
        LD A,(DE)
        CP (HL)
        JP NZ,BC_BDERR
        INC DE
        INC HL
        DJNZ RD_CHECK
        JR RD_BEGIN
RD_EXPECT:
        INCLUDE query-id.inc
RD_BEGIN:
        LD A,(DW_MODE)
        OR A
        JP NZ,DW_START
        LD HL,DU_MAP
        LD B,16
RD_DOMAIN:
        LD A,(HL)
        INC HL
        OR (HL)
        INC HL
        OR (HL)
        INC HL
        OR (HL)
        INC HL
        JR Z,RD_NEXTDRIVE
        PUSH HL
        PUSH BC
        LD A,16
        SUB B
        LD (DW_BIND),A
        LD DE,DW_BIND
        LD B,3
        LD C,181
        CALL BDOS
        POP BC
        POP HL
        OR A
        JP NZ,BC_BDERR
        LD A,(DW_BIND+1)
        CP 16
        JP NC,BC_BDERR
RD_NEXTDRIVE:
        DJNZ RD_DOMAIN
