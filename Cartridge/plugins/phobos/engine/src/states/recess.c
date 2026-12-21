#pragma bank 255
#include "doom.h"
#include "riser_coverage.inc"

/* Both samples come from this frame's front-to-back ray crossings.
   Composite only on a surviving dry/blue edge after opaque geometry.
   Horizontal runs share one uploaded tile across consecutive columns. */
void draw_recess_treads(void) BANKED NAKED {
    __asm
        ; C0C0..C5 are reused after the side-face compositor.
        ld a,#255
        ld (#0xc0c0),a
        ld a,(#0xd5eb)
        srl a
        add #0x5c
        ld (#0xc0c4),a
        ; Reserve six slots only when a door probe is actually active.
        ld a,(#0xd5eb)
        inc a
        ld a,#2
        jr nz,49701$
        ld a,#8
49701$:
        ld (#0xc0c3),a
        ld hl,#0xd55c
49702$:
        ld a,(hl)
        or a
        jr z,49703$
        ld b,a
        ld a,(#0xc0c4)
        cp l
        jr z,49703$
        push hl
        ld a,l
        add #20
        ld l,a
        ld a,b
        sub (hl)
        jr nc,49704$
        xor a
49704$:
        cp #8
        jr nc,49709$
        ld c,a
        ld a,b
        and #0xf8
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        pop de
        push de
        ld a,e
        sub #0x5c
        add l
        ld l,a
        ld a,h
        add #0xd0
        ld h,a
        inc h
        inc h
        ld a,(hl)
        and #0x5f
        cp #0x43
        jr nz,49709$
        dec h
        dec h
        ld a,(hl)
        sub #160
        cp #32
        jr nc,49709$
        ld b,a
        ld a,c
        or a
        jr nz,49705$
        ld a,b
        add #224
        ld (hl),a
49709$:
        pop hl
49703$:
        inc l
        ld a,l
        cp #0x70
        jr nz,49702$
        ret
49705$:
        ld a,(#0xc0c0)
        cp b
        jr nz,49706$
        ld a,(#0xc0c1)
        cp c
        jp z,49708$
49706$:
        ld a,(#0xd5ef)
        ld e,a
        ld a,(#0xc0c3)
        cp e
        jr z,49709$
        jr c,49709$
        push hl
        ld a,b
        ld (#0xc0c0),a
        ld a,c
        ld (#0xc0c1),a
        dec a
        add a
        ld h,a
        ld a,b
        swap a
        ld b,a
        and #15
        add h
        ld h,a
        ld a,b
        and #0xf0
        ld l,a
        push de
        ld de,#_ledge_tiles
        add hl,de
        pop de
        ld a,e
        swap a
        ld d,#0xd4
        ld e,a
        .rept 16
        ld a,(hl+)
        ld (de),a
        inc e
        .endm
        ld a,(#0xd5ef)
        ld b,a
        inc a
        ld (#0xd5ef),a
        ld a,(#0xff70)
        and #7
        cp #2
        ld a,#152
        jr z,49707$
        ld a,#192
49707$:
        add b
        bit 2,b
        jr z,49710$
        add #16
49710$:
        ld (#0xc0c2),a
        pop hl
49708$:
        ld a,(#0xc0c2)
        ld (hl),a
        inc h
        inc h
        set 3,(hl)
        jp 49709$
    __endasm;
}

/* The ray pass leaves up to two visible height changes per column. Each
   sample has its live projected height and crossed grid line. Use adjacent
   samples from that same line to slope the original STEP6 face within a tile. */
void draw_recess_sides(void) BANKED NAKED {
    __asm
        ; C0C0..CA are free after the last ray. Keep the preceding mixed
        ; tile for the common case of a level edge crossing several cells.
        xor a
        ld (#0xc0c0),a
        ld a,(#0xd5eb)
        inc a
        ld a,#8
        jr z,49900$
        ld a,#2  ; Leave six slots for the narrow door blend.
49900$:
        ld (#0xc0c9),a
        ld hl,#0xd1c0
49901$:
        ld a,(hl)
        or a
        jp z,49912$
        cp #112
        jp nc,49912$
        ld b,a
        ld a,l
        and #31
        ld (#0xc0c5),a
        push hl
        inc h
        inc h
        ld c,(hl)
        dec h
        dec h
        ld a,l
        and #31
        cp #19
        jr z,49902$
        inc l
        call 49920$
        dec l
        or a
        jr nz,49903$
49902$:
        ld a,l
        and #31
        jr z,49903$
        dec l
        call 49920$
        cpl
        inc a
49903$:
        ld c,#0
        bit 7,a
        jr z,49904$
        cpl
        inc a
        ld c,#64
49904$:
        ld e,a
        ld a,c
        ld (#0xc0c6),a
        ld a,e
        cp #9
        jr nc,49905$
        inc a
        srl a
        jr 49906$
49905$:
        cp #14
        ld a,#5
        jr c,49906$
        inc a
49906$:
        ; Index = inclination * 32 + (face thickness - 1) * 8 + Y phase.
        swap a
        add a
        ld c,a
        ld a,(#0xc0ba)
        ld d,a
        ld a,b
        sub d
        add #3
        and #0xf8
        jr z,49907$
        sub #8
        cp #25
        jr c,49907$
        ld a,#24
49907$:
        add c
        ld c,a
        ld a,b
        and #7
        add c
        ld (#0xc0c7),a
        ld a,b
        and #0xf8
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        ld a,(#0xc0c5)
        add l
        ld l,a
        ld a,h
        adc #0xd0
        ld h,a
        ld a,(#0xc0c7)
        ld e,a
        ld d,#0
        push hl
        ld hl,#_riser_main
        add hl,de
        ld c,(hl)
        pop hl
        push hl
        call 49930$
        pop hl
        ld a,(#0xc0c7)
        ld e,a
        ld d,#0
        push hl
        ld hl,#_riser_above
        add hl,de
        ld c,(hl)
        pop hl
        ld a,c
        or a
        jr z,49909$
        push hl
        ld de,#-32
        add hl,de
        ld a,h
        cp #0xd0
        call nc,49930$
        pop hl
49909$:
        ld a,(#0xc0c7)
        ld e,a
        ld d,#0
        push hl
        ld hl,#_riser_below
        add hl,de
        ld c,(hl)
        pop hl
        ld de,#32
        add hl,de
        ld a,h
        cp #0xd1
        jr c,49910$
        ld a,l
        cp #0xc0
        jr nc,49911$
49910$:
        call 49930$
49911$:
        pop hl
49912$:
        inc l
        ld a,l
        cp #0xd4
        jr nz,49913$
        ld a,(#0xd5f7)
        bit 2,a
        ret z
        ld l,#0xe0
49913$:
        cp #0xf4
        jp nz,49901$
        ret

        ; Try the neighboring tile in either layer. B=center Y, C=grid line.
49920$:
        push hl
        ld a,(hl)
        or a
        jr z,49921$
        inc h
        inc h
        ld a,(hl)
        cp c
        jr z,49922$
        dec h
        dec h
49921$:
        ld a,l
        xor #32
        ld l,a
        ld a,(hl)
        or a
        jr z,49923$
        inc h
        inc h
        ld a,(hl)
        cp c
        jr nz,49923$
49922$:
        dec h
        dec h
        ld a,(hl)
        sub b
        pop hl
        ret
49923$:
        xor a
        pop hl
        ret

        ; HL=visible map cell, C=native mask and hardware flip flags.
49930$:
        ld a,c
        and #63
        ret z
        ld e,(hl)
        inc h
        inc h
        ld a,(hl)
        and #15
        cp #3
        jr z,49931$
        cp #11
        ret nz
        ld a,e
        cp #2
        jr c,49932$
        cp #119
        ret nz
        jr 49932$
49931$:
        ld a,e
        cp #160
        ret c
        cp #192
        jr c,49934$
        cp #224
        jr nc,49934$
49932$:
        ld a,(#0xc0c6)
        xor c
        rrca
        and #96
        or #11
        ld (hl),a
        dec h
        dec h
        ld a,c
        and #63
        add #47
        ld (hl),a
        ret

49934$:
        ; A tile shared with dry ground keeps its existing coverage. Draw
        ; the projected riser only on the blue side of that silhouette.
        ld a,(hl)
        and #96
        ld b,a
        or #11
        ld (#0xc0c8),a
        ld a,(#0xc0c6)
        xor c
        ld c,a
        ld a,b
        add a
        xor c
        ld b,a
        ld a,(#0xc0c0)
        cp e
        jr nz,49935$
        ld a,(#0xc0c1)
        cp b
        jr nz,49935$
        ld a,(#0xc0c2)
        jp 49938$
49935$:
        ld a,(#0xc0c9)
        ld d,a
        ld a,(#0xd5ef)
        cp d
        ret nc
        push hl
        ld a,e
        ld (#0xc0c0),a
        and #31
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#_edge_coverage
        add hl,de
        push hl
        ld a,b
        ld (#0xc0c1),a
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#_riser_masks
        add hl,de
        ld d,h
        ld e,l
        pop hl
        ld a,(#0xd5ef)
        swap a
        ld c,a
        ld b,#0xd4
        .rept 8
        ld a,(hl)
        ld (bc),a
        inc c
        ld a,(de)
        inc de
        and (hl)
        inc hl
        ld (bc),a
        inc c
        .endm
        ld a,(#0xc289)
        cp #2
        ld b,#152
        jr z,49936$
        ld b,#192
49936$:
        ld hl,#0xd5ef
        ld a,(hl)
        inc (hl)
        cp #4
        jr c,49937$
        add #16
49937$:
        add b
        ld (#0xc0c2),a
        pop hl
49938$:
        ld b,a
        ld a,(#0xc0c8)
        ld (hl),a
        dec h
        dec h
        ld (hl),b
        ret
    __endasm;
}
