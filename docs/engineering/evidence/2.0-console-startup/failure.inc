; Private polling trial. A cooperating transient signals a failed command
; before returning normally. Use the existing cancellation latch, never
; touch disk state from the caller's BDOS context.
        CP 0F5H
        JR NZ,NOTFAIL
        LD HL,04253H
        OR A
        SBC HL,DE
        JP NZ,REFUSE
        LD A,(SUBACTIVE)
        OR A
        RET Z
        LD HL,CMDFLAGS
        SET 2,(HL)
        XOR A
        RET
NOTFAIL:
