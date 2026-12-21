/* The active 64 by 64 sector cache in SRAM bank zero. */
static uint8_t sector_at(int16_t x, int16_t y) NAKED {
    x; y;
    __asm
        ld hl,#0xb1f0
        ld a,e
        sub (hl)
        ld e,a
        inc hl
        ld a,d
        sbc (hl)
        cp #4
        jr nc,46701$
        swap a
        ld d,a
        ld a,e
        swap a
        and #15
        or d
        ld e,a
        inc hl
        ld a,c
        sub (hl)
        ld c,a
        inc hl
        ld a,b
        sbc (hl)
        cp #4
        jr nc,46701$
        add a
        add a
        or #0xa0
        ld h,a
        ld a,c
        rlca
        rlca
        and #3
        or h
        ld h,a
        ld a,c
        rlca
        rlca
        and #0xc0
        or e
        ld l,a
        ld a,(hl)
        cp #254
        ret c
46701$:
        ld a,#255
        ret
    __endasm;
}
