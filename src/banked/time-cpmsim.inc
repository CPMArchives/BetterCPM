; TIME on cpmsim with the factory BCD clock. The guest cannot set host time.
        LD A,(TM_MODE)
        OR A
        JR Z,BT_SAMPLE
        LD DE,BT_PROVIDER
        CP 1
        JP Z,TM_ERROR
        LD DE,BT_READONLY
        JP TM_ERROR
BT_SAMPLE:
        XOR A
        OUT (25),A
        IN A,(26)
        LD (TM_REQUEST+8),A
        LD A,4
        OUT (25),A
        IN A,(26)
        LD (TM_REQUEST+5),A
        LD A,3
        OUT (25),A
        IN A,(26)
        LD (TM_REQUEST+4),A
        LD A,2
        OUT (25),A
        IN A,(26)
        LD (TM_REQUEST+6),A
        LD A,1
        OUT (25),A
        IN A,(26)
        LD (TM_REQUEST+7),A
        XOR A
        OUT (25),A
        IN A,(26)
        LD HL,TM_REQUEST+8
        CP (HL)
        JR NZ,BT_SAMPLE
        XOR A
        JP TM_GOT
BT_PROVIDER: DB 'cpmsim RTC80, host local time (read only)',13,10,'$'
BT_READONLY: DB 'Cannot set the host clock from Banked.',13,10,'$'
