/* Source Q256 arithmetic: exact signed16x16 multiply and signed32x8 scale.
   Their scratch is AF38..AF3C and AFEF; this source path omits the unused
   legacy signed16x8 helper. */
static int32_t shore_multiply16(int16_t value, int16_t factor) NAKED {
    value; factor;
    __asm
        ld a,d
        xor b
        and #0x80
        ld (#0xafef),a
        bit 7,d
        jr z,52500$
        ld a,e
        cpl
        add a,#1
        ld e,a
        ld a,d
        cpl
        adc a,#0
        ld d,a
52500$:
        bit 7,b
        jr z,52501$
        ld a,c
        cpl
        add a,#1
        ld c,a
        ld a,b
        cpl
        adc a,#0
        ld b,a
52501$:
        ; sin/cos factors have unsigned magnitude<=256. Preserve the
        ; original full16-bit fallback for all other callers.
        ld a,b
        or a
        jr nz,53510$
        ld a,c
        or a
        jr z,53590$
        ld hl,#0
        ld b,#8
53501$:
        bit 0,c
        jr z,53502$
        add hl,de
        jr 53503$
53502$:
        or a
53503$:
        rr h
        rr l
        rr c
        dec b
        jr nz,53501$
        ; HL:C is the exact24-bit product after eight factor bits.
        ld b,l
        ld e,h
        ld d,#0
        jr 53520$
53510$:
        cp #1
        jr nz,53511$
        ld a,c
        or a
        jr nz,53511$
        ; Magnitude256: exact product is magnitude(value)<<8.
        ld c,#0
        ld b,e
        ld e,d
        ld d,#0
        jr 53520$
53511$:
        ld hl,#0
        ld a,#16
52502$:
        bit 0,c
        jr z,52503$
        add hl,de
        jr 52504$
52503$:
        or a
52504$:
        rr h
        rr l
        rr b
        rr c
        dec a
        jr nz,52502$
        ld d,h
        ld e,l
53520$:
        ld a,(#0xafef)
        or a
        ret z
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc a,b
        ld b,a
        ld a,#0
        sbc a,e
        ld e,a
        ld a,#0
        sbc a,d
        ld d,a
        ret
53590$:
        ld bc,#0
        ld de,#0
        ret
    __endasm;
}

/* Multiply staged signed32 AF38..AF3B by signed8 AF3C, returning DEBC.
   Horner arithmetic retains the low 32 product bits. The operand is read
   directly in two's-complement form, so INT32_MIN requires no abs overflow.
   No additional scratch is written, and the staged inputs remain unchanged. */
static int32_t shore_scale(void) NAKED {
    __asm
        ld a,(#0xaf3c)
        bit 7,a
        jr z,52600$
        cpl
        inc a
52600$:
        ld c,a
        ld b,#8
        ld de,#0
        ld hl,#0
52601$:
        add hl,hl
        rl e
        rl d
        sla c
        jr nc,52602$
        ld a,(#0xaf38)
        add a,l
        ld l,a
        ld a,(#0xaf39)
        adc a,h
        ld h,a
        ld a,(#0xaf3a)
        adc a,e
        ld e,a
        ld a,(#0xaf3b)
        adc a,d
        ld d,a
52602$:
        dec b
        jr nz,52601$
        ld b,h
        ld c,l
        ld a,(#0xaf3c)
        bit 7,a
        ret z
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc a,b
        ld b,a
        ld a,#0
        sbc a,e
        ld e,a
        ld a,#0
        sbc a,d
        ld d,a
        ret
    __endasm;
}

/* Exact specialization of the exact signed16x16 ABI. Its first operand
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

