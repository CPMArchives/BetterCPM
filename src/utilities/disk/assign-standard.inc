; CONFIG on four-drive systems. Resolve the exact normalized live binding,
; including skew, before showing the format or offering a device change.
LDASK:  DB 'Select drive [A-D], [X] FDB workbench, ^C Return',13,10,0
LFILL:  LD A,(LDLETTER)
        LD (REQ),A
        LD DE,REQ
        LD B,3
        CALL API
        JP NZ,LDAPIERR
        LD A,(REQ+1)
        LD (LDUNIT),A
        LD HL,REQ+1
        LD DE,CURB
        LD BC,64
        LDIR
        CALL FDBFIND
        LD (LDFMT),A
        RET
LROWINFO:
        LD A,(LDUNIT)
        CP 255
        LD HL,UNDEF
        JP Z,PUTS
        LD A,(LDFMT)
        CP 255
        LD HL,CUSTOM
        JP Z,PUTS
LPRINT: CALL FDBDESC
        RET C
        LD B,40
LDFIELD:LD A,(HL)
        CALL PUTC
        INC HL
        DJNZ LDFIELD
        RET
LDETAIL:LD A,(LDUNIT)
        CP 4
        RET NC
        LD (VDRV),A
        JP VDDETAIL
LTEST:  CALL FDBBIND
        CALL NC,FDBRUNTIME
        JR C,COMBAD2
        LD A,(LDUNIT)
        JP COMPAT
COMBAD2:JP COMBAD
LFILTER:XOR A
        LD (LDTOTAL),A
        LD HL,LDVEC
LDLOOP: PUSH HL
        PUSH AF
        CALL LTEST
        JR NZ,LDSKIP
        POP AF
        POP HL
        LD (HL),A
        INC HL
        JR LDNEXT
LDSKIP: POP AF
        POP HL
LDNEXT: INC A
        LD B,A
        LD A,(FCOUNT)
        CP B
        LD A,B
        JR NZ,LDLOOP
        LD A,L
        LD (LDTOTAL),A
        RET
LSAVE:  LD A,(LDLETTER)
        OR A
        LD HL,BOOTMSG
        JR Z,LDWARN
        LD (REQ),A
        LD A,(LDREMOVE)
        OR A
        LD A,255
        JR NZ,LDWRITE
        LD A,(LDFMT)
        CP 255
        JP Z,LDBAD
        CALL LTEST
        JP NZ,LDBAD
        LD HL,BIND
        LD DE,REQ+1
        LD BC,64
        LDIR
        LD A,(LDUNIT)
LDWRITE:LD (REQ+1),A
        LD DE,REQ
        LD B,4
        CALL API
        JR NZ,LDAPIERR
        LD A,(LDLETTER)
        CALL RESETLOG
        LD HL,SAVED
        JR LDWARN
LDAPIERR:LD HL,CL_BADLOG
LDWARN: CALL PUTS
        CALL PAUSE
        JP LDTABLE
FDSIZE EQU 21376
FDFCB:  DB 1,'FDB     COM'
        DS 24
FDMISS: DB 'Check A0:FDB.COM and available memory.',0
OLDUSER:DB 0
; FDB staging overlaps the private startup record. Keep a copy so a
; failed transient read cannot damage settings when the editor resumes.
FDSTART:DS 128
CFUSER: LD HL,STPEND
        LD DE,FDSTART
        LD BC,128
        LDIR
        LD E,255
        LD C,32
        CALL 5
        LD (OLDUSER),A
        LD E,0
        LD C,32
        JP 5
CFREST: LD HL,FDSTART
        LD DE,STPEND
        LD BC,128
        LDIR
        LD DE,80H
        LD C,26
        CALL 5
        LD A,(OLDUSER)
        LD E,A
        LD C,32
        JP 5
