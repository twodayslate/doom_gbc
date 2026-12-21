/* A four-pixel half column stores its eight vertical floor samples in one
   byte. Transpose the two bytes only for mixed tiles that reach VRAM. */
static void write_packed_shore(uint16_t dry,uint16_t valid) NAKED {
    dry;valid;
    __asm
        ld a,b
        and c
        cp #255
        jr nz,52610$
        ld hl,#0xaf5c
        ld a,(hl+)
        or (hl)
        jr nz,52620$
        ld hl,#0xbf80
        ld b,#8
52600$:
            xor a
            srl e
            jr nc,52601$
            ld a,#240
52601$:
            srl d
            jr nc,52602$
            or #15
52602$:
            ld (hl+),a
            ld (hl),#255
            inc l
            dec b
            jr nz,52600$
        ret
52620$:
        ; All eight pixels are floor: the original BG never contributes.
        ; BC now carries the two vertical riser masks instead of validity.
        ld hl,#0xaf5c
        ld c,(hl)
        inc l
        ld b,(hl)
        ld hl,#0xbf80
52621$:
        xor a
        srl e
        jr nc,52622$
        ld a,#240
52622$:
        srl d
        jr nc,52623$
        or #15
52623$:
        ld (hl),a
        xor a
        srl c
        jr nc,52624$
        ld a,#240
52624$:
        srl b
        jr nc,52625$
        or #15
52625$:
        push af
        or (hl)
        ld (hl+),a
        pop af
        cpl
        ld (hl+),a
        ld a,l
        cp #0x90
        jr nz,52621$
        ret
52610$:
        ld hl,#0xbf80
        ld a,#8
        ld (#0xaf5b),a
52611$:
        xor a
        srl c
        jr nc,52612$
        ld a,#240
52612$:
        srl b
        jr nc,52613$
        or #15
52613$:
        ld (#0xaf57),a
        xor a
        srl e
        jr nc,52614$
        ld a,#240
52614$:
        srl d
        jr nc,52615$
        or #15
52615$:
        ld (#0xaf58),a
        push hl
        ld hl,#0xaf5c
        srl (hl)
        ld a,#0
        jr nc,52618$
        ld a,#240
52618$:
        inc l
        srl (hl)
        jr nc,52619$
        or #15
52619$:
        ld (#0xaf5e),a
        ld hl,#0xaf58
        or (hl)
        ld (hl),a
        pop hl
        ld a,(hl+)
        ld (#0xaf59),a
        ld a,(hl)
        ld (#0xaf5a),a
        ld a,(#0xaf56)
        or a
        jr z,52616$
        cp #2
        jr nz,52617$
        ld a,#255
        ld (#0xaf59),a
        ld (#0xaf5a),a
        jr 52616$
52617$:
        ld a,(#0xaf59)
        or (hl)
        ld (#0xaf59),a
        xor a
        ld (#0xaf5a),a
52616$:
        ld a,(#0xaf5a)
        ld (hl),a
        ld a,(#0xaf57)
        or (hl)
        ld (hl),a
        ld a,(#0xaf5e)
        cpl
        and (hl)
        ld (hl-),a
        ld a,(#0xaf59)
        ld (hl),a
        ld a,(#0xaf57)
        cpl
        and (hl)
        ld (hl),a
        ld a,(#0xaf58)
        or (hl)
        ld (hl+),a
        inc l
        ld a,(#0xaf5b)
        dec a
        ld (#0xaf5b),a
        jp nz,52611$
        ret
    __endasm;
}
