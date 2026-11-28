; BCSY 3/3 streaming package. Buffers: header 2800h, sector 3000h,
; verify 3200h, header scratch 3400h, deferred metadata 4000h, BCST 4200h.
PK_PARSE:
        LD A,(80H)
        LD E,A
        LD D,0
        LD HL,81H
        ADD HL,DE
        LD (HL),0
        LD HL,81H
        CALL PK_SPACE
        LD (PK_ARG1),HL
PK_TOK1:
        LD A,(HL)
        OR A
        JR Z,PK_ONE
        CP ' '
        JR Z,PK_SPLIT
        INC HL
        JR PK_TOK1
PK_SPLIT:
        LD (HL),0
        INC HL
        CALL PK_SPACE
        LD (PK_ARG2),HL
PK_TOK2:
        LD A,(HL)
        OR A
        JR Z,PK_CLASS
        CP ' '
        JR Z,PK_LAST
        INC HL
        JR PK_TOK2
PK_LAST:
        LD (HL),0
        INC HL
        CALL PK_SPACE
        LD A,(HL)
        OR A
        JP NZ,SG_USAGE
        JR PK_CLASS
PK_ONE:
        LD (PK_ARG2),HL
PK_CLASS:
        LD HL,(PK_ARG1)
        CALL PK_DEST
        JR NZ,PK_ISA
        LD (SG_DLOG),A
        LD HL,(PK_ARG2)
        LD A,(HL)
        OR A
        JP NZ,SG_USAGE
        RET
PK_ISA:
        LD HL,(PK_ARG1)
        LD DE,PK_ASRC
        CALL PK_STREQ
        JR NZ,PK_FILE
        LD HL,(PK_ARG2)
        CALL PK_DEST
        JR NZ,PK_XNAME
        LD (SG_DLOG),A
        RET
PK_XNAME:
        LD HL,(PK_ARG2)
        LD A,(HL)
        OR A
        JR NZ,PK_XSET
        LD HL,PK_DFLT
PK_XSET:
        CALL PK_NAME
        LD A,2
        LD (PK_MODE),A
        LD (PK_XMODE),A
        RET
PK_FILE:
        LD HL,(PK_ARG1)
        CALL PK_NAME
        LD HL,(PK_ARG2)
        CALL PK_DEST
        JP NZ,SG_USAGE
        LD (SG_DLOG),A
        LD A,1
        LD (PK_MODE),A
        RET
PK_SPACE:
        LD A,(HL)
        CP ' '
        RET NZ
        INC HL
        JR PK_SPACE
PK_DEST:
        LD A,(HL)
        CP 'B'
        JR C,PK_NOT
        CP 'E'
        JR NC,PK_NOT
        INC HL
        LD C,(HL)
        INC HL
        LD B,(HL)
        LD A,C
        CP ':'
        JR NZ,PK_NOT
        LD A,B
        OR A
        JR NZ,PK_NOT
        DEC HL
        DEC HL
        LD A,(HL)
        SUB 'A'
        CP A
        RET
PK_NOT:
        LD A,1
        OR A
        RET
PK_STREQ:
        LD A,(DE)
        CP (HL)
        RET NZ
        INC DE
        INC HL
        OR A
        JR NZ,PK_STREQ
        RET
PK_NAME:
        PUSH HL
        LD HL,PK_FCB
        LD DE,PK_FCB+1
        LD BC,35
        LD (HL),0
        LDIR
        LD HL,PK_FCB+1
        LD B,11
        LD A,' '
PK_NCLR:
        LD (HL),A
        INC HL
        DJNZ PK_NCLR
        POP HL
        INC HL
        LD A,(HL)
        DEC HL
        CP ':'
        JR NZ,PK_NSTEM
        LD A,(HL)
        SUB 'A'
        CP 4
        JP NC,SG_USAGE
        INC A
        LD (PK_FCB),A
        INC HL
        INC HL
PK_NSTEM:
        LD DE,PK_FCB+1
        LD B,8
PK_NCHAR:
        LD A,(HL)
        OR A
        JR Z,PK_NDEF
        CP '.'
        JR Z,PK_NDOT
        CALL PK_CHAR
        JP C,SG_USAGE
        LD (DE),A
        INC DE
        INC HL
        DEC B
        JR NZ,PK_NCHAR
        LD A,(HL)
        OR A
        JR Z,PK_NDEF
        CP '.'
        JP NZ,SG_USAGE
