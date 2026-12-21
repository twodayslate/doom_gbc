/* Iterate compact reciprocal-depth edges without spilling their pointer and
   four-byte addition through a C stack frame. SRAM3 AFC0..C7 is private. */
static uint8_t collect_cuts(uint8_t group,uint8_t x) NAKED {
    group;x;
    __asm
        ld b,a
        ld a,#1
        inc b
51618$:
        dec b
        jr z,51619$
        add a,a
        jr 51618$
51619$:
        ld (#0xafc0),a
        ld a,e
        ld (#0xafc1),a
        xor a
        ld (#0xafc2),a
        ld a,(#0xa9c0)
        or a
        ret z
        ld (#0xafc3),a
        ld hl,#0xa800
51620$:
        push hl
        ld de,#11
        add hl,de
        ld a,(#0xafc0)
        and (hl)
        jp z,51629$
        pop hl
        push hl
        ld de,#4
        add hl,de
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        push hl
        ld a,(hl)
        ld (#0xafd0),a
        add c
        ld (hl+),a
        ld a,(hl)
        ld (#0xafd1),a
        adc b
        ld (hl+),a
        ld a,(hl)
        ld (#0xafd2),a
        adc e
        ld (hl+),a
        ld a,(hl)
        ld (#0xafd3),a
        adc d
        ld (hl+),a
        ld de,#4
        add hl,de
        ld a,(#0xafc1)
        cp (hl)
        jp c,51629$
        inc hl
        cp (hl)
        jp nc,51629$
        inc hl
        ld b,(hl)
        ld a,(#0xafc0)
        and b
        ld a,#0
        jr z,51617$
        inc a
51617$:
        ld (#0xafc7),a
        ld a,(#0xafd3)
        ld b,a
        ld a,(#0xafd2)
        or b
        jr nz,51621$
        ld a,(#0xafd1)
        cp #2
        jp c,51629$
51621$:
        call _projected_row
        or a
        jp z,51629$
        ld b,a
        ld a,(#0xafc2)
        ld e,a
        inc a
        ld (#0xafc2),a
51622$:
        ld a,e
        or a
        jr z,51624$
        dec a
        ld l,a
        ld h,#0xaf
        ld a,(hl)
        cp b
        jr nc,51624$
        inc l
        ld (hl),a
        ld a,l
        xor #0x40
        ld l,a
        dec l
        ld a,(hl+)
        ld (hl),a
        dec e
        jr 51622$
51624$:
        ld h,#0xaf
        ld l,e
        ld (hl),b
        ld a,e
        or #0x40
        ld l,a
        ld a,(#0xafc7)
        ld (hl),a
51629$:
        pop hl
        ld de,#12
        add hl,de
        ld a,(#0xafc3)
        dec a
        ld (#0xafc3),a
        jp nz,51620$
        ld a,(#0xafc2)
        jp _normalize_plane_cuts
    __endasm;
}
