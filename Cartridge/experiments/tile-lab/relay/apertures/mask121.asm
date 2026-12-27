; Equivalent replacements for the tile leasing and grille compositor
; in bank 235. Keep the original tile DMA and alias restoration routines.
DEF SolidIds EQU $502f
DEF WriteTile EQU $5049
DEF ReserveStatic EQU $6049

SECTION "Lease a tile", ROMX[$525b], BANK[1]
Allocate:
    ; Return BC as the tile id or $0100 for exhausted. Both NEXT_ID
    ; and ALLOCATED_LIMIT are 16-bit, including the 255 -> 256 carry.
    ; Signed tile numbering does not affect the 256-byte occupancy pages.
    ld hl,$b2c1
    ld a,[hld]
    and a
    jr nz,.full
    ld l,[hl]
    ld h,$a5
.search
    ld a,[hl]
    and a
    jr z,.found
    inc l
    jr nz,.search
    ld hl,$b2c0
    xor a
    ld [hli],a
    inc a
    ld [hl],a
.full
    ld bc,256
    ret
.found
    ld [hl],1
    inc h
    ld [hl],1
    ld c,l
    ld b,0
    inc l
    ld a,l
    ld hl,$b2c0
    ld [hli],a
    jr nz,.samePage
    inc [hl]
.samePage
    ld l,$ce
    ld [hli],a
    ld a,c
    inc a
    ld a,0
    jr nz,.limit
    inc a
.limit
    ld [hl],a
    ret
AllocateEnd:
    ASSERT @ <= $52ac

; Reserve background tiles only, skipping hidden cells and bank-one
; patterns. On the new page also accumulate prior ownership. A zero
; accumulator means there is no reason to scan again for sprite aliases.
MACRO ReserveCells
    ldh [$ff70],a
    ld hl,$d200
    ld de,$a500
    ld b,14
    ld c,0
.row
    ld a,1
.group
    REPT 5 + 5 * \1
        bit 3,[hl]
        jr nz,:+
        dec h
        dec h
        ld e,[hl]
        inc h
        inc h
        ld [de],a
        IF \1
            dec d
            ld a,[de]
            inc d
            or c
            ld c,a
            ld a,1
        ENDC
:
        inc l
    ENDR
    ld a,l
    and 31
    cp 20
    ld a,1
    jp nz,.group
    ld a,l
    add 12
    ld l,a
    jr nc,.stay
    inc h
.stay
    dec b
    jp nz,.row
ENDM

SECTION "Reserve map", ROMX[$6a44], BANK[1]
Reserve:
    ReserveCells 0
    ret
ReserveEnd:
    ASSERT @ <= $6acf

SECTION "Check for old sprite aliases", ROMX[$6c10], BANK[1]
Back:
    ReserveCells 1
    ld a,c
    and a
    jp z,$542c
    jp $5382
BackEnd:
    ASSERT @ <= $6d00

SECTION "Prepare atlas", ROMX[$52d2], BANK[1]
Prepare:
    add sp,-24
    ld hl,$c2f6
    ld a,$ff
    ld [hli],a
    ld [hl],a
    ld a,7
    ldh [$ff70],a
    ld hl,$de00
    ld de,$a400
    ld b,16
.old
    REPT 16
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    dec b
    jr nz,.old
    xor a
    ld hl,$a500
    ld b,16
    call Fill
    ld hl,$b100
    ld b,14
    call Fill
    ld hl,$b2ce
    ld [hli],a
    ld [hl],a
    ld l,$c0
    ld [hli],a
    ld [hl],a
    ld a,[$c2ff]
    and a
    jr z,.scratch
    ld a,[$c2fe]
    and a
    jr nz,.scratch
    ld e,254
    ld hl,ReserveStatic
    call $3ea7
.scratch
    xor a
    ld hl,$b860
    ld b,1
    call Fill
    ld hl,$ba00
    ld b,8
    call Fill
    ld de,SolidIds
    ld h,$a5
    ld b,4
.solid
    ld a,[de]
    ld l,a
    ld [hl],1
    inc e
    dec b
    jr nz,.solid
    ld a,[$c2db]
    and a
    call nz,Reserve
    ld a,[$c2dc]
    and a
    ld a,[$c289]
    jp nz,Back
    call Reserve
    jp $542c
PrepareEnd:
    ASSERT @ <= $5382

SECTION "Grille cache miss", ROMX[$6985], BANK[1]
New:
    ; The four 2-bit quadrant values form a uniform tile exactly when
    ; rotating by two leaves the packed code unchanged.
    push de
    push af
    rlca
    rlca
    ld c,a
    pop af
    push af
    cp c
    jr z,.solid
    call Allocate
    ld a,b
    and a
    jr nz,.fallback
    pop af
    push af
    ld hl,$bf80
    push bc
    push af
    call .rows
    pop af
    swap a
    call .rows
    pop bc
    push bc
    ld a,c
    ld de,$bf80
    call WriteTile
    pop bc
    jr .store
.fallback
    pop af
    push af
.solid
    and 3
    add LOW(SolidIds)
    ld l,a
    ld h,HIGH(SolidIds)
    ld c,[hl]
