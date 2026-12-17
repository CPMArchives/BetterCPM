; Private cpmsim trial. The version 1 snapshot is BL, version, count
; (bit 7 means earlier events were dropped), then twelve event IDs.
LGMAX   EQU 12
LGVER   EQU 1
EVBOOT  EQU 1
EVMIN   EQU 2
EVTEST  EQU 3
EVPASS  EQU 4
EVINST  EQU 5
EVSTART EQU 6
EVNDR   EQU 7
EVCCP   EQU 8
EVCORE  EQU 9
EVADMIT EQU 10
EVLOST  EQU 11
EVSETUP EQU 12
EVANSI  EQU 13
EVREAD  EQU 14
EVCRC   EQU 15
EVINIT  EQU 16
EVSHELL EQU 17
EVRESET EQU 18
EVSKIP  EQU 19
EVMAP   EQU 20                      ; separate mapper profile only
EVFDF   EQU 21                      ; required FDF mapping service
