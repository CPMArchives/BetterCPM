        ; Raw A has no filesystem BIOS. Borrow the retired provider
        ; staging area and read two sectors through the boot reader.
        XOR     A
        OUT     (10),A
        LD      HL,STARTBUF
        LD      DE,BCSTDISK
        LD      B,2
        JP      RAWREAD
