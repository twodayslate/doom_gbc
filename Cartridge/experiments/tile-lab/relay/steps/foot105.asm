; Bank 250. Keep the native frame so the original diagonal-line test can
; still do its full precision dot product, including its skip to $4cdf.
; SP+0 zone, 1 possible crossing, 2..3 local x/y, 6 support, 7..8 opening,
; 9 line pointer, 11 nx, 13 &ny, 15 ny, 29 y, 31 x, 35 previous support.
; Heights in this frame alone are biased by 128 for unsigned comparison.

SECTION "Player bounds", ROMX[$4de2], BANK[1]
Bounds:
    ; Read bits 7..14 and reject bit 15 before comparing the block index.
    ld hl,sp+6
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    jr c,.outside
    ld hl,$c100
    cp [hl]
    jr nc,.outside
    ld hl,sp+8
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    jr c,.outside
    ld hl,$c101
    cp [hl]
    jp c,$4e3f
.outside
    ld a,$ff
    ret
BoundsEnd:

SECTION "Player footprint", ROMX[$4897], BANK[1]
Foot:
    add sp,-33
    ld hl,sp+29
    ld a,c
    ld [hli],a
    ld a,b
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    ld a,[$c1af]
    ld hl,sp+0
    ld [hl],a

    ; A move longer than the radius may jump over an entire divider.
    ld hl,$c182
    ld a,e
    sub [hl]
    ld e,a
    inc hl
    ld a,d
    sbc [hl]
    ld d,a
    ld hl,15
    add hl,de
    ld a,l
    sub 31
    ld a,h
    sbc 0
    jr nc,.long
    ld hl,$c184
    ld a,c
    sub [hl]
    ld c,a
    inc hl
    ld a,b
    sbc [hl]
    ld b,a
    ld hl,15
    add hl,bc
    ld a,l
    sub 31
    ld a,h
    sbc 0
    jr nc,.long
    xor a
    jr .length
.long
    ld a,1
.length
    ld hl,sp+1
    ld [hl],a
    ; row * level.width + column, already range checked at Bounds.
    ld hl,sp+29
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    ld e,a
    ld d,0
    ld a,[$c100]
    ld c,a
    ld b,d
    call $0f35
    ld hl,sp+31
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    add c
    ld c,a
    ld a,b
    adc 0
    ld b,a
    ld a,3
    ld [$4000],a
    ld hl,$c2f6
    ld a,[hli]
    cp c
    jr nz,.miss
    ld a,[hl]
    cp b
    jr z,Loaded
.miss
    ld e,c
    ld d,b
LoadBlock:
    call $40d6
Loaded:
    ld hl,sp+31
    ld a,[hl]
    and 127
    add 32
    ld hl,sp+2
    ld [hl],a
    add 15
    ld [$b2c4],a
    sub 31
    ld [$b2c5],a
    ld hl,sp+29
    ld a,[hl]
    and 127
    add 32
    ld hl,sp+3
    ld [hl],a
    add 15
    ld [$b2c6],a
    sub 31
    ld [$b2c7],a
    ld a,[$b2c2]
    ld [$b2c8],a
    ld hl,sp+0
    ld a,[hl]
    ld hl,sp+6
    ld [hli],a
    xor a
    ld [hli],a
    ld [hl],255
Lines:
    ld hl,$b2b2
    ld a,[hli]
    ld e,a
    ld d,[hl]
NextLine:
    call $4285
    ld a,b
    or c
    jp z,$4cf5
    ld hl,sp+9
    ld a,c
    ld [hli],a
    ld [hl],b
    ld hl,8
    add hl,bc
    ld a,[hli]
    ld e,a
    ld a,[hli]
    ld d,a
    or e
    jp z,Opening
    ld a,[hli]
    ld c,a
    ld a,[hld]
    ld b,a
    or c
    jp z,Opening
    push hl
    ld hl,sp+13
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    pop de
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,c
    ld [hli],a
    ld [hl],b
    jp $4a07
FootEnd:

SECTION "Live openings", ROMX[$4b7c], BANK[1]
Opening:
    ld hl,sp+9
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,12
    add hl,de
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld c,a
    inc a
    jp z,Blocked
    bit 0,[hl]
    jp nz,Blocked

    ; Check crossing against the inclusive interval from before to after.
    ld hl,sp+1
    ld a,[hl]
    and a
    jr nz,.fold
    ld hl,sp+9
    ld a,[hli]
    ld d,[hl]
    ld e,a
    ld hl,10
    add hl,de
    ld a,[hli]
    or [hl]
    jr nz,.horizontal
    ld a,[$c182]
    ld hl,sp+31
    sub [hl]
    ld hl,sp+2
    jr .axis
.horizontal
    inc de
    inc de
    ld a,[$c184]
    ld hl,sp+29
    sub [hl]
    ld hl,sp+3
.axis
    add [hl]
    ld h,[hl]
    ld l,a
    ld a,[de]
    cp h
    jr z,.crossed
    jr c,.below
    cp l
    jr c,.crossed
    jr z,.crossed
    jr .fold
.below
    cp l
    jr c,.fold
.crossed
    ld hl,sp+1
    ld [hl],1
.fold
    ; Front first. A tie leaves the first support intact.
    REPT 2
        ld l,b
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add $c5
        ld h,a
        ld a,[hli]
        xor $80
        ld e,a
        ld a,[hl]
        xor $80
        ld d,a
        ld hl,sp+7
        ld a,[hl]
        cp e
        jr nc,:+
        ld [hl],e
        dec hl
        ld [hl],b
        inc hl
:
        inc hl
        ld a,d
        cp [hl]
        jr nc,:+
        ld [hl],a
:
        ld b,c
    ENDR
    jp $4cdf
OpeningEnd:

SECTION "Next overlapping line", ROMX[$4cdf], BANK[1]
Advance:
    ld hl,sp+9
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,15
    add hl,de
    ld e,l
    ld d,h
    jp NextLine
AdvanceEnd:

SECTION "Player headroom", ROMX[$4d17], BANK[1]
Headroom:
    ld hl,sp+0
    ld a,[hl]
    ld b,a
    ld hl,$c106
    cp [hl]
    jr nc,Blocked
    ld l,b
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld a,[hli]
    xor $80
    ld e,a
    ld a,[hl]
    xor $80
    ld d,a
    ; The destination owns a floor-height tie.
    ld hl,sp+7
    ld a,e
    cp [hl]
    jr c,.old
    dec hl
    ld [hl],b
    inc hl
    jr .ceiling
.old
    ld e,[hl]
.ceiling
    inc hl
    ld a,d
    cp [hl]
    jr c,.gap
    ld a,[hl]
.gap
    sub e
    jr c,Blocked
    cp 7
    jr c,Blocked
    ld hl,sp+35
    ld l,[hl]
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld a,[hl]
    xor $80
    ld d,a
    ld a,e
    sub d
    jr c,.accept
    cp 4
    jr nc,Blocked
.accept
    ld hl,sp+6
    ld a,[hl]
    ld [$c2fa],a
    ld a,b
    jp $4ddd
Blocked:
    xor a
    ld [$4000],a
    ld a,$ff
    jp $4ddd
HeadroomEnd:
