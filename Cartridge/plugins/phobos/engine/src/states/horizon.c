#pragma bank 255
#include "doom.h"
#include "sin128.inc"

/* Start the coarse march in the fine cell just beyond the local window.
   Coordinates are 8.8 fixed point, with each whole unit covering 64 Doom units. */
void scan_horizon(void) BANKED NAKED {
    __asm
        ld a,(#0xd400)
        ld c,a
        and #63
        rrca
        rrca
        ld e,a
        and #0xc0
        ld l,a
        ld a,e
        and #15
        ld h,a
        ld a,(#0xb1fc)
        ld e,a
        ld a,(#0xb1fd)
        ld d,a
        add hl,de
        ld a,l
        ld (#0xd590),a
        ld a,h
        ld (#0xd591),a
        ld a,c
        and #0xc0
        ld l,a
        ld a,(#0xd401)
        and #15
        ld h,a
        ld a,(#0xb1fe)
        ld e,a
        ld a,(#0xb1ff)
        ld d,a
        add hl,de
        ld a,l
        ld (#0xd592),a
        ld a,h
        ld (#0xd593),a
        ldh a,(#0xffb5)
        ld c,a
        add #64
        ld de,#0xd594
        call 47600$
        ld a,c
        call 47600$
        xor a
        ld (#0xd59b),a
        call 0xdf58
        ld a,(#0xd406)
        cp #2
        ret nz
        ld a,(#0xd59b)
        cp #32
        jr nc,47601$
        add a
        add a
        add a
        ld hl,#0xd402
        add (hl)
        jr nc,47602$
47601$:
        ld a,#255
47602$:
        ld (#0xd402),a
        ret
47600$:
        ld hl,#_sin128
        add l
        ld l,a
        jr nc,47603$
        inc h
47603$:
        ld a,(hl)
        cp #64
        jr nz,47604$
        ld a,#127
        jr 47605$
47604$:
        add a
47605$:
        ld (de),a
        inc e
        add a
        sbc a,a
        ld (de),a
        inc e
        ret
    __endasm;
}
