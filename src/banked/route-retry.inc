; Isolated trial only. A failed admission or successful verify leaves the
; raw reader intact. Only a successful boot replaces page zero's CALL 5.
TRYDRIVES:
        XOR A
        OUT (10),A
        OUT (17),A
        LD HL,SYSTEMUNIT
        LD B,STATEEND-SYSTEMUNIT
CLEARSTATE:
        LD (HL),A
        INC HL
        DJNZ CLEARSTATE
        CALL ADMIT
        JP NEXT

RETRYERROR:
        LD HL,PLANERR
        CP 'I'
        JR Z,REPORT
        LD HL,MAPERR
        CP 'M'
        JR Z,REPORT
        LD HL,FDFERR
        JR REPORT
VERIFIED:
        LD HL,GOOD
; Abandon the admission frame, including any saved descriptor pointer.
REPORT: LD SP,07000H
        CALL SAY
PROMPT: LD HL,MENU
        CALL SAY
        CALL PL_CONIN
        AND 0DFH
        CP 'H'
        JP Z,DONE
        CP 'V'
        JR Z,RETRY
        CP 'B'
        JR NZ,PROMPT
RETRY:  LD (ACTION),A
        JR TRYDRIVES

        INCLUDE input.inc
        INCLUDE say.inc
ACTION: DB 0
PLANERR: DB 'Invalid installation plan',13,10,0
MAPERR: DB 'Mapper failed',13,10,0
FDFERR: DB 'Required FDF failed',13,10,0
GOOD:   DB 'Checks passed',13,10,0
MENU:   DB '[V]erify [B]oot [H]alt > ',0
