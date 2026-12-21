/* Thirteen bank1 patterns per display page: eight hidden portrait patterns and
   five duplicate HUD patterns. tools/status_panel.py excludes these IDs.
   Existing door/plane detail slots are reserved until upload_details runs.
   ROW is available until software actors start and holds an exact16B cache. */
static const uint8_t plane_pool_ids[32] = {
    152,153,154,155,172,173,174,175,147,156,157,160,162,0,0,0,
    192,193,194,195,212,213,214,215,178,180,184,187,207,0,0,0
};

/* Return index|128 for a new entry, plain index for an exact match,255 on
   exhaustion. B000..B0FF is a hash-head table; B2E0..B2EC are collision
   links. Heads reuse NATIVE_PALS before actor sampling; links replace old pool hashes.
   Chains retain exact16-byte comparisons, including colliding hashes. */
static uint8_t claim_plane_pattern(void) NAKED {
    __asm
        ld a,(#0xb2dc)
        or a
        jr nz,52510$
        inc a
        ld (#0xb2dc),a
        ld hl,#0xb000
        xor a
        ld b,#0
52511$:
        ld (hl+),a
        dec b
        jr nz,52511$
52510$:
        ld hl,#0xbf80
        ld a,(hl)
        .rept 15
            inc l
            rlca
            xor (hl)
        .endm
        ld d,a
        ld a,(#0xb2d7)
        ld e,a
        ld h,#0xb0
        ld l,d
        ld a,(hl)
52500$:
        or a
        jr z,52505$
        dec a
        ld b,a
        push bc
        push de
        swap a
        ld l,a
        ld h,#0xb3
        ld bc,#0xbf80
        ; Keep every byte authoritative, including colliding hashes.
        .rept 16
        ld a,(bc)
        cp (hl)
        jr nz,52503$
        inc c
        inc l
        .endm
        pop de
        pop bc
        ld a,b
        ret
52503$:
        pop de
        pop bc
        ld a,b
        add a,#0xe0
        ld l,a
        ld h,#0xb2
        ld a,(hl)
        jr 52500$
52505$:
        ld a,(#0xb2d8)
        add a,e
        cp #13
        jr c,52506$
        ld a,#255
        ret
52506$:
        ld a,e
        swap a
        ld l,a
        ld h,#0xb3
        ld bc,#0xbf80
        .rept 16
            ld a,(bc)
            inc c
            ld (hl+),a
        .endm
        ld h,#0xb0
        ld l,d
        ld a,(hl)
        push hl
        ld c,a
        ld a,e
        add a,#0xe0
        ld l,a
        ld h,#0xb2
        ld a,c
        ld (hl),a
        pop hl
        ld a,e
        inc a
        ld (hl),a
        ld (#0xb2d7),a
        ld a,e
        or #128
        ret
    __endasm;
}

static void write_plane_pattern(uint8_t id) {
    uint16_t dest=(uint16_t)tile_addr(id);
    VBK_REG=1;
    HDMA1_REG=0xbf;HDMA2_REG=0x80;
    HDMA3_REG=(dest>>8)&31;HDMA4_REG=(uint8_t)dest;
    while ((LCDC_REG&128) && (STAT_REG&3)==3) {}
    HDMA5_REG=0;
    VBK_REG=0;
}
