; Bank 242, move_missile. Caller provides a 0..15 slot in A, steps in E.
; Preserve the original 59-byte stack layout, including the second-half
; continuation at $5f4a. A shot is eight bytes, a flight six bytes.
SECTION "Initialize shot", ROMX[$5e9f], BANK[1]
Init:
    add sp,-59
    ld hl,sp+55
    ld [hld],a
    ld [hl],e
    ld c,a
    add a
    add c
    add a
    ld b,a
    ld hl,sp+57
    ld [hld],a
    xor a
    ld [hl],a
    ld hl,sp+58
    ld [hl],a
    ld a,c
    add a
    add a
    add a
    ld d,$dd
    cp 48
    jr nc,.ext
    add $e0
    jr nc,.base
    inc d
    jr .base
.ext
    sub 48
.base
    ld hl,sp+2
    ld [hl],c
    inc hl
    ld [hl],0
    inc hl
    ld [hli],a
    ld [hl],d
    inc hl
    ld c,a
    ld a,b
    add $50
    ld b,a
    ld [hli],a
    ld a,$dd
    ld [hli],a
    xor a
    ld [hli],a
    ld a,1
    cp e
    ld a,0
    rla
    ld [hli],a
    ld a,c
    add 6
    ld [hli],a
    ld [hl],d
    inc hl
    inc a
    ld [hli],a
    ld [hl],d
    inc hl
    ld a,b
    add 2
    ld [hli],a
    ld a,$dd
    ld [hli],a
    ld a,c
    ld [hli],a
    ld [hl],d
    inc hl
    add 2
    ld [hli],a
    ld [hl],d
    inc hl
    ld [hl],b
    inc hl
    ld a,$dd
    ld [hli],a
    ld a,c
    add 4
    ld [hli],a
    ld [hl],d
    inc hl
    ld a,b
    add 4
    ld [hli],a
    ld [hl],$dd
    jp $5f9b
    ASSERT @ <= $5f4a
SECTION "Existing shot loop", ROMX[$5f4a], BANK[1]
ContinueShot:
    jp $5f9b
InitEnd:

; Bias both signed high bytes before comparing the two 16-bit heights.
MACRO Height
    ld a,[hl]
    sra a
    ld b,a
    ld a,0
    rra
    ld c,a
    ld a,b
    xor $80
    ld b,a
ENDM
MACRO SetCoord
    ld hl,sp+\1
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ld hl,sp+\2
    ld a,[hli]
    ld [de],a
    inc de
    ld a,[hl]
    ld [de],a
ENDM
SECTION "Missile height", ROMX[$608d], BANK[1]
Admit:
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,h
    add $c5
    ld h,a
    ld d,h
    ld e,l
    ld hl,sp+52
    ld [hl],e
    inc hl
    ld [hl],d
    ld h,d
    ld l,e
    Height
    ld hl,sp+50
    ld a,[hli]
    ld e,a
    ld a,[hl]
    ld d,a
    xor $80
    ld h,a
    ld a,e
    sub c
    ld a,h
    sbc b
    jp c,$6706
    ld hl,sp+30
    ld [hl],e
    inc hl
    ld [hl],d
    ld hl,sp+57
    ld a,e
    add 128
    ld [hli],a
    ld e,a
    ld a,d
    adc 0
    ld [hl],a
    xor $80
    ld d,a
    ld hl,sp+52
    ld a,[hli]
    ld h,[hl]
    ld l,a
    inc hl
    Height
    ld a,c
    sub e
    ld a,b
    sbc d
    jp c,$6706
    SetCoord 16,26
    SetCoord 18,28
    SetCoord 20,50
    ld hl,sp+55
    ld a,[hl]
    add $d0
    ld c,a
    ld b,$dd
    ld hl,sp+50
    ld a,[hli]
    add a
    ld a,[hl]
    rla
    dec a
    ld [bc],a
    jp $616d
AdmitEnd:
    ASSERT @ <= $616d
