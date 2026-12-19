; Banked cpmsim TED only. TE_SCREEN preserves all four register pairs.
; Position uses B=row, C=column, both zero based. Avoid BDOS tab expansion.
TE_DISPATCH:
 cp 6
 jr z,TA_POSITION
 cp 7
 jr z,TA_CELL
 cp 8
 jr z,TA_CLEAR
 cp 15
 ret nz
 ld hl,TA_HIDE
 ld a,c
 or a
 jr z,TA_PRINT
 ld hl,TA_SHOW
 jr TA_PRINT
TA_CLEAR:
 ld hl,TA_ERASE
 jr TA_PRINT
TA_POSITION:
 ld hl,TA_CSI
 call TA_PRINT
 ld a,b
 call TA_NUMBER
 ld a,';'
 call TA_OUT
 ld a,c
 call TA_NUMBER
 ld a,'H'
 jr TA_OUT
TA_CELL:
 ld a,c
 and 127
 cp 32
 jr c,TA_SPACE
 cp 127
 jr nz,TA_OUT
TA_SPACE:
 ld a,32
 jr TA_OUT
TA_NUMBER:
 inc a
 ld d,'0'
TA_TENS:
 cp 10
 jr c,TA_DIGIT
 sub 10
 inc d
 jr TA_TENS
TA_DIGIT:
 push af
 ld a,d
 cp '0'
 call nz,TA_OUT
 pop af
 add a,'0'
 jr TA_OUT
TA_PRINT:
 ld a,(hl)
 or a
 ret z
 inc hl
 call TA_OUT
 jr TA_PRINT
TA_OUT:
 push bc
 ld e,a
 ld c,6
 call TE_BDOS
 pop bc
 ret
TA_SHOW: db 27,'[?25h',27,'[24;1H',13,10,0
TA_HIDE: db 27,'[?25l',0
TA_ERASE: db 27,'[K',0
TA_CSI: db 27,'[',0
