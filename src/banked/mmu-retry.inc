; cpmsim starts with one bank. Once allocated, even writing the same
; split to port 22 stops the simulator. Both paths verify the MMU below.
        IN A,(20)
        DEC A
        JR NZ,CHECKMMU
        INCLUDE mmu-init.inc
CHECKMMU:
        CALL WARMKIT
