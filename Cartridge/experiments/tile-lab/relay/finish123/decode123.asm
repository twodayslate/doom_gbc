; Input DE points to the encoded stream. HL advances through the SRAM
; page. Hold a decoded word in C (low) and A (high), across mask groups.
SECTION "Read changed bearings", ROMX[$4000], BANK[1]
Decode:
    ld a,1
    ld [$4000],a
    ld a,[$d61e]
    ld l,a
    ld h,0
    add hl,hl
    ld de,$40c0
    add hl,de
    ld a,[hli]
    ld d,[hl]
    ld e,a
    ld hl,$ae00
.group
    push af
    ld a,[de]
    inc de
    ld b,a
    pop af
    FOR i,8
        bit 7-i,b
        jr z,:+
        ld a,[de]
        inc de
        ld c,a
        ld a,[de]
        inc de
:
        ld [hl],c
        inc l
        IF i == 7
            ld [hl],a
            inc l
        ELSE
            ld [hli],a
        ENDC
    ENDR
    jr nz,.group
    xor a
    ld [$4000],a
    ASSERT @ <= $4098
    ds $4098-@,0
    ld a,0  ; Preserve each bank's group operand at $4099.
    ld [$d61e],a
    ret
DecodeEnd:
