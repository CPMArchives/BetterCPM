        ; Keep the console's B0 fallback. Discard any leftover test queue
        ; before checking Ctrl-C or starting a fresh SUBMIT.
        LD      A,1
        LD      (CCP_SUBACTIVE),A
        CALL    CS_CANCEL
        LD      HL,STARTFLAG
        SET     0,(HL)
