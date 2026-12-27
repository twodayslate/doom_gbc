; Player footprint in bank 250. The v105 entry has already saved the line,
; normal and destination in its stack frame. BC still holds signed ny.
; Keep the original full-width dot product as a fallback.
DEF FullSide EQU $4a07
DEF Crossed EQU $4b78
DEF Advance EQU $4cdf

SECTION "Player unit diagonals", ROMX[$497c], BANK[1]
Diagonal:
    ld hl,sp+11
    ld a,[hli]
    dec a
    or [hl]
    jp nz,FullSide             ; nx != 1
    inc bc
    ld a,c
    and $fd
    or b
    jr nz,FullSide             ; ny + 1 must be 0 or 2

    ld hl,sp+9
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,4
    add hl,de
    ld a,[hli]
    ld e,a
    ld a,[hli]
    ld d,a
    ld a,[hli]
    ld c,a
    ld b,[hl]

    ; Compute the negated displacements. With each in [-16384,16383]
    ; both their sum and their difference fit in a signed word.
    ld hl,sp+31
    ld a,e
    sub [hl]
    ld e,a
    inc hl
    ld a,d
    sbc [hl]
    ld d,a
    add $40
    bit 7,a
    jr nz,FullSide
    ld hl,sp+29
    ld a,c
    sub [hl]
    ld c,a
    inc hl
    ld a,b
    sbc [hl]
    ld b,a
    add $40
    bit 7,a
    jr nz,FullSide

    ld hl,sp+16
    bit 7,[hl]
    ld h,d
    ld l,e
    jr z,.sum
    ld a,l
    sub c
    ld l,a
    ld a,h
    sbc b
    ld h,a
    jr .test
.sum
    add hl,bc
.test
    ; Radius 16 and |nx| + |ny| = 2. Grazing at +/-32 is a miss.
    ld bc,31
    add hl,bc
    ld a,h
    and a
    jp nz,Advance
    ld a,l
    cp 63
    jp nc,Advance
    jp Crossed                 ; set crossing and check the live opening
DiagonalEnd:
    ASSERT @ <= FullSide
