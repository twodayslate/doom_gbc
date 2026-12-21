/* Lab-only specialization of the exact signed16x16 ABI. Its first operand
   is frequently an axis normal (0/+1/-1); all other values tail-call v49. */
static int32_t source_multiply16(int16_t value,int16_t factor) NAKED {
    value;factor;
    __asm
        ld a,d
        or e
        jr z,53090$
        ld a,d
        or a
        jr nz,53091$
        ld a,e
        cp #1
        jr z,53092$
        jp _shore_multiply16
53091$:
        inc a
        jp nz,_shore_multiply16
        ld a,e
        inc a
        jp nz,_shore_multiply16
        ld a,b
        add a,a
        sbc a,a
        ld d,a
        ld e,a
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
        ld a,#0
        sbc e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
        ret
53090$:
        ld bc,#0
        ld de,#0
        ret
53092$:
        ld a,b
        add a,a
        sbc a,a
        ld d,a
        ld e,a
        ret
    __endasm;
}
