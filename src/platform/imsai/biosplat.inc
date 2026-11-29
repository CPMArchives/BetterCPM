        INCLUDE hardware.inc
IO_COLD:
PL_INIT:
        LD A,095H
        LD (0003H),A
        XOR A
        LD (LY_RSTA),A
        LD A,0C0H
        OUT (IM_MEMCTL),A
        XOR A
        OUT (IM_SCTRL),A
        RET
PL_CONST:
        JP IM_CONST
PL_CONIN:
        JP IM_CONIN
PL_CONOT:
        LD A,C
        CP 28
        JP NZ,IM_CONOUT
        LD HL,IM_CLS
        JP IM_STRING
PL_CURSOR:
        XOR A
        RET
IM_CLS: DB 27,'[2J',27,'[H',0
        INCLUDE console.inc
        INCLUDE checked-load.inc
