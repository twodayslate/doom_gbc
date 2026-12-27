; Bank 115. L = near sector, E = near sector, C = far sector,
; B = near ceiling, A = far ceiling. Preserve the sector pair when
; no cap needs painting, even if the adjacent ceiling heights differ.
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF topY EQU $ffa0

SECTION "Ceiling dispatch", ROMX[$41c4], BANK[1]
Route:
    jr nz,Height
RouteEnd:

SECTION "Ascending ceiling", ROMX[$41dd], BANK[1]
Height:
    jp c,$4c60
    ld a,[$c1b1]
    inc a
    jr nz,Active
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    ld l,a
    ld h,$4e
    ld h,[hl]
    srl h
    ldh a,[depth]
    rla
    ld l,a
    ld b,[hl]
    ldh a,[topY]
    cp b
    jp nc,$4c7f
    ld c,0
    call $487b
    ASSERT @ <= $4201
    ds $4201-@,0
Reload:
    ldh a,[$ffa4]
    ld l,a
    ld h,$d8
    ld b,[hl]
    ldh a,[$ffaf]
    ld l,a
    jr $41c9
HeightEnd:
    ASSERT @ <= $4214

SECTION "Moving aperture", ROMX[$4c65], BANK[1]
Door:
    jp nz,Active
DoorEnd:

SECTION "Both ceiling faces", ROMX[$420c], BANK[1]
Active:
    call $485b
    call $48bf
    jr Reload
ActiveEnd:
    ASSERT @ <= $4214
