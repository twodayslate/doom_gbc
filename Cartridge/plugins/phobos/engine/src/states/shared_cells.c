#pragma bank 249
#include "doom.h"
#include "shared_tiles.h"
#include "shared_pairs.inc"

/* Compile the tile plus attribute into adjacent bytes. Doubling a source
   tile leaves its high bit in carry. The SBC folds the signed tile range
   down a page. pairs.py checks the reachable inputs for aliases.
   Outer rows use the 160 deck codes directly, including both reflections.
   Rows 8 and 9 keep the mirror applied to the right half of the floor. */
void draw_shared_tiles(void) BANKED NAKED {
    __asm
        .macro shared_pair
        add a
        ld c,a
        set 1,h
        ld a,(hl)
        sbc #255
        add #>(_shared_pairs)
        ld b,a
        .endm
        .macro shared_store
        inc c
        ld a,(bc)
        ld (hl),a
        dec c
        res 1,h
        ld a,(bc)
        ld (hl+),a
        .endm
        .macro shared_outer normal, deck, store
        ld a,(hl)
        cp #148
        jr c,normal
        jr z,deck
        cp #233
        jr nc,deck
        sub #153
        cp #54
        jr c,deck
        ld a,(hl)
normal:
        shared_pair
        jr store
deck:
        ld a,(de)
        add a
        ld c,a
        set 1,h
        ld b,#>(_shared_pairs+3840)
        bit 2,(hl)
        jr z,store
        inc b
store:
        shared_store
        inc e
        .endm
        ld hl,#0xd000
        ld de,#0xde60
        call 71440$
        ; Center four rows, no floor reflection or deck codes.
71400$:
        .rept 10
        ld a,(hl)
        shared_pair
        shared_store
        .endm
        ld a,l
        and #31
        cp #20
        jp nz,71400$
        ld a,l
        add #12
        ld l,a
        jp nc,71400$
        inc h
71410$:
        .rept 5
        ld a,(hl)
        add a
        ld c,a
        set 1,h
        ld a,(hl)
        ld d,a
        res 5,a
        sbc #255
        add #>(_shared_pairs)
        ld b,a
        inc c
        ld a,d
        and #32
        ld d,a
        ld a,(bc)
        xor d
        ld (hl),a
        dec c
        res 1,h
        ld a,(bc)
        ld (hl+),a
        .endm
        ld a,l
        and #31
        cp #20
        jp nz,71410$
        ld a,l
        add #12
        ld l,a
        cp #64
        jp nz,71410$
        ld de,#0xdeb0
71440$:
        shared_outer 71441$,71442$,71443$
        shared_outer 71444$,71445$,71446$
        shared_outer 71447$,71448$,71449$
        shared_outer 71450$,71451$,71452$
        ld a,l
        and #31
        cp #20
        jp nz,71440$
        ld a,l
        add #12
        ld l,a
        ld a,e
        or a
        ret z
        cp #0xb0
        jp nz,71440$
        ret
        .mdelete shared_outer
        .mdelete shared_store
        .mdelete shared_pair
        ; Align the first pair page. The cartridge test checks the linked
        ; address as well as each byte in all 14 visible rows.
        .ds 768 - (. - _draw_shared_tiles)
    __endasm;
}
