; CONFIG C, shared by four- and sixteen-drive systems.
; VDRV indexes the physical device. VDMASK returns DE with bit 0 = A,
; leaving device data for VDDETAIL. 9A00h..9A11h is transient scratch.
VDLIST:
        ; Measure the widest alias list before printing the header.
        LD A,8
        LD (VDWIDTH),A
        XOR A
        LD (VDRV),A
VDMEAS: CALL VDNAMES
        LD A,L
        ADD A,2
        LD HL,VDWIDTH
        CP (HL)
        JR C,VDSTEP
        LD (HL),A
VDSTEP: LD HL,VDRV
        INC (HL)
        LD A,(HL)
        CP VDCOUNT
        JR NZ,VDMEAS
        LD HL,VDHEAD
        CALL PUTS
        LD HL,VDLABEL
        CALL VDSPACE
        LD HL,VDCOLS
        CALL PUTS
        XOR A
        LD (VDRV),A
VDROW:  CALL VDNAMES
        LD A,(VDRV)
        CP 10
        JR NC,VDID
        LD A,'0'
        CALL PUTC
VDID:   LD A,(VDRV)
        CALL VDDEC
        LD HL,VDSEP
        CALL PUTS
        LD HL,09A00H
        CALL VDSPACE
        CALL VDDETAIL
        CALL CRLF
        LD HL,VDRV
        INC (HL)
        LD A,(HL)
        CP VDCOUNT
        JP NZ,VDROW
        RET
VDSPACE:LD A,(VDWIDTH)
        LD B,A
VDPUT:  LD A,(HL)
        INC HL
        CALL PUTC
        DJNZ VDPUT
        RET
; Up to sixteen letter names and two spaces, in transient scratch.
VDNAMES:CALL VDMASK
        PUSH DE
        LD HL,09A00H
        LD DE,09A01H
        LD BC,17
        LD (HL),' '
        LDIR
        LD HL,09A00H
        POP DE
        LD B,16
VDLOOP: SRL D
        RR E
        JR NC,VDNEXT
        LD A,'A'+16
        SUB B
        LD (HL),A
        INC HL
VDNEXT: DJNZ VDLOOP
        LD A,L
        OR A
        RET NZ
        LD (HL),'-'
        INC HL
        LD (HL),'-'
        INC HL
        RET
VDWIDTH:DB 8
VDHEAD: DB 'Dev  ',0
VDLABEL:DB 'Drives            '
VDSEP:  DB ':  ',0
VDRV:   DB 0
