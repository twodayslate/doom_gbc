; Link into bank 115 after the v115 cartridge. The terminal wall needs
; its opening and trim operands again after the floor painter returns.
SECTION "Terminal floor return", ROMX[$4dd1], BANK[1]
Lower:
    push bc
    push de
    call Deck
    pop de
    pop bc
    ld a,b
    sub e
    jp $4d00
LowerEnd:
    ASSERT @ <= $4de0

; B = projected floor after clipping, D = signed floor height,
; A = exposed floor span. The active opening advances only on entry.
; Both painters finish with RET. Let that return go straight to Lower.
SECTION "Terminal floor dispatch", ROMX[$4bca], BANK[1]
Deck:
    ld e,b
    ld b,a
    ld a,e
    ldh [$ffa1],a
    cp 12
    jr c,.fallback
    ld a,d
    add 2
    cp 22
    jr nc,.fallback
    ld c,a
    ldh a,[$ffa4]
    or $80
    ld l,a
    ld h,$59
    ld a,[hl]
    bit 7,a
    jp z,$4d45
    and 15
    ld c,a
    jp $4832
.fallback
    ld c,7
    jp $4832
DeckEnd:
    ASSERT @ <= $4c60

; Hits and misses now fall directly into the cache probe after the
; warm-camera check. The same tag test as the projector can terminate
; copies: sector IDs are below 126, final records have bit 7 set.
SECTION "Turn reuse", ROMX[$40d1], BANK[1]
Turn:
    ld a,1
    ld [$4000],a
    ld h,$a1
    ld a,[$d555]
    cp [hl]
    jr nz,$410f
    inc h
    ld a,[hl]
    ldh [$ff9d],a
    ld a,l
    swap a
    rlca
    ld h,a
    and $e0
    ld l,a
    ld a,h
    and $0f
    add $a4
    ld h,a
    ld de,$d700
.copy
    REPT 4
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    add a
    jr nc,.copy
    jp $418d
TurnEnd:
    ASSERT @ <= $410f
