; Terminal wall work in bank 115. Keep all shared entry points fixed.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF axis EQU $ffa6
DEF offset EQU $ffa7
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF direction EQU $ffc0
DEF phase EQU $ff9c
DEF publish EQU $446e
DEF flat EQU $4832

; Near ceilings request material zero. The far strip requests a solid 7.
; Check for the common flat case before sky and patterned ceilings.
SECTION "Ceiling dispatch", ROMX[$488a], BANK[1]
Choose:
    ldh a,[near]
    ld l,a
    ld h,$49
    ld a,[hl]
    and a
    jr z,flat
    inc a
    jr z,.sky
    ld a,c
    and a
    jr nz,flat
    ld c,[hl]
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    jp $5690
.sky
    ld a,c
    and a
    jp z,$4c90
    ldh a,[$ffaf]
    ld l,a
    ld a,[hl]
    inc a
    jp nz,flat
    jp $4c90
ChooseEnd:
    ASSERT @ <= $48bf

; On a terminal wall E is the projected ceiling and A is topY.
; No rows are visible when the aperture has closed. Keep the wall ink
; and floor in BC on the solid path instead of saving them to the stack.
SECTION "Terminal ceiling", ROMX[$4da6], BANK[1]
Entry:
    jp Upper
EntryEnd:

SECTION "Plain ceiling", ROMX[$4b78], BANK[1]
Upper:
    ld d,a
    ldh a,[near]
    ld l,a
    ld h,$49
    ld a,[hl]
    and a
    jr nz,.rare
    ldh a,[bottomY]
    cp e
    jr nc,.ready
    cp d
    jr c,.exit
    jr z,.exit
    ld e,a
.ready
    ld a,e
    ldh [topY],a
    sub d
    ld e,a
    ldh a,[outLo]
    add d
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    xor a
    srl e
    jr nc,.two
    ld [hli],a
    jr z,.exit
.two
    srl e
    jr nc,.four
    ld [hli],a
    ld [hli],a
    jr z,.exit
.four
    REPT 4
        ld [hli],a
    ENDR
    dec e
    jr nz,.four
.exit
    jp $4dae
.rare
    ld a,d
    push bc
    ld b,e
    ld c,0
    jp $4daa
UpperEnd:
    ASSERT @ <= $4bca

; Handle an odd number of pairs on entry and unroll four pairs per
; loop. The odd final band is always the low nibble.
SECTION "Long walls", ROMX[$496a], BANK[1]
Pair:
    and $0f
    bit 0,e
    jr z,.even
    ld [hli],a
    dec b
    jp z,publish
.even
    swap c
    res 6,c
    res 4,c
    srl b
    jr z,.last
    bit 0,b
    jr nz,.odd
.loop
    ld [hl],c
    inc l
    ld [hli],a
    dec b
.odd
    ld [hl],c
    inc l
    ld [hli],a
    dec b
    jr z,.end
    ld [hl],c
    inc l
    ld [hli],a
    dec b
    ld [hl],c
    inc l
    ld [hli],a
    dec b
    jr nz,.loop
.end
    jp nc,publish
.last
    ld [hl],a
    jp publish
PairEnd:
    ASSERT @ <= $49a0

; Index the same 16-band floor pattern directly. The terminal painter
; already knows the floor delta, wall top, wall ink and clipped start.
; Preserve the wall operands, but avoid the general floor setup.
SECTION "Terminal lower", ROMX[$4dd1], BANK[1]
Lower:
    jp Deck
LowerEnd:
SECTION "Direct terminal floor", ROMX[$4bca], BANK[1]
Deck:
    push bc
    push de
    ld e,b
    ld b,a
    ld a,e
    ldh [bottomY],a
    cp 12
    jr c,.fallback
    ld a,d
    add 2
    cp 22
    jr nc,.fallback
    ld c,a
    ldh a,[near]
    or $80
    ld l,a
    ld h,$59
    ld a,[hl]
    bit 7,a
    jr nz,.liquid
    call $4d45
    jp $4dd9
.liquid
    and 15
    jr .solid
.fallback
    ld a,7
.solid
    ld c,a
    call flat
    jp $4dd9
DeckEnd:
    ASSERT @ <= $4c60

; All 16 possible writes start at or below band 12. Private posts
; that span two pages cross at bands 4 or 8, before the first write.
SECTION "Floor output", ROMX[$5525], BANK[1]
Bands:
    REPT 15
        ld a,[de]
        ld [bc],a
        inc e
        inc c
    ENDR
    ld a,[de]
    ld [bc],a
    ret
BandsEnd:
    ASSERT @ == $5564
