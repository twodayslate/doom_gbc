; actor_sight's existing prologue computes the exact ray, eye height,
; target slope interval and sample count. Keep its next_sector DDA.
; The endpoints are in a single 1024-unit cache window. The longest
; delta is 1023 and n = (length >> 4) + 1 is therefore in 1..64.
DEF Previous EQU $20
DEF Eye EQU 9
DEF LowerSlope EQU 11
DEF UpperSlope EQU 13
DEF Ceiling EQU 16

SECTION "Sight opening", ROMX[$4ceb], BANK[1]
Opening:
    ld hl,sp+Previous
    ld a,[hl]
    call $4475                 ; next_sector(previous)
    cp 254
    jp z,.clear
    jp nc,.blocked
    ld hl,sp+Previous
    ld c,[hl]
    ld [hl],a
    ; Sector records are eight bytes. Bias heights for signed min/max.
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld a,[hli]
    xor $80
    ld d,a
    ld a,[hl]
    xor $80
    ld e,a
    ld l,c
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld a,[hli]
    xor $80
    ; B and C flag changed heights. INC preserves comparison carry.
    ld bc,0
    cp d
    jr z,.floor
    inc b
    jr c,.floor
    ld d,a
.floor
    ld a,[hl]
    xor $80
    cp e
    jr z,.ceiling
    inc c
    jr nc,.ceiling
    ld e,a
.ceiling
    ld a,d
    cp e
    jr nc,.blocked
    ld a,c
    or b
    jp z,Opening              ; same opening cannot shrink the interval
    ld a,c
    ld hl,sp+Ceiling
    ld [hli],a
    ld [hl],e
    ld a,b
    and a
    jr z,.upper
    ld a,d
    call Rise
    ld hl,sp+LowerSlope
    ld a,[hli]
    ld c,a
    ld b,[hl]
    call Less
    jr nc,.upper
    ld [hl],d
    dec hl
    ld [hl],e
.upper
    ld hl,sp+Ceiling
    ld a,[hli]
    and a
    jr z,.test
    ld a,[hl]
    call Rise
    ld hl,sp+UpperSlope
    ld a,[hli]
    ld c,a
    ld b,[hl]
    call Less
    jr c,.test
    ld [hl],d
    dec hl
    ld [hl],e
.test
    ld hl,sp+LowerSlope
    ld a,[hli]
    ld c,a
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld e,a
    ld d,[hl]
    call Less
    jp c,Opening
.blocked
    xor a
    jp $4f38
.clear
    ld a,1
    jp $4f38

Less:                           ; carry when signed BC < DE
    ld a,b
    xor d
    bit 7,a
    jr z,.same
    ld a,b
    rlca
    ret
.same
    ld a,c
    sub e
    ld a,b
    sbc d
    ret

Rise:
    ; DE = signed height * 8 - eye. Save sign for truncation toward zero.
    xor $80
    ld l,a
    add a
    sbc a
    ld h,a
    add hl,hl
    add hl,hl
    add hl,hl
    ld d,h
    ld e,l
    ld hl,sp+Eye+2
    ld a,e
    sub [hl]
    ld e,a
    inc hl
    ld a,d
    sbc [hl]
    ld c,a
    ld d,a
    bit 7,d
    jr z,.positive
    xor a
    sub e
    ld e,a
    ld a,0
    sbc d
    ld d,a
.positive
    ; A:HL = abs(delta)*n, at most 2082*64. Seven multiplier bits.
    ld a,[$c0cb]
    add a
    ld b,a
    ld hl,0
    xor a
    REPT 7
        add hl,hl
        rla
        sla b
        jr nc,:+
        add hl,de
        adc 0
:
    ENDR
    ; Carry the high product byte into the 16-bit restoring division.
    ; Reducing it mod i reproduces the C cast to int16_t on overflow.
    ld b,a
    ld a,[$c0ca]
    ld d,a
    ld a,b
.reduce
    cp d
    jr c,.divide
    sub d
    jr .reduce
.divide
    REPT 16
        add hl,hl
        rla
        cp d
        jr c,:+
        sub d
        inc l
:
    ENDR
    ld d,h
    ld e,l
    bit 7,c
    ret z
    xor a
    sub e
    ld e,a
    ld a,0
    sbc d
    ld d,a
    ret
OpeningEnd:
    ASSERT @ <= $4f38
