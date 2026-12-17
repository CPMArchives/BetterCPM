; Bank 0, default CCP only. No transient is running during these calls.
; The private reader copies the helper into disposable TPA above both splits.
V_BOOT: LD A,(SKIPCMD)
        OR A
        RET NZ
        LD B,0
        CALL V_FETCH
        RET NC
        JP V_ERROR

V_SPECIAL:
        LD HL,CCP_DATA+3
        LD A,(CCP_COUNT)
        SUB 3
        LD B,A
        CALL CCP_PSKIP
        CALL V_FETCH
        JP C,VA_ERROR
        SCF
        RET

V_FETCH:
        PUSH HL
        PUSH BC
        XOR A
        OUT (10),A
        LD HL,VHELPER
        LD DE,VPOS
        LD B,VSECT
        CALL RAWREAD
        JR NZ,V_NOFILE
        LD HL,0FFFFH
        LD DE,VHELPER
        LD BC,VSECT*128
        CALL VCRC
        LD DE,VCHECK
        OR A
        SBC HL,DE
        JR NZ,V_NOFILE
        POP BC
        POP HL
        JP VHELPER
V_NOFILE:
        POP BC
        POP HL
        LD DE,V_FAIL
        SCF
        RET
V_FAIL: DB 'VAR helper unavailable.',13,10,'$'
