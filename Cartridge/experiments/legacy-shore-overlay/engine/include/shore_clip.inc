/* Common 41-unit eye-height clip rows from the original integer thresholds.
   A=tile column0..19; BC packs right/left minimum LCD rows. DE mirrors BC
   for native callers. Game.depth starts at C1B8 (two uint16 lanes/column).
   AF64..AF66 is private scratch, dead before fill/dispatch callbacks. */
static uint16_t shore_column_clips(uint8_t col) NAKED {
    col;
    __asm
        add a,a
        add a,a
        ld e,a
        ld d,#0
        ld hl,#0xc1b8
        add hl,de
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        push hl
        call 53010$
        ld c,a
        pop hl
        push bc
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        call 53010$
        pop bc
        ld b,a
        ld d,b
        ld e,c
        ret

        /* DE=depth; A=minimum. Search bounds remain in B/C registers. */
53010$:
        ld a,e
        ld (#0xaf64),a
        or d
        jr z,53015$
        ld a,d
        ld (#0xaf65),a
        ld b,#1
        ld c,#57
53011$:
        ld a,b
        cp c
        jr z,53014$
        add a,c
        inc a
        srl a
        ld (#0xaf66),a
        add a,a
        ld l,a
        ld h,#0
        ld de,#_shoreClipDepth
        add hl,de
        ld a,(#0xaf64)
        ld e,a
        ld a,(hl+)
        sub e
        ld a,(#0xaf65)
        ld e,a
        ld a,(hl)
        sbc a,e
        jr c,53012$
        ld a,(#0xaf66)
        ld b,a
        jr 53011$
53012$:
        ld a,(#0xaf66)
        dec a
        ld c,a
        jr 53011$
53014$:
        ld a,b
        add a,#55
        ret
53015$:
        ld a,#112
        ret
    __endasm;
}

/* The packed dry/riser masks occupy32 bytes; valid masks occupy16 bytes.
   Preserve the unused gap AEA0..AEBF and the height lookup elsewhere. */
static void clear_shore_masks(void) NAKED {
    __asm
        xor a
        ld hl,#0xae80
        .rept 32
            ld (hl+),a
        .endm
        ld hl,#0xaec0
        .rept 16
            ld (hl+),a
        .endm
        ret
    __endasm;
}
