/* Per-tile mask reductions and 2bpp composition. DRY is AE80..AEB7;
   the matching VALID mask is exactly40h bytes later. All scratch and pixels
   are in SRAM3, selected for the shared allocator pass. */
static uint8_t shore_mask_kind(const uint8_t *dry) NAKED {
    dry;
    __asm
        ld h,d
        ld l,e
        ld b,#255
        ld c,#0
        ld d,#0
        ld e,#255
        .rept 8
            ld a,(hl)
            or c
            ld c,a
            ld a,(hl)
            and b
            ld b,a
            set 6,l
            ld a,(hl)
            or d
            ld d,a
            ld a,(hl)
            and e
            ld e,a
            res 6,l
            inc l
        .endm
        ld a,d
        or a
        ret z
        inc b
        jr nz,52300$
        ld a,#1
        ret
52300$:
        inc e
        jr nz,52301$
        ld a,c
        or a
        ld a,#2
        ret z
        inc a
        ret
52301$:
        ld a,#4
        ret
    __endasm;
}

static void write_full_shore(const uint8_t *dry) NAKED {
    dry;
    __asm
        ld hl,#0xbf80
        .rept 8
            ld a,(de)
            ld (hl+),a
            ld (hl),#255
            inc l
            inc e
        .endm
        ret
    __endasm;
}

/* Retained foreground is collapsed to two neutral inks when remap is true.
   The wet and dry floor then own inks2 and3 respectively. */
static void write_partial_shore(const uint8_t *dry,uint8_t remap) NAKED {
    dry; remap;
    __asm
        cpl
        inc a
        ld (#0xafe6),a
        ld h,d
        ld l,e
        ld de,#0xbf80
        .rept 8
            ld a,(de)
            ld b,a
            inc e
            ld a,(de)
            ld c,a
            ld a,(#0xafe6)
            and c
            or b
            ld b,a
            ld a,(#0xafe6)
            cpl
            and c
            ld c,a
            set 6,l
            ld a,(hl)
            or c
            ld c,a
            ld a,(hl)
            cpl
            and b
            ld b,a
            res 6,l
            ld a,(hl)
            or b
            ld b,a
            ld a,c
            ld (de),a
            dec e
            ld a,b
            ld (de),a
            inc e
            inc e
            inc l
        .endm
        ret
    __endasm;
}
