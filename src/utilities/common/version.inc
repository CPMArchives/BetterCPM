; Shared /VER recognizer; exact query anywhere ignores other arguments. Exact token only, case insensitive.
; UV_QUERY: HL/B span, DE banner. CF=handled. Registers otherwise preserved.
; UV_CHECK: command-tail wrapper; handled requests warm boot without operations.
; Standalone builds load their banner; RCP-derived transient wrappers pass DE.
UV_CHECK:
        PUSH AF
        PUSH BC
        PUSH DE
        PUSH HL
; @version-banner@
        LD HL,0081H
        LD A,(0080H)
        LD B,A
        CALL UV_QUERY
        JR C,UV_EXIT
        POP HL
        POP DE
        POP BC
        POP AF
        RET
UV_EXIT:
        POP HL
        POP DE
        POP BC
        POP AF
        JP 00000H
UV_QUERY:
        PUSH BC
        PUSH DE
        PUSH HL
        LD A,B
        OR A
        JR Z,UV_NONE
UV_SCAN:
        LD A,(HL)
        CP ' '
        JR Z,UV_SPACE
        CP 9
        JR Z,UV_SPACE
        ; A matched prefix contains no delimiter. On mismatch, HL/B
        ; already point to the unexamined suffix. No token saves needed.
        LD DE,UV_WORD
        LD C,4
UV_MATCH:
        LD A,B
        OR A
        JR Z,UV_NONE                 ; truncated token, no byte left to skip
        ; Compare case-insensitively without borrowing HL as scratch.
        ; V002: the extra PUSH/POP here left only six system-stack bytes
        ; when a transient checked /VER before establishing its own stack.
        LD A,(DE)
        CP '/'
        JR NZ,UV_LETTER
        LD A,(HL)
        CP '/'
        JR UV_COMPARED
UV_LETTER:
        XOR (HL)
        AND 0DFH
UV_COMPARED:
        JR NZ,UV_SKIP
        INC HL
        INC DE
        DEC B
        DEC C
        JR NZ,UV_MATCH
        LD A,B
        OR A
        JR Z,UV_FOUND
        LD A,(HL)
        CP ' '
        JR Z,UV_FOUND
        CP 9
        JR Z,UV_FOUND
UV_SKIP:
        LD A,(HL)
        CP ' '
        JR Z,UV_SPACE
        CP 9
        JR Z,UV_SPACE
        INC HL
        DJNZ UV_SKIP
        JR UV_NONE
UV_SPACE:
        INC HL
        DJNZ UV_SCAN
UV_NONE:
        POP HL
        POP DE
        POP BC
        OR A
        RET
UV_FOUND:
        POP HL
        POP DE
        POP BC
        PUSH BC
        PUSH DE
        PUSH HL
        LD C,9
        CALL 00005H
        POP HL
        POP DE
        POP BC
        SCF
        RET
UV_WORD: DB '/ver'
