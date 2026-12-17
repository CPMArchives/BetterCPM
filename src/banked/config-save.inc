; Parse a bounded CP/M tail. Start with live selectors, apply all edits
; together, then ask the system to validate and save the complete map.
        LD HL,0081H
        LD A,(0080H)
        CP 128
        JP NC,USAGE
        LD B,A
        CALL SPACES
        JP Z,SHOW
        LD DE,OPTION
        CALL WORD
        JR NZ,TRYEDIT
        CALL SPACES
        JP Z,SHOW
        JP USAGE
TRYEDIT:
        LD DE,MEDIAOPT
        CALL WORD
        JR NZ,SAVE
        CALL SPACES
        JP NZ,USAGE
        JP MEDIA
SAVE:   LD DE,SAVEOPT
        CALL WORD
        JP NZ,USAGE
        LD (TAILPTR),HL
        LD A,B
        LD (REMAIN),A
        CALL IDENTIFY
        LD HL,PLAN
        LD (DEST),HL
READROW:
        CALL FETCH
        LD A,(REQ+1)
        CP 255
        JR Z,STORE
        LD B,A
        LD A,(REQ+65)
        OR A
        LD A,B
        JR Z,STORE
        XOR A
STORE:  LD HL,(DEST)
        LD (HL),A
        INC HL
        LD (DEST),HL
        LD HL,REQ
        INC (HL)
        LD A,(HL)
        CP 16
        JR NZ,READROW
        LD HL,(TAILPTR)
        LD A,(REMAIN)
        LD B,A
EDIT:   CALL SPACES
        JP Z,COMMIT
        LD A,(HL)
        SUB 'A'
        CP 16
        JP NC,USAGE
        LD E,A
        LD D,0
        PUSH HL
        LD HL,SEEN
        ADD HL,DE
        INC (HL)
        LD A,(HL)
        DEC A
        JP NZ,USAGE
        LD HL,PLAN
        ADD HL,DE
        EX DE,HL
        POP HL
        CALL ADV
        LD A,(HL)
        CP '='
        JP NZ,USAGE
        CALL ADV
        XOR A
        LD (GUARD),A
        LD A,(HL)
        CP 'M'
        JR NZ,VALUE
        LD A,B
        CP 8
        JP C,USAGE
        LD (GUARD),HL
        PUSH DE
        LD DE,6
        ADD HL,DE
        POP DE
        SUB 6
        LD B,A
        LD A,(HL)
        CP '@'
        JP NZ,USAGE
        CALL ADV
        LD A,(HL)
        CP '-'
        JP Z,USAGE
VALUE:  CP '-'
        JR NZ,UNITNO
        LD C,255
        JR FINISH
UNITNO: SUB '1'
        CP 9
        JP NC,USAGE
        INC A
        LD C,A
        CP 1
        JR NZ,FINISH
        LD A,B
        CP 2
        JR C,FINISH
        INC HL
        LD A,(HL)
        DEC HL
        CP ' '
        JR Z,FINISH
        SUB '0'
        CP 6
        JP NC,USAGE
        ADD A,10
        LD C,A
        CALL ADV
        CP 15
        JR NZ,FINISH
        LD A,B
        CP 4
        JR C,FINISH
        PUSH DE
        LD DE,UPPER
        CALL WORD
        POP DE
        JR NZ,FINISH
        LD C,0
        JR APPLY
FINISH: INC HL
        DEC B
APPLY:  LD A,C
        LD (DE),A
        LD A,(GUARD)
        OR A
        JR Z,APPLIED
        PUSH BC
        PUSH HL
        LD A,C
        LD (REQ),A
        CALL INVENTORY
        CALL DETECT
        LD HL,(GUARD)
        LD B,6
        CALL SAME
        POP HL
        POP BC
        LD DE,WRONG
        JP NZ,DONE
