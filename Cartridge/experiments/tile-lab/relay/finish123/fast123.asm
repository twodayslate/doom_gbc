; Merge the two Hangar subrays without changing the packed tags, resident
; edge matrix, sprite depths, SRAM selection or the trace hook addresses.
SECTION "Paired surface merge", ROMX[$5500], BANK[1]
Combine:
    ld a,[$d6fd]
    and a
    jp nz,.right
    ld hl,$c1b8
    ld de,$b000
    FOR i,20
        ld a,[hli]
        ld [de],a
        inc e
        ld a,[hli]
        ld [de],a
        inc e
        inc l
        IF i == 17 ; $c1ff -> $c200
            inc hl
        ELSE
            inc l
        ENDC
    ENDR
    ld hl,$d000
    ld de,$a400
    ld bc,$0e8e ; 14 rows, tag 142
.left
    REPT 20
        ld a,[hli]
        cp c
        call z,.riseLeft
        ld [de],a
        inc e
    ENDR
    ld a,l
    add 12
    ld l,a
    ld e,a
    jr nc,.same
    inc h
    inc d
.same
    dec b
    jp nz,.left
    jr .exit
.riseLeft
    push hl
    dec l
    set 1,h
    ld l,[hl]
    ld h,$5a
    ld a,[hl]
    pop hl
    ret
    ASSERT @ <= $566e
    ds $566e-@,0
.exit
    xor a
    ld [$4000],a
    ret
.right
    ld hl,$d000
    ld bc,$a400
.row
    ; HL points directly at the right tag. Compare in place. Inline the
    ; lookup for differing tags, calling out only for a right riser.
    REPT 20
        ld a,[bc]
        cp [hl]
        jr z,:+
        ld e,a
        ld d,$5b
        ld a,[de]
        ld d,a
        ld a,[hl]
        cp 142
        call z,.riseRight
        ld e,a
        ld a,[de]
        and a
        jr z,:+
        set 1,h
        ld [hl],a
        res 1,h
        ld [hl],142
:
        inc c
        inc l
    ENDR
    ld a,l
    add 12
    ld l,a
    ld c,a
    jr nc,.check
    inc b
    inc h
.check
    bit 0,h
    jp z,.row
    cp $c0
    jp c,.row
    ld hl,$b000
    ld de,$c1b8
    FOR j,20
        ld a,[hli]
        ld [de],a
        inc e
        ld a,[hli]
        ld [de],a
        inc e
        inc e
        IF j == 17
            inc de
        ELSE
            inc e
        ENDC
    ENDR
    ld hl,$a100
    xor a
.invalidate
    REPT 64
        ld [hli],a
    ENDR
    cp l
    jr nz,.invalidate
    jp .exit
.riseRight
    push hl
    set 1,h
    ld l,[hl]
    ld h,$5a
    ld a,[hl]
    pop hl
    ret
CombineEnd:
    ASSERT @ <= $5a00
