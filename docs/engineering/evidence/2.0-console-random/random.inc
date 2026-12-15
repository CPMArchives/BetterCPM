; Bank 0, after GET has validated and fetched the entire caller FCB.
; Set Random Record is arithmetic only. It does not resolve a drive.
        LD A,(FUNC)
        CP 36
        JR Z,SEPARATE
        LD A,(WINDOW)
        OR A
        JR NZ,EXPLICIT
        LD A,(UB_DRIVE)
        INC A
EXPLICIT:
        CP 2
        JP NZ,INVALID
        LD A,(FUNC)
        CP 33
        JR C,SEPARATE
        CP 35
        JR Z,SEPARATE

; Preserve overlapping random FCB and DMA spans. The 36-byte FCB can
; start from 35 bytes before DMA through its final byte. Both spans
; are below F900h, so an out-of-range difference cannot wrap into range.
        LD HL,(CALLFCB)
        LD DE,(USERDMA)
        OR A
        SBC HL,DE
        LD DE,35
        ADD HL,DE
        LD A,H
        OR A
        JR NZ,SEPARATE
        LD A,L
        CP 163
        JR NC,SEPARATE
        LD DE,DMAREC-35
        ADD HL,DE
        EX DE,HL
        JR STAGE
SEPARATE:
        LD DE,FCB
STAGE:  LD (ACTIVE),DE
        LD HL,WINDOW
        LD A,(SPAN)
        LD C,A
        LD B,0
        LDIR
        LD A,(FUNC)
        CP 34
        JR Z,GETDMA
        CP 40
        JR Z,GETDMA
        CP 21
        JR NZ,INVOKE
GETDMA:
        LD HL,(USERDMA)
        LD C,128
        CALL GET
        OR A
        JP NZ,INVALID
        LD HL,WINDOW
        LD DE,DMAREC
        LD BC,128
        LDIR
INVOKE: LD A,(FUNC)
        LD C,A
        LD DE,(ACTIVE)
        CP 30
        JP Z,UB_ENTRY
        CALL UB_ENTRY
        PUSH AF
        OR A
        JR NZ,FCBOUT
        LD A,(FUNC)
        CP 33
        JR Z,READBACK
        CP 20
        JR NZ,FCBOUT
READBACK:
        CALL PUTDMA
        JR FCBOUT