PK_NDOT:
        LD A,B
        CP 8
        JP Z,SG_USAGE
        INC HL
        LD DE,PK_FCB+9
        LD B,3
PK_NEXT:
        LD A,(HL)
        OR A
        JR Z,PK_NEND
        CALL PK_CHAR
        JP C,SG_USAGE
        LD (DE),A
        INC HL
        INC DE
        DJNZ PK_NEXT
        LD A,(HL)
        OR A
        JP NZ,SG_USAGE
PK_NEND:
        LD A,B
        CP 3
        JP Z,SG_USAGE
        RET
PK_NDEF:
        LD A,B
        CP 8
        JP Z,SG_USAGE
        LD HL,PK_EXT
        LD DE,PK_FCB+9
        LD BC,3
        LDIR
        RET
PK_CHAR:
        CP 'A'
        JR C,PK_NUM
        CP 'Z'+1
        JR C,PK_COK
PK_NUM:
        CP '0'
        JR C,PK_SYM
        CP '9'+1
        JR C,PK_COK
PK_SYM:
        CP '_'
        JR Z,PK_COK
        CP '$'
        JR Z,PK_COK
        CP '-'
        JR Z,PK_COK
        SCF
        RET
PK_COK:
        OR A
        RET
PK_OPEN:
        LD HL,PK_FCB+12
        LD DE,PK_FCB+13
        LD BC,23
        LD (HL),0
        LDIR
        LD DE,PK_FCB
        LD C,15
        CALL 5
        INC A
        JP Z,SG_FAIL
        LD A,1
        LD (PK_OPENED),A
        RET
PK_CLOSE:
        LD DE,PK_FCB
        LD C,16
        CALL 5
        INC A
        JP Z,SG_FAIL
        XOR A
        LD (PK_OPENED),A
        RET
PK_READ:
        LD C,26
        CALL 5
        LD DE,PK_FCB
        LD C,20
        CALL 5
        OR A
        JP NZ,SG_FAIL
        RET
PK_BLOCK:
        LD HL,03000H
        LD (PK_PTR),HL
        LD A,4
        LD (PK_SUB),A
PK_BLOOP:
        LD DE,(PK_PTR)
        CALL PK_READ
        LD HL,(PK_PTR)
        LD DE,128
        ADD HL,DE
        LD (PK_PTR),HL
        LD A,(PK_SUB)
        DEC A
        LD (PK_SUB),A
        JR NZ,PK_BLOOP
        RET
PK_EOF:
        LD DE,PK_FCB
        LD C,20
        CALL 5
        CP 1
        JP NZ,SG_FAIL
        JP PK_CLOSE
PK_HEAD:
        LD HL,02800H
        LD DE,PK_TAG
        LD BC,10
        CALL PK_CMP
        LD HL,02810H
        LD DE,PK_BIND
        LD BC,64
        CALL PK_CMP
        LD HL,02850H
        LD DE,U_ID
        LD BC,16
        CALL PK_CMP
        LD HL,02800H
        LD BC,126
        LD DE,0FFFFH
        CALL U_CRC
        LD HL,(0287EH)
        OR A
        SBC HL,DE
        JP NZ,SG_FAIL
        LD HL,0280AH
        LD BC,6
        CALL PK_ZERO
        LD HL,02862H
        LD BC,28
        JP PK_ZERO
PK_CMP:
        LD A,(DE)
        CP (HL)
        JP NZ,SG_FAIL
        INC HL
        INC DE
        DEC BC
        LD A,B
        OR C
        JR NZ,PK_CMP
        RET
PK_ZERO:
        LD A,(HL)
        OR A
        JP NZ,SG_FAIL
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,PK_ZERO
        RET
PK_CHECK:
        LD A,(PK_MODE)
        CP 1
        JR NZ,PK_INIT
        CALL PK_OPEN
        LD DE,02800H
        CALL PK_READ
        CALL PK_HEAD
PK_INIT:
        LD HL,0
        LD (U_LBA),HL
        LD HL,0FFFFH
        LD (SG_CRC),HL
        LD (PK_ALL),HL
