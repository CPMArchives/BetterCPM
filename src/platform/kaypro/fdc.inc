; A=unit 0..1, D=cylinder 0..39, E=sector 0..9, KP_SIDE=side.
; HL=512-byte staging buffer. A=0/Z success, A=1/NZ failure; DE preserved.
; Kaypro gates controller NMI with HALT. This driver never HALTs, never
; touches 0066H..0068H, and polls DRQ in a 54-cycle hot path using INI/OUTI.
; Restore, seek, DRQ, and completion waits are bounded; caller IFF is restored.
KP_READ:
        LD C,080H
        JR KP_TRANSFER
KP_WRITE:
        LD C,0A0H
KP_TRANSFER:
        CP 2
        JP NC,KP_IOBAD
        LD (KP_UNIT),A
        LD A,D
        CP 40
        JP NC,KP_IOBAD
        LD A,E
        CP 10
        JP NC,KP_IOBAD
        LD A,(KP_SIDE)
        CP KP_SIDES
        JP NC,KP_IOBAD
        LD A,C
        LD (KP_COMMAND),A
        LD A,I
        PUSH AF
        DI
        PUSH DE
        CALL KP_XFER
        PUSH AF
        LD A,0D0H
        OUT (KP_FCMD),A
        IN A,(KP_FCMD)                ; clear controller completion before return
        POP AF
        POP DE
        POP BC                        ; original IFF2 from LD A,I
        BIT 2,C
        JR Z,KP_IRET
        EI
KP_IRET:
        OR A
        RET
KP_XFER:
        LD A,(KP_UNIT)
        INC A
        LD B,A
        IN A,(KP_SYSTEM)
        AND 098H
        OR B
        LD B,A
        LD A,(KP_SIDE)
        OR A
        LD A,B
        JR Z,KP_SELON
        OR 4
KP_SELON:
        OUT (KP_SYSTEM),A
        LD A,0D0H
        OUT (KP_FCMD),A
        PUSH HL
        LD A,(KP_UNIT)
        LD C,A
        LD B,0
        LD HL,KP_HEAD
        ADD HL,BC
        LD A,(HL)
        INC A
        JR NZ,KP_KNOWN
        XOR A
        OUT (KP_FCMD),A
        CALL KP_IDLE
        JP NZ,KP_HFAIL
        IN A,(KP_FCMD)
        AND 004H
        JP Z,KP_HFAIL
        LD (HL),0
KP_KNOWN:
        LD A,(HL)
        OUT (KP_FTRK),A
        CP D
        JR Z,KP_SEEKD
        LD A,D
        OUT (KP_FDATA),A
        LD A,01CH
        OUT (KP_FCMD),A
        CALL KP_IDLE
        JP NZ,KP_HFAIL
        IN A,(KP_FCMD)
        AND 090H
        JP NZ,KP_HFAIL
        LD (HL),D
KP_SEEKD:
        POP HL
        LD A,(KP_SIDE)
        OR A
        LD A,E
        JR Z,KP_SECID
        ADD A,10
KP_SECID:
        OUT (KP_FSEC),A
        LD A,2
        LD (KP_HALF),A
        LD BC,00013H
        LD DE,0                       ; bounded aggregate DRQ wait
        LD A,(KP_COMMAND)
        CP 080H
        JR NZ,KP_WRGO
        OUT (KP_FCMD),A
KP_RBYTE:
        IN A,(KP_FCMD)
        BIT 1,A
        JR Z,KP_RWAIT
        INI
        JR NZ,KP_RBYTE
        LD A,(KP_HALF)
        DEC A
        LD (KP_HALF),A
        JR NZ,KP_RBYTE
        JR KP_XEND
KP_RWAIT:
        BIT 0,A
        JR Z,KP_IOBAD
        DEC DE
        LD A,D
        OR E
        JR NZ,KP_RBYTE
        JR KP_IOBAD
KP_WRGO:
        OUT (KP_FCMD),A
KP_WBYTE:
        IN A,(KP_FCMD)
        BIT 1,A
        JR Z,KP_WWAIT
        OUTI
        JR NZ,KP_WBYTE
        LD A,(KP_HALF)
        DEC A
        LD (KP_HALF),A
        JR NZ,KP_WBYTE
        JR KP_XEND
KP_WWAIT:
        BIT 0,A
        JR Z,KP_IOBAD
        DEC DE
        LD A,D
        OR E
        JR NZ,KP_WBYTE
        JR KP_IOBAD
KP_XEND:
        CALL KP_IDLE
        JR NZ,KP_IOBAD
        IN A,(KP_FCMD)
        LD B,A
        LD A,(KP_COMMAND)
        CP 080H
        LD A,B
        JR NZ,KP_WSTATUS
        AND 09CH                     ; read: not ready, RNF, CRC, lost data
        RET Z                        ; ignore record type / unused WP bit
        JR KP_IOBAD
KP_WSTATUS:
        AND 0FCH
        RET Z
KP_IOBAD:
        LD A,1
        OR A
        RET
KP_HFAIL:
        LD (HL),0FFH                 ; next request must restore this drive
        POP HL
        JR KP_IOBAD
KP_IDLE:
        PUSH BC
        LD BC,0
KP_WAIT:
        IN A,(KP_FCMD)
        AND 1
        JR Z,KP_FIN
        DEC BC
        LD A,B
        OR C
        JR NZ,KP_WAIT
        INC A
KP_FIN:
        POP BC
        RET
KP_SIDE: DB 0
KP_UNIT: DB 0
KP_COMMAND: DB 0
KP_HALF: DB 0
KP_HEAD: DB 0FFH,0FFH
