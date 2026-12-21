/* Compose a four-pixel half into seven vertical bitmasks. DE packs D=used,
   E=half offset (0 or 8); A=minimum (56..112). Bit0 represents the top LCD
   row of each eight-row tile band. DRY AE80+half; VALID AEC0+half;
   RISER AE90+half. AB80..ABB7 maps edge Y56..111 to live riser bottoms.
   Scratch AFE8..AFEC is private. Nested local calls use at most fourteen stack
   bytes, excluding this function's return address. */
static void fill_plane_half(uint16_t parameters, uint8_t minimum) NAKED {
    parameters; minimum;
    __asm
        ld (#0xafea),a
        ld a,d
        ld (#0xafe8),a
        or a
        ret z
        ld a,e
        ld (#0xafe9),a
        ld bc,#0
52800$:
        ld a,b
        add a,#0x00
        ld l,a
        ld h,#0xaf
        ld d,(hl)
        ld a,l
        xor #0x40
        ld l,a
        ld e,(hl)
        ld a,c
        or a
        jr z,52802$
        dec a
        add a,#0x00
        ld l,a
        ld a,(hl)
        cp d
        jr nz,52802$
        ld a,l
        xor #0x40
        ld l,a
        ld a,(hl)
        cp e
        jr z,52802$
        dec c
        jr 52803$
52802$:
        ld a,c
        add a,#0x00
        ld l,a
        ld (hl),d
        ld a,l
        xor #0x40
        ld l,a
        ld (hl),e
        inc c
52803$:
        inc b
        ld a,(#0xafe8)
        cp b
        jr nz,52800$
        ld a,c
        ld (#0xafe8),a
        or a
        ret z

        ld a,(#0xafea)
        ld d,a
        ld a,#112
        sub d
        ld c,a
        ld a,(#0xafe9)
        add a,#0xc0
        ld l,a
        ld h,#0xae
        call 52820$
        ld a,(#0xaf40)
        xor #1
        ld (#0xafeb),a
        ld a,#112
        ld (#0xafec),a
        ld e,#0
52804$:
        ld a,(#0xafe8)
        cp e
        jr z,52805$
        ld a,e
        add a,#0x00
        ld l,a
        ld h,#0xaf
        ld d,(hl)
        call 52850$
        jr 52806$
52805$:
        ld d,#56
52806$:
        ld a,(#0xafea)
        cp d
        jr c,52807$
        ld d,a
52807$:
        ld a,d
        cp #113
        jr c,52808$
        ld d,#112
52808$:
        ld a,(#0xafeb)
        or a
        jr z,52809$
        ld a,(#0xafec)
        sub d
        jr c,52809$
        jr z,52809$
        ld c,a
        ld a,(#0xafe9)
        add a,#0x80
        ld l,a
        ld h,#0xae
        call 52820$
52809$:
        ld a,d
        ld (#0xafec),a
        ld a,(#0xafe8)
        cp e
        ret z
        ld a,e
        add a,#0x40
        ld l,a
        ld h,#0xaf
        ld a,(hl)
        ld (#0xafeb),a
        inc e
        jp 52804$

        /* Emit a far-bank riser only inside its wet, visible near interval.
           Preserve the raw edge top and cut index for the dry-plane walk. */
52850$:
        ld a,(#0xafeb)
        or a
        ret nz
        ld a,d
        cp #56
        ret c
        cp #112
        ret nc
        /* The edge itself must be in front of the opaque wall. Clamping a
           farther edge down to the wall foot would paint a false riser. */
        ld a,(#0xafea)
        dec a
        cp d
        ret nc
        ld a,e
        add a,#0x40
        ld l,a
        ld h,#0xaf
        bit 0,(hl)
        ret z
        push de
        ld a,d
        add #72
        ld l,a
        ld h,#0xab
        ld a,(hl)
        ld c,a
        ld a,(#0xafec)
        cp c
        jr nc,52851$
        ld c,a
52851$:
        ld a,(#0xafea)
        cp d
        jr c,52852$
        ld d,a
52852$:
        ld a,c
        sub d
        jr c,52853$
        jr z,52853$
        ld c,a
        ld a,(#0xafe9)
        add a,#0x90
        ld l,a
        ld h,#0xae
        call 52820$
52853$:
        pop de
        ret

        /* HL=seven-byte mask base, D=top LCD row, C=height. */
52820$:
        push de
        ld a,c
        or a
        jr z,52829$
        ld a,d
        sub #56
        ld e,a
        and #7
        ld d,a
        ld a,e
        srl a
        srl a
        srl a
        add a,l
        ld l,a
        ld a,#8
        sub d
        cp c
        jr c,52822$
        jr z,52822$
        /* A short span lies entirely inside this byte. */
        ld a,d
        add a,c
        call 52830$
        ld b,a
        ld a,d
        call 52830$
        xor b
        or (hl)
        ld (hl),a
        jr 52829$
52822$:
        ld b,a
        ld a,c
        sub b
        ld c,a
        ld a,d
        call 52830$
        cpl
        or (hl)
        ld (hl+),a
52823$:
        ld a,c
        cp #8
        jr c,52825$
        ld (hl),#255
        inc hl
        sub #8
        ld c,a
        jr 52823$
52825$:
        or a
        jr z,52829$
        call 52830$
        or (hl)
        ld (hl),a
52829$:
        pop de
        ret

        /* Low A bits set, A=0..8; preserve all other registers. */
52830$:
        push hl
        push de
        ld e,a
        ld d,#0
        ld hl,#52840$
        add hl,de
        ld a,(hl)
        pop de
        pop hl
        ret
52840$:
        .db 0,1,3,7,15,31,63,127,255
    __endasm;
}

/* The low horizontal plane has a different opaque-wall intersection from the
   high plane. Keep dry pixels and accepted risers, but remove wet pixels above
   that low-plane intersection. DE packs D=low minimum, E=half offset. */
static void clip_wet_plane_half(uint16_t parameters) NAKED {
    parameters;
    __asm
        ld a,d
        sub #56
        ret z
        ld c,a
        ld a,e
        add #0xc0
        ld l,a
        ld h,#0xae
52900$:
        ld a,c
        cp #8
        jr c,52902$
        sub #8
        ld c,a
        ld a,l
        sub #0x40
        ld l,a
        ld a,(hl)
        ld b,a
        ld a,l
        add #0x10
        ld l,a
        ld a,(hl)
        or b
        ld b,a
        ld a,l
        add #0x30
        ld l,a
        ld a,(hl)
        and b
        ld (hl+),a
        ld a,c
        or a
        jr nz,52900$
        ret
52902$:
        push hl
        ld e,c
        ld d,#0
        ld hl,#52910$
        add hl,de
        ld b,(hl)
        pop hl
        ld a,l
        sub #0x40
        ld l,a
        ld a,(hl)
        or b
        ld b,a
        ld a,l
        add #0x10
        ld l,a
        ld a,(hl)
        or b
        ld b,a
        ld a,l
        add #0x30
        ld l,a
        ld a,(hl)
        and b
        ld (hl),a
        ret
52910$:
        .db 255,254,252,248,240,224,192,128
    __endasm;
}
