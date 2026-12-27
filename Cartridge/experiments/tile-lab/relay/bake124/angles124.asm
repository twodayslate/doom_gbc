; The three phase pages give the slope triplet for each actual ray.
; L retains the rounded heading supplied by the camera.
SECTION "Slope and bearing", ROMX[$4200], BANK[1]
Select:
    ld a,[$d6fd]
    add $7d
    ld d,a
    ldh a,[$ffa8]
    ld e,a
    ld a,[de]
    ld h,a
    ld b,[hl]
    inc h
    ld c,[hl]
    push bc
    ; Third page is the angular correction for that same slope pair.
    inc h
    ld b,h
    ld a,[$d61c]
    ld h,a
    ld l,[hl]
    ld h,b
    ldh a,[$ffae]
    add [hl]
    ld l,a
    ld h,$ae
    ld a,1
    ld [$4000],a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    xor a
    ld [$4000],a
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
SelectEnd:
    ASSERT @ <= $4243

; The first copy puts the yaw offsets in WRAM for the rasterizer.
; The slope selector now lives in ROM. Skip its former 20-byte copy.
SECTION "Next angular pass", ROMX[$440d], BANK[1]
Skip:
    ld a,l
    add 20
    ld l,a
    jr $4413
SkipEnd:
    ASSERT @ == $4413