APPLIED:
        LD A,B
        OR A
        JR Z,COMMIT
        LD A,(HL)
        CP ' '
        JP NZ,USAGE
        JP EDIT
COMMIT: LD DE,PLAN
        LD BC,053B5H
        CALL 5
        OR A
        LD DE,SAVED
        JP Z,DONE
        CP 1
        LD DE,INVALID
        JP Z,DONE
        CP 4
        LD DE,OFFLINE
        JP Z,DONE
        CP 3
        LD DE,IOFAIL
        JP Z,DONE
        JP UNSUPPORTED
ADV:    INC HL
        DEC B
        JP Z,USAGE
        RET
; Match a complete token. Preserve BC and HL on failure.
WORD:   PUSH BC
        PUSH HL
MATCH:  LD A,(DE)
        OR A
        JR Z,ENDWORD
        LD A,B
        OR A
        JR Z,NOMATCH
        LD A,(DE)
        CP (HL)
        JR NZ,NOMATCH
        INC DE
        INC HL
        DEC B
        JR MATCH
ENDWORD:
        LD A,B
        OR A
        JR Z,MATCHED
        LD A,(HL)
        CP ' '
        JR NZ,NOMATCH
MATCHED:
        POP DE
        POP DE
        XOR A
        RET
NOMATCH:
        POP HL
        POP BC
        OR 1
        RET
IDENTIFY:
        LD BC,181
        CALL 5
        LD A,H
        OR L
        JP Z,UNSUPPORTED
        LD DE,EXPECTED
        LD B,8
        CALL SAME
        JP NZ,UNSUPPORTED
        RET
FETCH:  LD DE,REQ
        LD B,3
        LD C,181
        CALL 5
        OR A
        JP NZ,FAILED
        RET
; Resolve names from the installed 63-byte geometry, including skew.
DETECT: LD HL,REQ+2
        LD DE,BINDING
        LD B,63
        CALL SAME
        LD DE,FORMAT
        RET Z
        LD HL,REQ+2
        LD DE,MMI
        LD B,63
        CALL SAME
        LD DE,NAMEI
        RET Z
        LD HL,REQ+2
        LD DE,MMF
        LD B,63
        CALL SAME
        LD DE,NAMEF
        RET Z
        LD DE,UNKNOWN
        RET
INVENTORY:
        LD DE,REQ
        LD BC,04DB5H
        CALL 5
        OR A
        JP NZ,FAILED
        RET
MEDIA:  CALL IDENTIFY
        LD DE,LISTING
        CALL PRINT
VOLUME: CALL INVENTORY
        CALL DETECT
        CALL PRINT
        LD A,'@'
        CALL CHAR
        LD A,(REQ+1)
        CALL DECIMAL
        LD A,(REQ+65)
        OR A
        JR Z,PLAIN
        LD DE,OFFSET
        CALL PRINT
PLAIN:  LD DE,NL
        CALL PRINT
        LD HL,REQ
        INC (HL)
        LD A,(HL)
        CP 16
        JR NZ,VOLUME
        JP 0
OFFSET: DB '+80$'
GUARD:  DW 0
WRONG:  DB 'Format mismatch. Check CONFIG /MEDIA.',13,10,'$'
LISTING: DB 'Installed volumes (format@unit and optional track offset)',13,10,'$'
MEDIAOPT: DB '/MEDIA',0
SAVEOPT: DB '/SAVE',0
UPPER:  DB '5+80',0
SAVED:  DB 'Saved. Drive changes take effect at cold boot.',13,10,'$'
INVALID: DB 'Invalid map. Keep B=1 and use each volume once.',13,10,'$'
OFFLINE: DB 'Save refused. Restore FDF and cold boot first.',13,10,'$'
IOFAIL: DB 'Save or verification failed. Use recovery M for defaults.',13,10,'$'
TAILPTR: DW 0
DEST:   DW 0
REMAIN: DB 0
SEEN:   DS 16,0
PLAN:   DS 16,0
