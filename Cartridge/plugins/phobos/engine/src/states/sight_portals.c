#pragma bank 255
#include "doom.h"

/* Three pages reserved above the stationary ray cache in WRAM six hold
   the optical substitutions for the current 64x64 physical cache. */
typedef struct { uint16_t y, x; uint8_t sector; } SightCell;
#include "sight_portals.inc"
#define WINDOW_COUNT (*(uint8_t *)0xdffcu)

void cache_sight_portals(void) BANKED {
    uint8_t previous = SVBK_REG;
    SVBK_REG = 6;
    uint16_t count = 0;
    /* The importer sorts by (y,x). Skip all rows before the open
       interior, then stop at its far boundary. Origins can be negative. */
    uint16_t lo=starts[G.mission], limit=starts[G.mission+1], hi=limit;
    int16_t first=G.cy+1, last=G.cy+62;
    while (lo<hi) {
        uint16_t mid=(lo+hi)>>1;
        if ((int16_t)cells[mid].y<first) lo=mid+1;
        else hi=mid;
    }
    const SightCell *end = cells + limit;
    for (const SightCell *p=cells+lo; p<end && (int16_t)p->y<=last; ++p) {
        uint16_t x=p->x-G.cx;
        /* The fine march always ends at the sealed outside row. */
        if (x-1u>=62u) continue;
        uint16_t y=p->y-G.cy;
        uint8_t *cell = CACHE + (y<<6) + x;
        if (*cell != 255) continue;
        ((uint8_t *)0xda00)[count] = (uint16_t)cell;
        ((uint8_t *)0xdb00)[count] = (uint16_t)cell >> 8;
        /* The importer resolves the static optical ID once. Cell
           placement and solid-wall rejection still use the live grid. */
        ((uint8_t *)0xdc00)[count++] = p->sector;
    }
    WINDOW_COUNT = count;
    SVBK_REG = previous;
}

static void swap_grid(uint8_t restore) NAKED {
    restore;
    __asm
        ld c,a
        ldh a,(#0xff70)
        push af
        ld a,#6
        ldh (#0xff70),a
        ld a,(#0xdffc)
        ld b,a
        or a
        jr z,49233$
        ld l,#0
49230$:
        ld h,#0xda
        ld e,(hl)
        ld h,#0xdb
        ld d,(hl)
        ld h,#0xdc
        ld a,(hl+)
        or c
        ld (de),a
        dec b
        jr nz,49230$
49233$:
        pop af
        ldh (#0xff70),a
        ret
    __endasm;
}

void apply_sight_portals(uint8_t restore) BANKED {
    swap_grid(restore);
}