PK_CLOOP:
        CALL PK_SOURCE
        CALL PK_EDIT
        CALL SG_MASK
        LD HL,03000H
        LD BC,512
        LD DE,(SG_CRC)
        CALL U_CRC
        LD (SG_CRC),DE
        LD HL,(U_LBA)
        INC HL
        LD (U_LBA),HL
        LD A,H
        CP 1
        JR NZ,PK_CLOOP
        LD HL,SG_SYSCRC
        OR A
        SBC HL,DE
        JP NZ,SG_FAIL
        LD A,(PK_MODE)
        CP 1
        RET NZ
        CALL PK_EOF
        JP PK_CRCOK
PK_SOURCE:
        LD A,(PK_MODE)
        CP 1
        JR NZ,PK_RAW
        CALL PK_BLOCK
        JR PK_ACC
PK_RAW:
        LD A,(U_BOOT)
        LD C,A
        LD B,013H
        LD HL,03000H
        CALL U_IO
        JP NZ,SG_FAIL
PK_ACC:
        LD HL,03000H
        LD BC,512
        LD DE,(PK_ALL)
        CALL U_CRC
        LD (PK_ALL),DE
        RET
PK_CRCOK:
        LD HL,(02860H)
        LD DE,(PK_ALL)
        OR A
        SBC HL,DE
        JP NZ,SG_FAIL
        RET
PK_EDIT:
        LD HL,(U_LBA)
        LD A,H
        OR A
        RET NZ
        LD A,L
        CP 4
        JP Z,PK_CFG
        OR A
        JR NZ,PK_MIR
        LD HL,03080H
        LD DE,04200H
        LD BC,256
        LDIR
        JP PK_BCST
PK_MIR:
        CP 64
        RET NZ
        LD HL,03080H
        LD DE,04200H
        LD BC,256
        JP PK_CMP
PK_CFG:
        LD HL,03000H
        CALL U_SUM
        JP NZ,SG_FAIL
        LD HL,03000H
        LD DE,PK_CFGTAG
        LD BC,6
        CALL PK_CMP
        LD A,(03007H)
        AND 3
        CP 1
        JP NZ,SG_FAIL
        LD HL,0300CH
        LD BC,500
        JP PK_ZERO
PK_BCST:
        LD HL,04200H
        LD DE,PK_BTAG
        LD BC,4
        CALL PK_CMP
        LD A,(04204H)
        DEC A
        CP 2
        JP NC,SG_FAIL
        LD A,(04205H)
        OR A
        JP NZ,SG_FAIL
        LD A,(04206H)
        CP 16
        JP NZ,SG_FAIL
        LD A,(04209H)
        CP 126
        JP NZ,SG_FAIL
        LD HL,(0420AH)
        DEC H
        LD A,H
        OR L
        JP NZ,SG_FAIL
        LD HL,(0420EH)
        LD DE,LY_SYS
        OR A
        SBC HL,DE
        JP NZ,SG_FAIL
        LD HL,04200H
        LD DE,0
        LD B,128
PK_BSUM:
        LD A,(HL)
        ADD A,E
        LD E,A
        INC HL
        LD A,(HL)
        ADC A,D
        LD D,A
        INC HL
        DJNZ PK_BSUM
        LD A,D
        OR E
        JP NZ,SG_FAIL
        LD A,(04207H)
        CP 2
        JP NC,SG_FAIL
        LD C,A
        LD A,(04208H)
        CP 127
        JP NC,SG_FAIL
        OR A
        JR Z,PK_BOFF
        LD A,C
        CP 1
        JP NZ,SG_FAIL
        JR PK_BTEXT
PK_BOFF:
        LD A,C
        OR A
        JP NZ,SG_FAIL
PK_BTEXT:
        LD HL,04210H
        LD A,(04208H)
        LD B,A
        OR A
        JR Z,PK_BTAIL
PK_BCHAR:
        LD A,(HL)
        CP 32
        JP C,SG_FAIL
        CP 127
        JP NC,SG_FAIL
        INC HL
        DJNZ PK_BCHAR
PK_BTAIL:
        LD A,(04208H)
        LD E,A
        LD A,126
        SUB E
        LD C,A
        LD B,0
        OR A
        CALL NZ,PK_ZERO
        LD A,(04204H)
        CP 1
        JR Z,PK_BV1
        LD HL,0428EH
        LD DE,PK_CE
        LD BC,3
        CALL PK_CMP
        LD A,(04291H)
        CP 4
        JP NC,SG_FAIL
        LD A,(04292H)
        CP 2
        JP NC,SG_FAIL
        LD A,(04293H)
        CP 4
        JP NC,SG_FAIL
        LD HL,04294H
        LD BC,108
        JP PK_ZERO
