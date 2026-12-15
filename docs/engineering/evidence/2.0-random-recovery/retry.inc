; UB_ENTRY returns status in A and L. Keep the caller's original FCB
; for random errors (2 and up). The private copy may already have
; target EX/S2 with the preceding extent's RC and allocation map.
; EOF still publishes position. Directory calls return slots 0..3.
        CP 2
        JR C,COPYOUT
        LD A,(FUNC)
        CP 33
        LD A,L
        JP NC,RESULT
COPYOUT:
