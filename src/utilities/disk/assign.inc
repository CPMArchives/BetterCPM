; Shared transient CONFIG D editor. LFILL returns the live LDUNIT and LDFMT.
; Only LSAVE publishes. LFILTER builds a packed vector of compatible indexes
; in transient memory and sets LDTOTAL. FF means unassigned or custom.
LDVEC   EQU 09B00H
LDOPEN: CALL LFILL
        XOR A
        LD (LDREMOVE),A
LDEDIT: LD HL,LDTITLE
        CALL HEADER
        LD HL,LDNAME
        CALL PUTS
        LD A,(LDLETTER)
        ADD A,'A'
        CALL PUTC
        LD HL,LDA
        CALL PUTS
        CALL LDUNITNO
        CALL LDETAIL
        LD HL,LDB
        CALL PUTS
        CALL LSHOW
        LD HL,LDC
        CALL PUTS
        LD A,(LDREMOVE)
        OR A
        JR Z,LDOPTIONS
        LD HL,LDPEND
        CALL PUTS
LDOPTIONS:
        LD HL,LDS
        CALL PUTS
        CALL CHOICE
        CP 3
        JP Z,LDTABLE
        CP 'S'
        JP Z,LSAVE
        CP 'A'
        JR Z,LDDEVICE
        CP 'B'
        JP Z,LDFORMAT
        CP 'C'
        JP NZ,LDEDIT
        LD A,(LDREMOVE)
        XOR 1
        LD (LDREMOVE),A
        JR LDEDIT
LDDEVICE:
        LD HL,LDPH
        CALL HEADER
        CALL VDLIST
        LD HL,LDNUMBER
        CALL PUTS
        CALL KEY
        SUB '0'
        CP 10
        JP NC,LDEDIT
        LD (LDDIGIT),A
        ADD A,'0'
        CALL PUTC
        CALL KEY
        CP 13
        JR Z,LDONE
        SUB '0'
        CP 10
        JP NC,LDEDIT
        LD C,A
        ADD A,'0'
        CALL PUTC
        LD A,(LDDIGIT)
        ADD A,A
        LD B,A
        ADD A,A
        ADD A,A
        ADD A,B
        ADD A,C
        LD (LDDIGIT),A
        CALL KEY
        CP 13
        JP NZ,LDEDIT
LDONE:  LD A,(LDDIGIT)
        CP VDCOUNT
        JP NC,LDEDIT
        LD HL,LDUNIT
        CP (HL)
        JP Z,LDEDIT
        LD (HL),A
        CALL LFILTER
        LD A,(LDTOTAL)
        OR A
        JR Z,LDCLEAR
        CP 1
        JR Z,LDAUTO
        LD B,A
        LD HL,LDVEC
        LD A,(LDFMT)
LDKEEP: CP (HL)
        JP Z,LDSELECT
        INC HL
        DJNZ LDKEEP
LDCLEAR:LD A,255
        JR LDSELECT
LDAUTO: LD A,(LDVEC)
        JR LDSELECT
LDFORMAT:
        LD A,(LDUNIT)
        CP VDCOUNT
        JP NC,LDBAD
        CALL LFILTER
        LD A,(LDTOTAL)
        OR A
        JP Z,LDBAD
        XOR A
LDPAGE: LD (LDOFF),A
        LD HL,LDFTITLE
        CALL HEADER
        XOR A
LDLINE: LD (LDN),A
        CALL LDLABEL
        LD A,(LDN)
        CALL LDINDEX
        CALL LPRINT
        CALL CRLF
        LD A,(LDN)
        INC A
        LD (LDN),A
        CP 12
        JR Z,LDKEY
        LD HL,LDOFF
        ADD A,(HL)
        LD HL,LDTOTAL
        CP (HL)
        LD A,(LDN)
        JR C,LDLINE
LDKEY:  LD HL,LDNAV
        CALL PUTS
        CALL CHOICE
        CP 3
        JP Z,LDEDIT
        CP ','
        JR Z,LDLEFT
        CP '<'
        JR Z,LDLEFT
        CP '.'
        JR Z,LDRIGHT
        CP '>'
        JR Z,LDRIGHT
        SUB 'A'
        LD HL,LDN
        CP (HL)
        JR NC,LDAGAIN
        CALL LDINDEX
LDSELECT:
        LD (LDFMT),A
        XOR A
        LD (LDREMOVE),A
        JP LDEDIT
LDLEFT: LD A,(LDOFF)
        SUB 12
        JR C,LDAGAIN
        JP LDPAGE
LDRIGHT:LD A,(LDOFF)
        ADD A,12
        JR C,LDAGAIN
        LD HL,LDTOTAL
        CP (HL)
        JR C,LDPAGE
LDAGAIN:LD A,(LDOFF)
        JP LDPAGE
LDINDEX:LD HL,LDOFF
        ADD A,(HL)
        LD L,A
        LD H,09BH
        LD A,(HL)
        RET
LSHOW:  LD A,(LDFMT)
        CP 255
        JP NZ,LPRINT
        LD HL,LDNONE
        JP PUTS
LDBAD:  LD HL,LDERR
        CALL PUTS
        CALL PAUSE
        JP LDEDIT
LDFMT:  DB 0
LDREMOVE:DB 0
LDDIGIT:DB 0
LDN:    DB 0
LDOFF:  DB 0
LDTOTAL:DB 0
LDTITLE:DB 'Drive assignment',0
LDNAME: DB 'Logical drive ',0
LDA:    DB ':',13,10,13,10,'[A] Physical device    ',0
LDB:    DB 13,10,'[B] Disk format        ',0
LDC:    DB 13,10,'[C] Remove assignment',0
LDPEND: DB '  (pending, C cancels)',0
LDS:    DB 13,10,13,10,'[S] Apply changes    ^C Discard',13,10,0
LDPH:   DB 'Physical media devices',0
LDNUMBER:DB 'Device number + ENTER, ^C returns: ',0
LDFTITLE:DB 'Compatible disk formats',0
LDNAV:  DB ',< Previous   .> Next   ^C Return',13,10,0
LDNONE: DB 'Select format',0
LDERR:  DB 'Select a compatible device and format.',13,10,0
