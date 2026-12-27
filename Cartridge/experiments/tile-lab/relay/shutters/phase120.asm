; HL measures the clearance from the seal to the lower four-pixel
; sample in quarter world units. BC is the negative four-pixel step.
DEF Emit EQU $417f
SECTION "Door seam phase",ROMX[$44dc],BANK[1]
Thin:
    ld b,a
    and a
    ld a,l
    jr nz,.trim
    ; On the stripe only, measure down from the top of the band.
    cpl
.trim
    and 31
    srl a
    add c
    ld a,b
    ld b,$ff
    jr c,.backing
    and a
    jp nz,Emit
    ; A 180 degree rotation lowers the center by three pixels
    ; without changing the slope or uploading a second pattern.
    ld a,l
    xor 31
    add c
    sbc a,a
    cpl
    and 11
    jp Emit
.backing
    cp 3
    sbc a,a
    add 5
    jp Emit
ThinEnd:
    ASSERT @ <= $4503
