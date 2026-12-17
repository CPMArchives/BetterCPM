; The public BIOS vector and BDOS function 5 use this same list entry.
BIOLIST:
        LD A,(0003H)
        AND 0C0H
        JR Z,SERIAL
        CP 040H
        JP Z,MH_OUT
        RET                             ; NUL or unassigned
SERIAL: LD A,C
        OUT (5),A                       ; cpmsim auxiliary serial transmitter
        RET
