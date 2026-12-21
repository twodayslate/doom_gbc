/* Signed 16x8 multiplication for camera dot products and plane coefficients.
   SDCC register ABI: DE=value, A=factor; DEBC=signed 32-bit product.
   Magnitudes fit in 24 bits, including -32768 * -128. AFE8..AFE9 is scratch
   while edges are prepared, before either the rasterizer or sorter uses it. */
static int32_t shore_multiply(int16_t value, int8_t factor) NAKED {
    value; factor;
    __asm
        or a
        jp z,52390$
        cp #1
        jp z,52391$
        cp #255
        jp z,52392$
        cp #64
        jp z,52393$
        cp #192
        jp z,52393$
        ld (#0xafe8),a
        xor a
        ld (#0xafe9),a
        bit 7,d
        jr z,52300$
        ld a,e
        cpl
        add a,#1
        ld e,a
        ld a,d
        cpl
        adc a,#0
        ld d,a
        ld a,#1
        ld (#0xafe9),a
52300$:
        ld a,(#0xafe8)
        bit 7,a
        jr z,52301$
        cpl
        inc a
        ld (#0xafe8),a
        ld a,(#0xafe9)
        xor #1
        ld (#0xafe9),a
        ld a,(#0xafe8)
52301$:
        ld hl,#0
        ld b,h
        ld c,#8
52302$:
        add hl,hl
        rl b
        sla a
        jr nc,52303$
        add hl,de
        jr nc,52303$
        inc b
52303$:
        dec c
        jr nz,52302$
        ld e,b
        ld b,h
        ld c,l
        ld d,#0
        ld a,(#0xafe9)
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
        sbc a,a
        ld d,a
        ret
52390$:
        ld bc,#0
        ld de,#0
        ret
52391$:
        ld b,d
        ld c,e
        ld a,d
        add a,a
        sbc a,a
        ld d,a
        ld e,a
        ret
52392$:
        ld b,d
        ld c,e
        ld a,d
        add a,a
        sbc a,a
        ld d,a
        ld e,a
        jr 52394$
52393$:
        ld (#0xafe9),a
        ld b,d
        ld c,e
        ld a,d
        add a,a
        sbc a,a
        ld d,a
        ld e,a
        .rept 6
            sla c
            rl b
            rl e
            rl d
        .endm
        ld a,(#0xafe9)
        and #128
        ret z
52394$:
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
    __endasm;
}

/* Signed 16x16 product. SDCC ABI: DE=value, BC=factor; DEBC=product.
   A combined high-product/low-multiplier register shifts right 16 times,
   preserving the carry above its high word. AFEF holds the result sign. */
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
