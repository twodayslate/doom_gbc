DEF eye EQU $ffa2
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF tip EQU $ff9c
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
; At $4687 the renderer ruled out bottomY <= tip. Each projected near
; floor row is at or below the crest in the monotone projection table.
; When topY < tip it cannot also cover the near floor. Clipped crests
; still take the general painter, including fully hidden surfaces.
SECTION "Projected deck", ROMX[$422c], BANK[1]
Deck:
    ldh a,[tip]
    ld d,a
    ldh a,[topY]
    cp d
    jp nc,Clipped
    ldh a,[eye]
    ld e,a
    ld a,b
    sub e
    ld e,a
    jr nc,.okay
    xor a
.okay
    cp 40
    jr c,.valid
    ld a,39
.valid
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld b,[hl]
    jp Paint
DeckEnd:
    ASSERT @ <= $4250
SECTION "Ceiling clip", ROMX[$46cd], BANK[1]
Clipped:
    push bc
    call $47e6
    pop bc
    ldh a,[topY]
    ld e,a
    ldh a,[tip]
    cp e
    jr z,.full
    ld a,c
    and $38
    ld c,a
.full
    ldh a,[bottomY]
    sub e
    jp z,$46c5
    jp c,$46c5
    jp Solid
ClippedEnd:
    ASSERT @ <= $46ea
SECTION "Face", ROMX[$5620], BANK[1]
Paint:
    ; E holds the signed near height, B its projected row and D the
    ; visible tip. Keep the one-row highlight even if they coincide.
    ldh a,[bottomY]
    sub b
    jr z,.skip
    jr c,.skip
    push bc
    ld c,e
    inc c
    inc c
    call $480f
    pop bc
    ldh a,[tip]
    ld e,a
    ld a,b
    sub e
    jr nz,Solid
    ld a,c
    and $38
    or 6
    ld c,a
    ld b,1
    jr Solid.emit
.skip
    ld e,d
    ldh a,[bottomY]
    sub e
Solid:
    dec a
    ld b,a
    ld a,e
    ldh [bottomY],a
    jr nz,.more
    ld a,c
    and 7
    jr z,.more
    ld a,c
    or 7
    ld c,a
.more
    inc b
.emit
    ldh a,[far]
    ldh [near],a
    ldh a,[$ffa8]
    add $d4
    ld l,a
    ld h,$d6
    ld [hl],e
    ldh a,[outLo]
    add e
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,c
    ld [hli],a
    dec b
    jr z,.finish
    and $38
    dec b
    jr z,.toe
    srl b
    jr nc,.loop
    ld [hli],a
    jr z,.toe
.loop
    ld [hli],a
    ld [hli],a
    dec b
    jr nz,.loop
.toe
    or 5
    ld [hl],a
.finish
    ldh a,[topY]
    cp e
    jp c,$419f
    jp $411d
FaceEnd:
    ASSERT @ <= $5690
