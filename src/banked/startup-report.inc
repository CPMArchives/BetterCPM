; Shared by raw recovery and the trial STAT. LGPCHAR preserves HL and BC.
LGSHOW: LD HL,LGHEADER
        CALL LGSTR
        LD HL,(LGDATA)
        LD DE,04C42H
        OR A
        SBC HL,DE
        JR NZ,LGBAD
        LD A,(LGDATA+2)
        CP LGVER
        JR NZ,LGBAD
        LD A,(LGDATA+3)
        AND 07FH
        CP LGMAX+1
        JR NC,LGBAD
        OR A
        JR Z,LGEMPTY
        LD B,A
        LD A,(LGDATA+3)
        OR A
        JP P,LGROWS
        LD HL,LGDROPPED
        CALL LGSTR
LGROWS: LD HL,LGDATA+4
LGROW:  LD A,(HL)
        INC HL
        LD (LGNEXT),HL
        CALL LGLINE
        LD HL,(LGNEXT)
        DJNZ LGROW
        RET
LGEMPTY: LD HL,LGNONE
        JR LGSTR
LGBAD:  LD HL,LGUNKNOWN
        JR LGSTR
LGLINE: DEC A
        CP EVSKIP+SEPMAP+HASFDF
        JR NC,LGBAD
        ADD A,A
        LD E,A
        LD D,0
        LD HL,LGTABLE
        ADD HL,DE
        LD A,(HL)
        INC HL
        LD H,(HL)
        LD L,A
LGSTR:  LD A,(HL)
        OR A
        JR Z,LGEND
        CALL LGPCHAR
        INC HL
        JR LGSTR
LGEND:  LD A,13
        CALL LGPCHAR
        LD A,10
        JP LGPCHAR

LGNEXT: DW 0
LGHEADER: DB 'Startup log',0
LGDROPPED: DB '[Earlier events dropped]',0
LGNONE: DB '[Empty]',0
LGUNKNOWN: DB '[Unavailable]',0
LGTABLE:
        DW LG01,LG02,LG03,LG04,LG05,LG06,LG07,LG08,LG09
        DW LG10,LG11,LG12,LG13,LG14,LG15,LG16,LG17,LG18
        DW LG19
        IF SEPMAP EQ 1
        DW LG20
        ENDIF
        IF HASFDF EQ 1
        DW LG21
        ENDIF
LG01:   DB 'Normal boot',0
LG02:   DB 'Minimal boot',0
LG03:   DB 'Verify',0
LG04:   DB 'Checks passed',0
LG05:   DB 'Installation failed',0
LG06:   DB 'Startup failed',0
LG07:   DB 'NDR failed',0
LG08:   DB 'CCP failed',0
LG09:   DB 'Core failed',0
LG10:   DB 'NDR admission failed',0
LG11:   DB 'NDR binding lost',0
LG12:   DB 'CCP install failed',0
LG13:   DB 'ANSI active',0
LG14:   DB 'ANSI read failed, using basic console',0
LG15:   DB 'ANSI CRC failed, using basic console',0
LG16:   DB 'ANSI init failed, using basic console',0
LG17:   DB 'Starting CCP',0
LG18:   DB 'Restart',0
LG19:   DB 'ANSI skipped, using basic console',0
        IF SEPMAP EQ 1
LG20:   DB 'Mapper failed',0
        ENDIF
        IF HASFDF EQ 1
; @saved@
LG21:   DB 'FDF unavailable, dependent drives offline',0
; @fixed@
LG21:   DB 'Required FDF failed',0
; @end-saved@
        ENDIF
