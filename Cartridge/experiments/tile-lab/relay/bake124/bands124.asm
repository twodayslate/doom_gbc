; Original v123 bank 115 entry points. Keep the projection page parity
; in carry so the same 40 x 128 table and depth interpolation still apply.
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
MACRO Page
    ld l,a
    ld h,$4e
    xor a
    add [hl] ; $d4 + clamped signed height, carry clear
    rra
    ld h,a
ENDM
MACRO Row
    Page
    ldh a,[depth]
    rla
    ld l,a
ENDM

; Store a visibility clip at the precomputed base + active count.
MACRO Support
    ld a,l
    scf
    rra
    ld l,a
    ld h,$58
    ld e,[hl]
    ldh a,[$ff70]
    ld c,a
    ld a,7
    ldh [$ff70],a
    ldh a,[$ffa8]
    add $c0
    ld l,a
    ld h,$d3
    ld a,[hl]
    cp 8
    jr nc,.full
    inc [hl]
    ld h,$4f
    add [hl]
    ld h,$d5
    ld l,a
    ld [hl],b
    add a
    ld l,a
    ld a,$69
    adc a
    ld h,a
    ld [hl],e
    inc l
    ld a,d
    add a
    add a
    ld [hl],a
    ld a,1
    ld [$ce04],a
.full
    ld a,c
    ldh [$ff70],a
ENDM

SECTION "Drop",ROMX[$4000],BANK[1]
Drop:
    ldh a,[eye]
    ld h,a
    ld a,b
    sub h
    Row
    ld a,[hl]
    cp 28
    jr nc,$406f
    ld d,a
    Support
    jr $4054
DropEnd:
    ASSERT @ <= $4054

SECTION "Dry",ROMX[$4235],BANK[1]
Dry:
    ldh a,[eye]
    ld e,a
    ld a,b
    sub e
    ld e,a
    Row
    ld b,[hl]
    jp $5620
DryEnd:
    ASSERT @ <= $4250

SECTION "Terminal ceiling",ROMX[$43f3],BANK[1]
Roof:
    Page
    jp $4d9c
RoofEnd:
    ASSERT @ <= $4402

SECTION "Near ceiling",ROMX[$466a],BANK[1]
Near:
    Row
    ld b,[hl]
    ldh a,[topY]
    cp b
    jp nc,$4d2a
    jp $4d33
NearEnd:
    ASSERT @ <= $4687

SECTION "Sky address",ROMX[$4740],BANK[1]
Sky:
    ldh a,[$ffae]
    rra
    and $7e
    ld l,a
    ld h,$4f
    ld a,[hli]
    ld h,[hl]
    add e
    ld l,a
    ld e,c
SkyEnd:

SECTION "Deck",ROMX[$47ee],BANK[1]
Deck:
    Row
    ld a,[hl]
    cp 28
    ret nc
    ld b,a
    jr $4804
DeckEnd:
    ASSERT @ <= $4804

SECTION "Portal ceiling",ROMX[$4860],BANK[1]
Inner:
    Row
    ld a,[hl]
    and a
    ret z
    ld c,0
    jr $4876
InnerEnd:
    ASSERT @ <= $4877

SECTION "Far ceiling",ROMX[$48c9],BANK[1]
Far:
    Row
    ld a,[hl]
    ld c,7
    ld e,a
    ld a,[$c1b1]
    inc a
    ld a,e
    jp nz,$4527
    and a
    ret z
    jr $4876
FarEnd:
    ASSERT @ <= $48ea

SECTION "Lower",ROMX[$4c6d],BANK[1]
Lower:
    Row
    ld d,[hl]
    ldh a,[topY]
    cp d
    jp c,$407d
    ld l,e
    ld h,$d8
    jp $41c7
LowerEnd:
    ASSERT @ <= $4c90

SECTION "Rise",ROMX[$4c9f],BANK[1]
Rise:
    Row
    ld a,[hl]
    cp 28
    jp nc,$46c5
    ld d,a
    ldh [$ff9c],a
    push bc
    ld b,e
    push hl
    Support
    jp $4687
RiseEnd:
    ASSERT @ <= $4cfe

SECTION "Terminal floor",ROMX[$4db7],BANK[1]
Terminal:
    Row
    ld b,[hl]
    ld a,e
    cp b
    jr nc,.clamp
.clip
    ldh a,[bottomY]
    sub b
    jr c,.short
    jr z,.short
    push bc
    push de
    call $4bca
    pop de
    pop bc
    ld a,b
    sub e
    jp $4d00
.short
    add b
    sub e
    jp $4d00
.clamp
    ld b,a
    jr .clip
TerminalEnd:
    ASSERT @ <= $4df0
