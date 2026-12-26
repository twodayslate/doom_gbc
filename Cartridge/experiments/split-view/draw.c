/* Each record holds three or four vertical spans, two depths and a lower clip.
   The tile and palette indexes are resident. No per-frame pattern DMA. */
#pragma bank 255
void draw(void) __naked {
__asm
    ld hl,#0xd700
    ld c,#0
02200$:
    push bc
    ld d,#0xd0
    ld e,c
    ld b,#0x7e
    .macro open_span page
        ld a,(hl+)
        push hl
        ld l,a
        ld h,#page
    .endm
#if FACETS
    ; 0..127 fixed, 128..252 four-cell strips, 255 perspective plane.
    ; E holds (row & 7) * 32 + screen column. The perspective table
    ; only touches complete cells. Edge tiles keep the original outline.
    .macro emit_tile plane,?fixed,?resolved
        ld a,(hl)
        inc h
        cp #128
        jr c,fixed
        cp #255
        jr nz,resolved
        ld c,e
        ld b,#plane
        ld a,(bc)
        ld b,#0x7e
        jr fixed
resolved:
        ld c,a
        ld a,(#0xc197)
        rrca
        rrca
        add e
        and #3
        or c
fixed:
        ld c,a
#else
    .macro emit_tile plane
        ld c,(hl)
        inc h
#endif
        inc b
        ld a,(bc)
        dec b
        ld (de),a
        set 1,d
        ld a,(bc)
        ld (de),a
        res 1,d
        ld a,e
        add #32
        ld e,a
    .endm
#if DENSE
    open_span 0x68
    .rept 5
        emit_tile 0x5a
    .endm
    pop hl
    open_span 0x6d
    .rept 3
        emit_tile 0x5a
    .endm
    inc d
    emit_tile 0x63
    pop hl
    open_span 0x71
    .rept 5
        emit_tile 0x63
    .endm
    pop hl
#else
    open_span 0x68
    .rept 4
        emit_tile 0x5a
    .endm
    pop hl
    open_span 0x6c
    .rept 3
        emit_tile 0x5a
    .endm
    pop hl
    open_span 0x6f
    emit_tile
    inc d
    emit_tile
    emit_tile
    pop hl
    open_span 0x72
    .rept 4
        emit_tile 0x5a
    .endm
    pop hl
#endif
    pop bc
#if DENSE
    ; Fourth byte selects a pair of depths and the lower edge.
    open_span 0x76
#endif
    ; Convert radial samples to perpendicular depths in world units.
    ld a,c
    add #0x80
    ld e,a
    ld d,#0x67
    ld a,(de)
    ld b,a
    ld a,c
    add a
    add a
    add #0xb8
    ld e,a
    adc #0xc1
    sub e
    ld d,a
    push bc
    .macro next_depth
#if DENSE
        ld a,(hl)
        inc h
#else
        ld a,(hl+)
#endif
    .endm
    .rept 2
        next_depth
        ld c,a
        ld a,(bc)
        add a
        add a
        ld (de),a
        inc de
        ld a,(bc)
        rlca
        rlca
        and #3
        ld (de),a
        inc de
    .endm
    pop bc
    next_depth
    ld b,a
    next_depth
#if DENSE
    pop hl
#endif
    push hl
    ld l,a
    ld a,b
    or a
    jr z,02205$
    ; Publish one rising floor to the existing lower-clip interface.
    ldh a,(#0x70)
    push af
    ld a,#7
    ldh (#0x70),a
    ld a,c
    add #0xc0
    ld e,a
    ld d,#0xd3
    ld a,#1
    ld (de),a
    ld (#0xce04),a
    ld a,c
    add a
    add a
    add a
    ld h,a
    add #0x40
    ld e,a
    ld d,#0xd5
    ld a,b
    and #128
    rlca
    add #127
    ld (de),a
    ld a,h
    add a
    add #0x80
    ld e,a
    ld d,#0xd2
    ld a,h
    cp #64
    jr c,02204$
    inc d
02204$:
    ld a,l
    ld (de),a
    inc e
    ld a,b
    and #127
    ld (de),a
    pop af
    ldh (#0x70),a
02205$:
    pop hl
#if defined(PATTERN_PASS)
    ; Four more bytes hold a detail candidate for the second pass.
    .rept 4
        inc l
    .endm
#endif
    inc c
    ld a,c
    cp #20
    jp nz,02200$
    ld a,#1
    ld (#0xd1bc),a
#if defined(PATTERN_PASS)
    call PATTERN_PASS
#endif
#if defined(POST_COLUMNS)
    call POST_COLUMNS
#endif
    xor a
    ret
__endasm;
}
