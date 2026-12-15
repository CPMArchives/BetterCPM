; The private boot returns a signature after a complete transfer.
; Require a successful read before attempting any edit.
LOCATE: XOR     A
BP_IO:  LD      (BP_OP),A
        LD      DE,BP_REQ
        LD      C,0F4H
        CALL    BDOS
        OR      A
        RET     NZ
        LD      DE,05042H
        SBC     HL,DE
        RET
BP_SAVE:LD      A,1
        CALL    BP_IO
        JP      NZ,NOSYS
        JP      DISPLAY
BP_REQ: DB      'BPTH',1
BP_OP:  DB      0,13
BP_LIVE:DS      13
