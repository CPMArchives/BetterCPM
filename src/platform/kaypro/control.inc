; Fixed two-drive ABI 5 control in the checked transient CFG overlay.
; The resident gate has saved IX. Never write a caller buffer before validating it.
KC_API:
        PUSH IX
        POP DE
        LD A,D
        OR A
        JP Z,KC_BAD
        LD HL,80
        ADD HL,DE
        JP C,KC_BAD
        LD DE,(6)
        OR A
        SBC HL,DE
        JP NC,KC_BAD
        LD A,(IX+0)
        CP 2
        JP NC,KC_BAD
        LD A,(KD_OP)
        CP 1
        JR Z,KC_PHY
        CP 3
        JR Z,KC_LOG
        CP 2
        JR Z,KC_PSET
        CP 4
        JR Z,KC_LSET
KC_UNSUP:
        LD HL,2
        JR KC_RET
KC_PHY:
        CALL KC_PP
        JR KC_COPY
KC_LOG:
        CALL KC_LP
KC_COPY:
        PUSH IX
        POP DE
        INC DE
        LD C,B
        LD B,0
        LDIR
        LD HL,0
        JR KC_RET
KC_PSET:
        CALL KC_PP
        JR KC_SET
KC_LSET:
        CALL KC_LP
KC_SET:
        PUSH IX
        POP DE
        INC DE
KC_CMP:
        LD A,(DE)
        CP (HL)
        JR NZ,KC_UNSUP
        INC DE
        INC HL
        DJNZ KC_CMP
        LD HL,0
        JR KC_RET
KC_BAD:
        LD HL,1
KC_RET:
        LD A,L
        POP IX
        OR A
        RET
KC_PP:
        LD HL,KD_PHY
        LD A,(IX+0)
        OR A
        JR Z,KC_PDONE
        LD DE,6
        ADD HL,DE
KC_PDONE:
        LD B,6
        RET
KC_LP:
        LD HL,LY_TAB+16
        LD A,(IX+0)
        OR A
        JR Z,KC_LDONE
        LD DE,80
        ADD HL,DE
KC_LDONE:
        LD B,64
        RET
