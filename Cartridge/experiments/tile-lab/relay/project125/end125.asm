; Bank 115. Reuse the clamped signed-height page. The shift's carry
; selects the low bit of the projection index.
DEF publish EQU $446e
MACRO Project
    ld l,a
    ld h,$4e
    ld h,[hl]
    srl h
    ldh a,[$ffa3]
    rla
    ld l,a
ENDM

SECTION "Tall wall", ROMX[$43f3], BANK[1]
Roof:
    Project
    ld e,[hl]
    jp Surface
RoofEnd:
    ASSERT @ <= $4405

; Keep the wall's top and colour live when the floor is clipped.
; A short span already has the clipped bottom in A.
SECTION "Terminal projection", ROMX[$4d9c], BANK[1]
Surface:
    ldh a,[$ffa0]
    cp e
    jr c,.ceiling
.lower
    ld e,a
    ld a,b
    sub d
    ld d,a
    Project
    ld b,[hl]
    ld a,e
    cp b
    jr nc,.clamp
.clip
    ldh a,[$ffa1]
    cp b
    jr c,.short
    jr z,.short
    sub b
    push bc
    push de
    call $4bca
    pop de
    pop bc
    ld a,b
.short
    sub e
    jp z,publish
    jp c,publish
    ld b,a
    ldh a,[$ffa9]
    add e
    ld l,a
    ldh a,[$ffaa]
    adc 0
    ld h,a
    ld a,c
    cp 16
    jp nc,Stripe
    jp $4d16
.clamp
    ld b,a
    jr .clip
.ceiling
    push bc
    ld b,e
    ld c,0
    call $487b
    pop bc
    ldh a,[$ffa2]
    ld d,a
    ldh a,[$ffa0]
    jr .lower
SurfaceEnd:
    ASSERT @ <= $4df0

; The smallest walls only need the low nibble.
SECTION "Terminal two tones", ROMX[$496a], BANK[1]
Stripe:
    and $0f
    bit 0,e
    jr z,.even
    ld [hli],a
    dec b
    jp z,publish
.even
    swap c
    srl b
    jr z,.last
    res 6,c
    res 4,c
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
    jr nz,.loop
    jp nc,publish
.last
    ld [hl],a
    jp publish
StripeEnd:
    ASSERT @ <= $4994

; Material selection. Keep the full phase in HRAM for final rendering.
SECTION "Terminal orientation", ROMX[$42fe], BANK[1]
Phase:
    jr z,.void
    ldh a,[$ffa6]
    and a
    ldh a,[$ffc0]
    jr nz,.vertical
    rrca
    rrca
    ldh a,[$ffa7]
    jr nc,.plainX
    cpl
.plainX
    ld b,a
    ldh a,[$ffad]
    add b
    ldh [$ff9c],a
    ld b,a
    ldh a,[$ffa3]
    ; A range sentinel enters with A = $fe, so it also selects $34.
.void
    ld c,$34
    cp 68
    jr nc,.probe
    ld c,4
    cp 55
    jr nc,.probe
    ld a,b
    and 63
    jr .lookup
.vertical
    rrca
    ldh a,[$ffa7]
    jr nc,.plainY
    cpl
.plainY
    ld b,a
    ldh a,[$ffac]
    add b
    ldh [$ff9c],a
    ld b,a
    ldh a,[$ffa3]
    ld c,$35
    cp 68
    jr nc,.probe
    ld c,5
    cp 55
    jr nc,.probe
    ld a,b
    and 63
    or 64
.lookup
    ld l,a
    ld h,$54
    ld c,[hl]
.probe
    ldh a,[$ffa0]
    and a
    jp nz,$43e7
    ldh a,[$ffa1]
    cp 28
    jp nz,$43e7
    ldh a,[$ffa4]
    ld l,a
    ld h,$49
    ld a,[hl]
    inc a
    jp z,$43e7
    nop
PhaseEnd:
    ASSERT @ == $4364
