/* Sort one LCD column's nonzero edge crossings by descending integer Y.
   SDCC register ABI: DE=first sampled byte, A=edge count; A=used count.
   AF E8..EA are private scratch after edge_raster finishes. The caller folds
   opposite equal-Y crossings before choosing the nearest dry/wet state. */
static uint8_t sort_shore_pixel(const uint8_t *sample, uint8_t count) NAKED {
    sample; count;
    __asm
        ld (#0xafe8),a
        xor a
        ld (#0xafe9),a
        ld (#0xafea),a
        ld a,(#0xafe8)
        or a
        ret z
52200$:
        ld a,(de)
        push de
        or a
        jr z,52205$
        ld c,a
        ld a,(#0xafea)
        add a,#0x80
        ld l,a
        ld h,#0xaf
        ld b,(hl)
        ld a,(#0xafe9)
        ld e,a
        inc a
        ld (#0xafe9),a
        ld a,e
        add a,#0x90
        ld l,a
52201$:
        ld a,e
        or a
        jr z,52204$
        dec l
        ld a,(hl)
        cp c
        jr nc,52203$
        inc l
        ld (hl),a
        ld a,l
        xor #0x30
        ld l,a
        dec l
        ld a,(hl+)
        ld (hl),a
        ld a,l
        xor #0x30
        ld l,a
        dec l
        dec e
        jr 52201$
52203$:
        inc l
52204$:
        ld (hl),c
        ld a,l
        xor #0x30
        ld l,a
        ld (hl),b
52205$:
        pop de
        ld a,e
        add a,#160
        ld e,a
        jr nc,52206$
        inc d
52206$:
        ld a,(#0xafea)
        inc a
        ld (#0xafea),a
        ld a,(#0xafe8)
        dec a
        ld (#0xafe8),a
        jr nz,52200$
        ld a,(#0xafe9)
        ret
    __endasm;
}
