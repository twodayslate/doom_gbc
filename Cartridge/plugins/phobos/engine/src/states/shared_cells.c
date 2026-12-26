#pragma bank 255
#include "doom.h"
#include "shared_tiles.h"
#include "shared_cells.inc"

/* Relight the projected surfaces before controls and actors are painted.
   Each bank has six palette pages of tile numbers and six of attributes.
   Preserve the two projection flips by composing them with the atlas flip.
   D000/D200 have 20 visible entries per row, with 12 bytes of padding. */
void draw_shared_tiles(void) BANKED NAKED {
    __asm
        ld hl,#0xd000
        ld e,#14
71400$:
        push de
        ld e,#20
71401$:
        set 1,h
        ld a,(hl)
        and #15
        cp #8
        jr c,71402$
        sub #2
71402$:
        ld d,a
        res 1,h
        ld a,#<(_shared_cells)
        add (hl)
        ld c,a
        ld a,#>(_shared_cells)
        adc d
        ld b,a
        ld a,(bc)
        ld (hl),a
        set 1,h
        ld a,b
        add #12
        ld b,a
        ld a,(hl)
        and #0x60
        ld d,a
        ld a,(bc)
        xor d
        ld (hl+),a
        res 1,h
        dec e
        jr nz,71401$
        ld de,#12
        add hl,de
        pop de
        dec e
        jr nz,71400$
        ret
    __endasm;
}
