/* Q8 shoreline interpolation. The record's y is already rounded (+128)
   and advanced to start. Bytes outside [start,end) or below row56 are zero;
   positive heights above255 saturate so below-screen crossings keep order.
   SRAM3 AFE0..AFE5 belongs to this pass and is dead before actor sampling. */
static void edge_raster(uint8_t *destination, const ShoreRaster *record) NAKED {
    destination; record;
    __asm
        push bc
        push de
        ld h,d
        ld l,e
        ld b,#160
        xor a
52100$:
        ld (hl+),a
        dec b
        jr nz,52100$
        pop de
        pop bc
        push de
        ld h,b
        ld l,c
        ld a,(hl+)
        ld (#0xafe5),a
        ld e,a
        ld a,(hl+)
        sub e
        add a,#3
        srl a
        srl a
        ld (#0xafe4),a
        jr nz,52101$
        pop hl
        ret
52101$:
        ld a,(hl+)
        ld (#0xafe0),a
        ld a,(hl+)
        ld (#0xafe1),a
        ld a,(hl+)
        ld (#0xafe2),a
        ld a,(hl+)
        ld (#0xafe3),a
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        pop hl
        ld a,(#0xafe5)
        add a,l
        ld l,a
        jr nc,52102$
        inc h
52102$:
        bit 7,b
        jr nz,52103$
        ld a,b
        or c
        jr nz,52104$
        ld a,d
        cp #56
        jr nc,52105$
52103$:
        xor a
        jr 52105$
52104$:
        ld a,#255
52105$:
        ld (hl+),a
        ld a,l
        add a,#3
        ld l,a
        jr nc,52106$
        inc h
52106$:
        ld a,(#0xafe0)
        add a,e
        ld e,a
        ld a,(#0xafe1)
        adc a,d
        ld d,a
        ld a,(#0xafe2)
        adc a,c
        ld c,a
        ld a,(#0xafe3)
        adc a,b
        ld b,a
        ld a,(#0xafe4)
        dec a
        ld (#0xafe4),a
        jr nz,52102$
        ret
    __endasm;
}

