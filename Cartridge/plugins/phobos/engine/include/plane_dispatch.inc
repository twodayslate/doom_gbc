/* Publish one packed-mask column. A=tile column (0..19). Zero-visible tiles
   are untouched; solid dry/wet/riser tiles bypass the C compositor entirely.
   Mixed tiles call paint_plane_tile with SDCC DE/BC/stack arguments; that
   callee removes its two-byte stack argument. AF60..62 survives callbacks,
   and AF5C/5D receives each mixed tile's matching riser mask. */
static void dispatch_plane_column(uint8_t col) NAKED {
    col;
    __asm
        add a,#224
        ld (#0xaf60),a
        xor a
        ld (#0xaf61),a
        ld (#0xaf62),a
52900$:
        ld a,(#0xaf62)
        add a,#0xc0
        ld l,a
        ld h,#0xae
        ld c,(hl)
        set 3,l
        ld b,(hl)
        ld a,b
        or c
        jp z,52905$
        res 6,l
        ld d,(hl)
        res 3,l
        ld e,(hl)
        set 4,l
        ld a,(hl)
        ld (#0xaf5c),a
        set 3,l
        ld a,(hl)
        ld (#0xaf5d),a
        ld a,d
        and e
        inc a
        jr z,52902$
        ld a,b
        and c
        inc a
        jr nz,52901$
        ld a,(#0xaf5c)
        ld hl,#0xaf5d
        and (hl)
        inc a
        jr z,52908$
        ld a,d
        or e
        jr nz,52901$
        ld a,(#0xaf5c)
        ld hl,#0xaf5d
        or (hl)
        jr z,52903$
52901$:
        push bc
        ld b,d
        ld c,e
        ld a,(#0xaf60)
        ld e,a
        ld a,(#0xaf61)
        ld d,a
        call _paint_plane_tile
        jr 52905$
52902$:
        ld a,(#0xafde)
        or a
        jp nz,52901$
        ld a,(#0xa9c2)
        ld c,a
        ld a,(#0xafdd)
        xor #1
        ld b,a
        jr 52904$
52903$:
        ld a,(#0xa9c3)
        ld c,a
        ld b,#1
        jr 52904$
52908$:
        ld a,(#0xa9c4)
        ld c,a
        ld b,#0
52904$:
        ld a,(#0xaf60)
        ld l,a
        ld a,(#0xaf61)
        add a,#0xd0
        ld h,a
        ld a,(#0xafdd)
        or a
        jr z,52909$
        set 1,h
        ld a,(hl)
        and #15
        cp #13
        jp z,52905$
        res 1,h
52909$:
        ld (hl),b
        set 1,h
        ld (hl),c
52905$:
        ld hl,#0xaf60
        ld a,(hl)
        add a,#32
        ld (hl+),a
        jr nc,52906$
        inc (hl)
52906$:
        ld hl,#0xaf62
        inc (hl)
        ld a,(hl)
        cp #7
        jp nz,52900$
        ret
    __endasm;
}
