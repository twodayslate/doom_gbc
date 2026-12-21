/* Signed 32-bit division for shoreline setup. Inputs at SRAM3 AF20/AF24
   remain unchanged; AF28..AF3F are scratch. Return DEBC, truncating toward
   zero. A zero divisor returns zero; INT32_MIN / -1 wraps to INT32_MIN.
   Align the denominator first, then visit only quotient-significant bits. */
static int32_t shore_divide(void) NAKED {
    __asm
        ld a,(#0xaf23)
        ld b,a
        ld a,(#0xaf27)
        xor b
        and #0x80
        ld (#0xaf34),a
        ld hl,#0xaf20
        ld a,(hl+)
        ld (#0xaf28),a
        ld a,(hl+)
        ld (#0xaf29),a
        ld a,(hl+)
        ld (#0xaf2a),a
        ld a,(hl)
        ld (#0xaf2b),a
        bit 7,a
        jr z,52501$
        ld hl,#0xaf28
        xor a
        sub (hl)
        ld (hl+),a
        ld a,#0
        sbc (hl)
        ld (hl+),a
        ld a,#0
        sbc (hl)
        ld (hl+),a
        ld a,#0
        sbc (hl)
        ld (hl),a
52501$:
        ld a,(#0xaf24)
        ld c,a
        ld a,(#0xaf25)
        ld b,a
        ld a,(#0xaf26)
        ld e,a
        ld a,(#0xaf27)
        ld d,a
        bit 7,d
        jr z,52502$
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
52502$:
        xor a
        ld hl,#0xaf30
        ld (hl+),a
        ld (hl+),a
        ld (hl+),a
        ld (hl),a
        ld a,c
        or b
        or e
        or d
        jp z,52520$
        ld a,(#0xaf2b)
        cp d
        jp c,52519$
        jr nz,52503$
        ld a,(#0xaf2a)
        cp e
        jp c,52519$
        jr nz,52503$
        ld a,(#0xaf29)
        cp b
        jp c,52519$
        jr nz,52503$
        ld a,(#0xaf28)
        cp c
        jp c,52519$
52503$:
        ld a,#1
        ld (#0xaf35),a
52504$:
        bit 7,d
        jr nz,52508$
        sla c
        rl b
        rl e
        rl d
        ld a,(#0xaf2b)
        cp d
        jr c,52507$
        jr nz,52506$
        ld a,(#0xaf2a)
        cp e
        jr c,52507$
        jr nz,52506$
        ld a,(#0xaf29)
        cp b
        jr c,52507$
        jr nz,52506$
        ld a,(#0xaf28)
        cp c
        jr c,52507$
52506$:
        ld a,(#0xaf35)
        inc a
        ld (#0xaf35),a
        jr 52504$
52507$:
        srl d
        rr e
        rr b
        rr c
52508$:
        ld a,(#0xaf35)
        dec a
        and #7
        ld h,a
        ld a,#1
        jr z,52510$
52509$:
        sla a
        dec h
        jr nz,52509$
52510$:
        ld (#0xaf36),a
        ld a,(#0xaf35)
        dec a
        srl a
        srl a
        srl a
        add #0x30
        ld l,a
        ld h,#0xaf
52511$:
        ld a,(#0xaf2b)
        cp d
        jr c,52515$
        jr nz,52514$
        ld a,(#0xaf2a)
        cp e
        jr c,52515$
        jr nz,52514$
        ld a,(#0xaf29)
        cp b
        jr c,52515$
        jr nz,52514$
        ld a,(#0xaf28)
        cp c
        jr c,52515$
52514$:
        ld a,(#0xaf28)
        sub c
        ld (#0xaf28),a
        ld a,(#0xaf29)
        sbc b
        ld (#0xaf29),a
        ld a,(#0xaf2a)
        sbc e
        ld (#0xaf2a),a
        ld a,(#0xaf2b)
        sbc d
        ld (#0xaf2b),a
        ld a,(#0xaf36)
        or (hl)
        ld (hl),a
52515$:
        ld a,(#0xaf35)
        dec a
        ld (#0xaf35),a
        jr z,52520$
        srl d
        rr e
        rr b
        rr c
        ld a,(#0xaf36)
        srl a
        jr nz,52516$
        dec l
        ld a,#0x80
52516$:
        ld (#0xaf36),a
        jr 52511$
52519$:
        xor a
        ld b,a
        ld c,a
        ld d,a
        ld e,a
        ret
52520$:
        ld a,(#0xaf30)
        ld c,a
        ld a,(#0xaf31)
        ld b,a
        ld a,(#0xaf32)
        ld e,a
        ld a,(#0xaf33)
        ld d,a
        ld a,(#0xaf34)
        or a
        ret z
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
