; Continue the Banked MEM client's page-zero, gateway and map checks.
; This STAT image belongs to a single split and provider configuration.
        CP SPLIT/256
        JR NZ,BMFAIL
        LD A,(LGMODE)
        OR A
        JR NZ,LGREAD
        LD DE,BMLOW
        CALL PRINT
        LD DE,BMBODY
        CALL PRINT
        JP FINISH
BMFAIL: LD DE,BMERROR
        CALL PRINT
        JP FINISH
BMERROR: DB 'STAT MEM/LOG requires matching BetterCP/M Banked build.',13,10,'$'
LGREAD: LD DE,LGDATA
        LD C,0F6H
        CALL BDOS
        OR L
        JR NZ,LGREFUSE
        CALL LGSHOW
        JP FINISH
LGREFUSE:
        LD DE,LGERROR
        CALL PRINT
        JP FINISH
LGERROR: DB 'Startup log unavailable',13,10,'$'
LGKEY:  DB 'LOG'
LGMODE: DB 0
LGPCHAR: JP PCHAR
        INCLUDE startup-events.inc
LGDATA: DS LGMAX+4,0
        INCLUDE startup-report.inc
