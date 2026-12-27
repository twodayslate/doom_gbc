; The rasterizer still uses 28 bands per column and the same 40 x 128
; projection table. Each ramp is addressed through a pair in bank 115.
DEF eye EQU $ffa2
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF far EQU $ffaf
DEF tip EQU $ff9c
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF next EQU $4263
DEF solid EQU $47b3

SECTION "Ramp row", ROMX[$4d45], BANK[1]
Ramp:
    ; A is the material base, C the ramp level, E the first band.
    add c
    add a
    ld l,a
    ld h,$4b
    ld a,[hli]
    ld d,[hl]
    add e
    ld l,a
    ld h,b
    ldh a,[outLo]
    add e
    ld c,a
    ldh a,[outHi]
    adc 0
    ld b,a
    ld e,l
    ld a,h
    add a
    add a
    cpl
    add $66
    ld l,a
    ld h,$55
    jp hl
RampEnd:
    ASSERT @ <= $4d6e

; Read the projected row from the clamped level. E keeps the signed
; floor delta so visible surfaces can select their original color.
MACRO Project
    ldh a,[eye]
    ld e,a
    ld a,b
    sub e
    ld e,a
    jr c,.low
    cp 40
    jr nc,.high
.valid
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
ENDM

; Dry risers. Keep the crest material in C until the near floor actually
; needs painting. The caller replaces B with the crest position.
SECTION "Dry mouth", ROMX[$422c], BANK[1]
DryEntry:
    call Dry
    nop
    nop
DryEntryEnd:
    ASSERT @ == $4231
SECTION "Dry surface", ROMX[$4b78], BANK[1]
Dry:
    Project
    ldh a,[bottomY]
    cp [hl]
    ret c
    ret z
    ld b,[hl]
    ldh a,[topY]
    cp b
    jr c,.show
    ld b,a
.show
    ldh a,[bottomY]
    sub b
    ret c
    ret z
    push bc
    ld c,e
    inc c
    inc c
    call $480f
    pop bc
    ret
.low
    xor a
    jr .valid
.high
    ld a,39
    jr .valid
DryEnd:
    ASSERT @ <= $4bb0

; The sector ink table is checked by the linker. Wet sectors use a
; solid floor. Draw the edge and that floor with one output pointer.
SECTION "Wet mouth", ROMX[$46ae], BANK[1]
WetEntry:
    ldh a,[far]
    ldh [near],a
    jp Wet
WetEntryEnd:
SECTION "Wet surface", ROMX[$4bb0], BANK[1]
Wet:
    Project
    ld d,[hl]
    ; The first band is max(top,crest). Remember the bright lip only
    ; when visible. A short rise always starts with a highlight.
    ldh a,[tip]
    ld b,a
    ldh a,[topY]
    cp b
    jr c,.lip
    ld b,a
    ld a,c
    cp 5
    ld c,3
    jr nc,.bound
    jr .short
.lip
    ld a,c
    cp 5
    ld c,11
    jr nc,.bound
.short
    ld c,14
.bound
    ldh a,[bottomY]
    cp b
    jp c,next
    jp z,next
    ld h,a
    ld a,b
    ldh [bottomY],a
    ; Monotone projection guarantees the near row is no higher than
    ; the unclipped crest. Clip the split against both visible limits.
    cp d
    jr c,.lower
    ld d,a
.lower
    ld a,h
    sub d
    jr nc,.floor
    ld d,h
    xor a
.floor
    ld h,a
    ld a,d
    sub b
    ld l,a
    ; H = number of wet floor bands, L = number of edge bands.
    ld a,e
    add 2
    ld e,7
    cp 22
    jr nc,.address
    ld a,d
    cp 12
    jr c,.address
    ld e,10
.address
    ld d,h
    ldh a,[outLo]
    add b
    ld b,l
    ld l,a
    ldh a,[outHi]
    adc 0
    ld h,a
    ld a,b
    and a
    jr z,.water
    bit 3,c
    jr z,.body
    ld a,11
    ld [hli],a
    dec b
    jr z,.water
.body
    ld a,c
    and 7
    call solid
.water
    ld a,d
    and a
    jp z,next
    ld b,d
    ld a,e
    call solid
    jp next
.low
    xor a
    jp .valid
.high
    ld a,39
    jp .valid
WetEnd:
    ASSERT @ <= $4c60

; The support record has already been stored. Reject hidden drops
; before loading the top limit and preparing the ramp.
SECTION "Drop bounds", ROMX[$4054], BANK[1]
Drop:
    ldh a,[bottomY]
    sub d
    jr z,DropNext
    jr c,DropNext
    ld e,a
    ldh a,[eye]
    ld c,a
    ld a,b
    sub c
    add 2
    ld c,a
    ld b,d
    ldh a,[topY]
    cp b
    jp nc,Clamp
    ld a,e
    call $480f
DropNext:
    ldh a,[far]
    ldh [near],a
    jp $419f
DropEnd:
    ASSERT @ == $4076
SECTION "Clipped drop", ROMX[$46bd], BANK[1]
Clamp:
    call $4804
    jp DropNext
ClampEnd:
    ASSERT @ <= $46c5