PK_BV1:
        LD HL,0428EH
        LD BC,114
        JP PK_ZERO
; Reopen after dependency copies. A changed header prevents further writes.
PK_BEGIN:
        LD A,(PK_MODE)
        CP 1
        RET NZ
        CALL PK_OPEN
        LD DE,03400H
        CALL PK_READ
        LD HL,03400H
        LD DE,02800H
        LD BC,128
        CALL PK_CMP
        LD HL,0FFFFH
        LD (PK_ALL),HL
        RET
PK_FIN:
        LD A,(PK_MODE)
        CP 1
        RET NZ
        CALL PK_EOF
        JP PK_CRCOK
PK_EXPORT:
        CALL PK_CHECK
        LD HL,02800H
        LD DE,02801H
        LD BC,127
        LD (HL),0
        LDIR
        LD HL,PK_TAG
        LD DE,02800H
        LD BC,10
        LDIR
        LD HL,PK_BIND
        LD DE,02810H
        LD BC,64
        LDIR
        LD HL,U_ID
        LD DE,02850H
        LD BC,16
        LDIR
        LD HL,(PK_ALL)
        LD (02860H),HL
        LD HL,02800H
        LD DE,0FFFFH
        LD BC,126
        CALL U_CRC
        LD (0287EH),DE
        LD DE,PK_FCB
        LD C,15
        CALL 5
        INC A
        JR Z,PK_MAKE
        LD A,1
        LD (PK_OPENED),A
        JP SG_FAIL                     ; never overwrite an existing file
PK_MAKE:
        LD DE,PK_FCB
        LD C,22
        CALL 5
        INC A
        JP Z,SG_FAIL
        LD A,1
        LD (PK_OWN),A
        LD (PK_OPENED),A
        LD DE,02800H
        CALL PK_WRITE
        LD HL,0FFFFH
        LD (PK_ALL),HL
        LD HL,0
        LD (U_LBA),HL
PK_XLOOP:
        CALL PK_SOURCE
        LD HL,03000H
        LD (PK_PTR),HL
        LD A,4
        LD (PK_SUB),A
PK_XBLOCK:
        LD DE,(PK_PTR)
        CALL PK_WRITE
        LD HL,(PK_PTR)
        LD DE,128
        ADD HL,DE
        LD (PK_PTR),HL
        LD A,(PK_SUB)
        DEC A
        LD (PK_SUB),A
        JR NZ,PK_XBLOCK
        LD HL,(U_LBA)
        INC HL
        LD (U_LBA),HL
        LD A,H
        CP 1
        JR NZ,PK_XLOOP
        CALL PK_CRCOK
        CALL PK_CLOSE
        LD A,1
        LD (PK_MODE),A
        CALL PK_CHECK                  ; reopen and verify the complete export
        LD DE,PK_OK
        CALL U_PUTS
        JP 0
PK_WRITE:
        LD C,26
        CALL 5
        LD DE,PK_FCB
        LD C,21
        CALL 5
        OR A
        JP NZ,SG_FAIL
        RET
PK_CLEAN:
        LD A,(PK_OPENED)
        OR A
        JR Z,PK_DELETE
        LD DE,PK_FCB
        LD C,16
        CALL 5
        XOR A
        LD (PK_OPENED),A
PK_DELETE:
        LD A,(PK_OWN)
        OR A
        RET Z
        LD DE,PK_FCB
        LD C,19
        JP 5
PK_MODE: DB 0                         ; 0 raw clone, 1 package, 2 export
PK_XMODE: DB 0
PK_OPENED: DB 0
PK_OWN: DB 0
PK_FCB: DS 36
PK_PTR: DW 0
PK_ALL: DW 0
PK_SUB: DB 0
PK_ARG1: DW 0
PK_ARG2: DW 0
PK_TAG: DB 'BCSY',3,3
        DW 1024,LY_SYS
PK_BTAG: DB 'BCST'
PK_CE: DB 'CE',1
PK_CFGTAG: DB 'BWCF',3,4
PK_ASRC: DB 'A:',0
PK_DFLT: DB 'SYSTEM.SYS',0
PK_EXT: DB 'SYS'
PK_OK: DB 'ROMWBW SYSGEN EXPORT PASS',13,10,'$'
PK_ERR: DB 'SYSGEN export refused/failed; no verified package saved.',13,10,'$'
