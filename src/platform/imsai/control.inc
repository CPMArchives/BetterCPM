; BDOS 181/4, IX points at a validated 80-byte request.
; Atomic logical-format changes for B-D; fixed physical envelope, no deblocking.
; Resident ID_DONE restores the API caller's IX. No media is written here.
IC_LOG:
        LD A,(IX+0)
        CALL ID_DPH
        LD DE,16
        ADD HL,DE
        LD (IC_DEST),HL
        LD A,(IX+0)
        OR A
        JR NZ,IC_MUTABLE
        PUSH IX
        POP DE
        INC DE
        LD B,64
IC_SAME:
        LD A,(DE)
        CP (HL)
        JP NZ,IC_UNSUP
        INC DE
        INC HL
        DJNZ IC_SAME
        JP IC_OK
IC_MUTABLE:
        LD A,(IX+1)
        CP 0FFH
        JP Z,IC_DISCONNECT
        CP 4
        JP NC,IC_BAD
        LD A,(IX+2)
        CP 26
        JP NZ,IC_UNSUP
        LD A,(IX+3)
        OR (IX+8)                     ; DSM high: 32-byte ALV
        OR (IX+10)                    ; DRM high: at most 128 entries
        OR (IX+12)                    ; AL1 must be zero
        OR (IX+14)                    ; CKS high
        OR (IX+16)                    ; OFF high
        OR (IX+19)                    ; physical size code = 128
        OR (IX+20)                    ; single-side FM, no transforms
        JP NZ,IC_UNSUP
        LD A,(IX+17)
        CP 77
        JP NZ,IC_UNSUP
        LD A,(IX+18)
        CP 26
        JP NZ,IC_UNSUP
        LD A,(IX+7)
        CP 250
        JP NC,IC_BAD
        LD A,(IX+9)
        CP 128
        JP NC,IC_BAD
        AND 3
        CP 3
        JP NZ,IC_BAD
        LD A,(IX+15)
        CP 77
        JP NC,IC_BAD
        LD A,(IX+4)
        SUB 3
        CP 5
        JP NC,IC_BAD
        LD B,(IX+4)
        LD A,1
IC_MASK:
        ADD A,A
        DJNZ IC_MASK
        DEC A
        CP (IX+5)
        JP NZ,IC_BAD
        LD B,(IX+4)
        DEC B
        DEC B
        DEC B
        INC B
        LD A,1
IC_EXT:
        DJNZ IC_EXTSHIFT
        DEC A
        CP (IX+6)
        JP C,IC_BAD
        LD A,(IX+6)
        INC A
        AND (IX+6)
        JP NZ,IC_BAD
        JR IC_DIRECTORY
IC_EXTSHIFT:
        ADD A,A
        JR IC_EXT
IC_DIRECTORY:
        LD A,(IX+9)
        INC A
        RRCA
        RRCA
        LD C,A                         ; directory record count, 1..32
        LD A,(IX+13)
        OR A                           ; CKS=0 is fixed media
        JR Z,IC_CKSOK
        CP C
        JP NZ,IC_BAD
IC_CKSOK:
        LD B,(IX+4)
        LD A,1
IC_DIRSHIFT:
        ADD A,A
        DJNZ IC_DIRSHIFT
        LD D,A                         ; records per allocation block
        LD A,C                         ; directory record count
        LD B,0
        LD E,0
IC_DIRBLOCK:
        SRL B
        SET 7,B
        INC E
        SUB D
        JR C,IC_DIRMASK
        JR NZ,IC_DIRBLOCK
IC_DIRMASK:
        LD A,B
        CP (IX+11)
        JP NZ,IC_BAD
        LD A,(IX+7)
        INC A
        CP E
        JP C,IC_BAD
        ; (DSM+1) << BSH must fit (77-OFF)*26 records.
        LD L,A
        LD H,0
        LD B,(IX+4)
IC_BLOCKS:
        ADD HL,HL
        JP C,IC_BAD
        DJNZ IC_BLOCKS
        PUSH HL
        LD A,77
        SUB (IX+15)
        LD B,A
        LD DE,26
        LD HL,0
IC_CAPACITY:
        ADD HL,DE
        DJNZ IC_CAPACITY
        POP DE
        OR A
        SBC HL,DE
        JP C,IC_BAD
        ; Sector IDs must be a permutation of 1..26, not a raw-image slot map.
        PUSH IX
        POP HL
        LD DE,21
        ADD HL,DE
        LD B,26
IC_IDS:
        LD A,(HL)
        DEC A
        CP 26
        JP NC,IC_BAD
        INC A
        PUSH HL
        PUSH BC
        INC HL
        DEC B
        JR Z,IC_IDOK
IC_UNIQUE:
        CP (HL)
        JR Z,IC_DUPLICATE
        INC HL
        DJNZ IC_UNIQUE
IC_IDOK:
        POP BC
        POP HL
        INC HL
        DJNZ IC_IDS
        LD B,18                        ; no mixed-size maps or boot adapters
IC_TAIL:
        LD A,(HL)
        OR A
        JP NZ,IC_UNSUP
        INC HL
        DJNZ IC_TAIL
        PUSH IX
        POP HL
        INC HL
        LD DE,(IC_DEST)
        LD BC,64
        LDIR
        JR IC_RESET
IC_DUPLICATE:
        POP BC
        POP HL
        JR IC_BAD
IC_DISCONNECT:
        LD HL,(IC_DEST)
        LD (HL),0FFH
IC_RESET:
        PUSH IX
        LD DE,0FFFFH
        LD C,37
        CALL LY_BDOS                    ; invalidate all aliases before next use
        POP IX
IC_OK:
        LD HL,0
        JP ID_DONE
IC_BAD:
        LD HL,1
        JP ID_DONE
IC_UNSUP:
        LD HL,2
        JP ID_DONE
IC_DEST: DW 0
