READ:   LD A,D
        OUT (11),A
        LD A,E
        OUT (12),A
        LD A,L
        OUT (15),A
        LD A,H
        OUT (16),A
        XOR A
        OUT (13),A
        IN A,(14)
        OR A
        RET NZ
        LD A,L
        ADD A,128
        LD L,A
        JR NC,NEXT
        INC H
NEXT:   INC E
        LD A,E
        CP 27
        JR C,ADV
        INC D
        LD E,1
ADV:    DJNZ READ
        XOR A
        RET
        INCLUDE crc.inc
