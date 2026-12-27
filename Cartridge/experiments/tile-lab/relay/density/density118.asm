; The directory supplies BC = index bank and slot, DE = camera origin.
; Keep v117's camera shift calculation and its patched phase operand.
SECTION "Prepare fan",ROMX[$4100],BANK[1]
Camera:
    push de
    ld a,c
    ld [$d61e],a
    ld e,b
    ld hl,$4000
    call $3ea7
    pop de
    jp $4114
CameraEnd:
    ASSERT @ <= $4114

; Each index bank starts with this expander. The caller has selected
; scratch SRAM 1 only for the duration of the expansion and lookups.
SECTION "Unroll changes",ROMX[$4000],BANK[2]
Expand:
    ld a,1
    ld [$4000],a
    ld a,[$d61e]
    ld l,a
    ld h,0
    add hl,hl
    ld de,$40c0
    add hl,de
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,$ae00
.group
    ld a,[hli]
    REPT 8
        add a
        jr nc,:+
        ld b,[hl]
        inc hl
        ld c,[hl]
        inc hl
:
        push af
        ld a,b
        ld [de],a
        inc e
        ld a,c
        ld [de],a
        inc e
        pop af
    ENDR
    ld a,e
    and a
    jp nz,.group
    xor a
    ld [$4000],a
GroupBase:
    ld a,0
    ld [$d61e],a
    ret
ExpandEnd:
    ASSERT @ <= $40c0

; The original projector leaves the rounded yaw in $ffae, and HL
; now contains a signed byte displacement into the 128-way table.
SECTION "Subray",ROMX[$421e],BANK[1]
Subray:
    ldh a,[$ffae]
    add l
    ld l,a
    ld h,$ae
    ld a,1
    ld [$4000],a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    xor a
    ld [$4000],a
    ; Stream pointer uses 13 bits for a word offset and three for the
    ; low bank bits. One camera indexes up to eight consecutive banks.
    ld a,h
    rlca
    rlca
    rlca
    and 7
    ld b,a
    ld a,[$d61e]
    or b
    add hl,hl
    res 7,h
    set 6,h
    jp $d62c
SubrayEnd:
    ASSERT @ <= $4300
