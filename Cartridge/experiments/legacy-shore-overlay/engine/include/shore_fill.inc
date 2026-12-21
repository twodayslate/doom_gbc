/* Compose one LCD pixel column after sort_shore_pixel. DE packs used/ink,
   A is the first visible floor row (56..112). Equal-height opposite cuts
   cancel before the near-side state is chosen. Scratch AFE8..AFEC is private;
   the deepest local call uses four stack bytes, excluding our return address. */
static void fill_shore_pixel(uint16_t parameters, uint8_t minimum) NAKED {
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
52400$:
        ld a,b
        add a,#0x90
        ld l,a
        ld h,#0xaf
        ld d,(hl)
        ld a,l
        xor #0x30
        ld l,a
        ld e,(hl)
        ld a,c
        or a
        jr z,52402$
        dec a
        add a,#0x90
        ld l,a
        ld a,(hl)
        cp d
        jr nz,52402$
        ld a,l
        xor #0x30
        ld l,a
        ld a,(hl)
        cp e
        jr z,52402$
        dec c
        jr 52403$
52402$:
        ld a,c
        add a,#0x90
        ld l,a
        ld (hl),d
        ld a,l
        xor #0x30
        ld l,a
        ld (hl),e
        inc c
52403$:
        inc b
        ld a,(#0xafe8)
        cp b
        jr nz,52400$
        ld a,c
        ld (#0xafe8),a
        or a
        ret z

        ld a,(#0xafea)
        ld d,a
        add a,#0x88
        ld l,a
        ld h,#0xae
        ld a,#112
        sub d
        ld c,a
        ld a,(#0xafe9)
        ld b,a
        call 52420$
        ld a,(#0xafa0)
        xor #1
        ld (#0xafeb),a
        ld a,#112
        ld (#0xafec),a
        ld e,#0
52404$:
        ld a,(#0xafe8)
        cp e
        jr z,52405$
        ld a,e
        add a,#0x90
        ld l,a
        ld h,#0xaf
        ld d,(hl)
        jr 52406$
52405$:
        ld d,#56
52406$:
        ld a,(#0xafea)
        cp d
        jr c,52407$
        ld d,a
52407$:
        ld a,d
        cp #113
        jr c,52408$
        ld d,#112
52408$:
        ld a,(#0xafeb)
        or a
        jr z,52409$
        ld a,(#0xafec)
        sub d
        jr c,52409$
        jr z,52409$
        ld c,a
        ld a,d
        add a,#0x48
        ld l,a
        ld h,#0xae
        ld a,(#0xafe9)
        ld b,a
        call 52420$
52409$:
        ld a,d
        ld (#0xafec),a
        ld a,(#0xafe8)
        cp e
        ret z
        ld a,e
        add a,#0xa0
        ld l,a
        ld h,#0xaf
        ld a,(hl)
        ld (#0xafeb),a
        inc e
        jr 52404$

        /* HL=destination, C=count, B=ink. Preserve the interval top/index. */
52420$:
        push de
        ld a,c
        and #3
        ld d,a
        srl c
        srl c
        ld a,d
        or a
        jr z,52422$
52421$:
        ld a,(hl)
        or b
        ld (hl+),a
        dec d
        jr nz,52421$
52422$:
        ld a,c
        or a
        jr z,52424$
52423$:
        .rept 4
            ld a,(hl)
            or b
            ld (hl+),a
        .endm
        dec c
        jr nz,52423$
52424$:
        pop de
        ret
    __endasm;
}

/* Render all eight pixel columns while the setup parameters stay in SRAM.
   DE packs edge count / LCD x; BC packs right / left clipping rows. */
static void fill_shore_column(uint16_t parameters,uint16_t clipping) NAKED {
    parameters;clipping;
    __asm
        ld a,e
        ld (#0xaf50),a
        ld a,d
        ld (#0xaf51),a
        ld a,c
        ld (#0xaf52),a
        ld a,b
        ld (#0xaf53),a
        ld a,#240
        ld (#0xaf54),a
52430$:
        ld a,(#0xaf50)
        add a,#2
        ld e,a
        ld d,#0xa8
        ld a,(#0xaf51)
        call _sort_shore_pixel
        ld d,a
        ld a,(#0xaf54)
        ld e,a
        cp #16
        ld a,(#0xaf52)
        jr nc,52431$
        ld a,(#0xaf53)
52431$:
        call _fill_shore_pixel
        ld hl,#0xaf50
        ld a,(hl)
        add a,#4
        ld (hl),a
        ld hl,#0xaf54
        srl (hl)
        srl (hl)
        srl (hl)
        srl (hl)
        jr nz,52430$
        ret
    __endasm;
}
