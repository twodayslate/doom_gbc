#ifndef COMBAT_MAPS_H
#define COMBAT_MAPS_H
#include "doom.h"

/* The directory descends from the last word in the bank. The short
   reader runs from WRAM7 while ROM is remapped and keeps the PCM timer
   enabled outside the two dependent reads. DE=row, B=bank, C=column. */
static uint8_t combat_lookup(uint16_t row, uint16_t query) NAKED {
    row; query;
    __asm
        ld a,e
        cpl
        ld l,a
        ld a,d
        cpl
        and #63
        ld h,a
        add hl,hl
        ldh a,(#0xff70)
        push af
        ld a,#7
        ldh (#0xff70),a
        call 0xd9a0
        pop af
        ldh (#0xff70),a
        ld a,e
        bit 1,c
        jr z,49650$
        swap a
49650$:
        bit 0,c
        jr z,49651$
        rrca
        rrca
49651$:
        and #3
        ret
    __endasm;
}
enum { COMBAT_EXACT=0, COMBAT_CLEAR=1, COMBAT_BLOCKED=2 };
#define COMBAT_QUERY(bank,col) (((uint16_t)((bank)-256+G.mission)<<8) | (uint8_t)(col))
#define SIGHT_MAP(src,dst) combat_lookup((src),COMBAT_QUERY(274,(dst)))
#define FOOTING_MAP(block,x,y) combat_lookup((block),COMBAT_QUERY(440,(((uint8_t)(y)>>1)&56)|(((uint8_t)(x)>>4)&7)))
#endif