.store
    pop af
    ld l,a
    ld h,$af
    ld [hl],c
    ld b,c
    pop de
    ; Rejoin grille_tile at its register write path, including id 255.
    jp $6ad8
.rows
    and 15
    add a
    add LOW(Nibbles)
    ld e,a
    ld d,HIGH(Nibbles)
    ld a,[de]
    ld b,a
    inc e
    ld a,[de]
    ld c,a
    REPT 4
        ld [hl],b
        inc l
        ld [hl],c
        inc l
    ENDR
    ret
NewEnd:
    ASSERT @ <= $6a00

SECTION "Four-pixel quads", ROMX[$6a00], BANK[1]
Nibbles:
    FOR i,16
        db ((i & 1) * 240) | (((i >> 2) & 1) * 15)
        db (((i >> 1) & 1) * 240) | (((i >> 3) & 1) * 15)
    ENDR
Fill:
    REPT 32
        ld [hli],a
    ENDR
    dec b
    jr nz,Fill
    ret
NibblesEnd:
    ASSERT @ <= $6acf

SECTION "Grille coverage", ROMX[$6afb], BANK[1]
Paint:
    ld hl,$af00
    ld a,$ff
    ld b,8
    call Fill
    ldh a,[$ff70]
    ld b,a
    ld c,0
    ld hl,$dd00
.column
    push bc
    push hl
    ld a,6
    ldh [$ff70],a
    ld a,[hli]
    or [hl]
    jr nz,.active
    ld de,17
    add hl,de
    ld a,[hli]
    or [hl]
    jr z,.next
.active
    pop de
    push de
    ; Interleave seven pairs of left/right mask bytes on the stack.
    ; The saved lane address follows at +14, column and bank at +16.
    add sp,-14
    ld hl,sp+0
    call Lane
    ld hl,sp+14
    ld a,[hli]
    ld d,[hl]
    ld e,a
    ld hl,18
    add hl,de
    ld d,h
    ld e,l
    ld hl,sp+1
    call Lane
    ld hl,sp+17
    ld a,[hld]
    ldh [$ff70],a
    ld e,[hl]
    ld d,0
    ld hl,sp+0
.pair
    ; One pair supplies two 8-pixel-high map cells. Skip both only
    ; when all four samples on each side are transparent.
    ld a,[hli]
    ld b,a
    ld a,[hli]
    ld c,a
    or b
    jr z,.none
    push hl
    call Tile
    ld a,e
    add 32
    ld e,a
    jr nc,.same
    inc d
.same
    swap b
    swap c
    call Tile
    pop hl
    ld a,32
    jr .advance
.none
    ld a,64
.advance
    add e
    ld e,a
    jr nc,.stay
    inc d
.stay
    bit 0,d
    jr z,.pair
    cp $c0
    jr c,.pair
    add sp,14
.next
    pop hl
    pop bc
    ld de,36
    add hl,de
    inc c
    ld a,c
    cp 20
    jr nz,.column
    ld a,b
    ldh [$ff70],a
    ret

Tile:
    ld a,b
    and 15
    ld l,a
    ld a,c
    and 15
    jr nz,.live
    or l
    ret z
    xor a
.live
    push bc
    ld h,HIGH(Quads)
    ld b,[hl]
    add 16
    ld l,a
    ld a,[hl]
    or b
    push de
    call $6acf
    pop de
    pop bc
    ret

; DE = two mask layers, HL = output with stride two.
Lane:
    push hl
    ld a,[de]
    ld c,a
    inc de
    ld a,[de]
    ld b,a
    inc de
    ld hl,7
    add hl,de
    ld a,[hli]
    or [hl]
    jr z,.single
    dec hl
    push hl
    ld a,b
    or c
    jr z,.back
    pop hl
    push hl
    ld a,[hli]
    sub c
    ld a,[hl]
    sbc b
    jr c,.back
    pop hl
    inc hl
    inc hl
    ld b,h
    ld c,l
    jr .combine
.back
    pop hl
    inc hl
    inc hl
    ld b,d
    ld c,e
    ld d,h
    ld e,l
.combine
    pop hl
    push bc
    push hl
    call .copy
    pop hl
    pop de
    ; The nearer layer is already written. Apply the farther layer
    ; only to the empty 2-bit samples in each packed byte.
    ld c,7
.merge
    ld a,[hl]
    rrca
    or [hl]
    cpl
    and 85
    ld b,a
    add a
    or b
    ld b,a
    ld a,[de]
    and b
    or [hl]
    ld [hli],a
    inc hl
    inc de
    dec c
    jr nz,.merge
    ret
.single
    pop hl
.copy
    REPT 7
        ld a,[de]
        ld [hli],a
        inc hl
        inc de
    ENDR
    ret
PaintEnd:
    ASSERT @ <= $6c10

SECTION "Quadrant combinations", ROMX[$6d00], BANK[1]
Quads:
    FOR n,16
        db (n & 3) | ((n & 12) << 2)
    ENDR
    FOR n,16
        db ((n & 3) << 2) | ((n & 12) << 4)
    ENDR
QuadsEnd:
    ASSERT @ <= $6d95
