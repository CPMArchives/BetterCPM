; The cold path has already retired any old SUBMIT queue and marked
; startup consumed. Return without carry to skip command dispatch.
        LD      HL,SKIPCMD
        LD      A,(HL)
        LD      (HL),0
        OR      A
        RET     NZ
