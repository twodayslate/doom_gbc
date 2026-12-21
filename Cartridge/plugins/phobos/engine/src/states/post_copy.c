#pragma bank 255
#include "doom.h"
#define COUNTS ((uint8_t *)0xd3c0u)
#define CUTS ((uint8_t *)0xd280u)
#define SUPPORT ((uint8_t *)0xd540u)
/* Expand the sampled lanes in place, across the visible 20 tiles of one row. */
static void expand_strip(uint8_t *p) NAKED {
    p;
    __asm
        ld h,d
        ld l,e
        ld a,(#0xd1bc)
        cp #2
        jr z,51188$
        .rept 5
        ld a,(hl+)
        ld (hl+),a
        ld (hl+),a
        ld (hl+),a
        .endm
        ret
51188$:
        .rept 10
        ld a,(hl+)
        ld (hl+),a
        .endm
        ret
    __endasm;
}
static void expand_map(void) NAKED {
    __asm
        ld de,#0xd000
        ld c,#2
        ld a,(#_geometry_only)
        or a
        jr z,51189$
        dec c
51189$:
        ld b,#14
51190$:
        call _expand_strip
        ld hl,#32
        add hl,de
        ld d,h
        ld e,l
        dec b
        jr nz,51190$
        ld hl,#64
        add hl,de
        ld d,h
        ld e,l
        dec c
        jr nz,51189$
        ret
    __endasm;
}
static void spread_depth(void) NAKED {
    __asm
        ld a,(#0xd1bc)
        cp #2
        ld b,#10
        jr z,51191$
        ld b,#5
51191$:
        ld hl,#0xc1b8
51192$:
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        push bc
        ld b,a
        ld a,(#0xd1bc)
        dec a
51193$:
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        dec a
        jr nz,51193$
        pop bc
        dec b
        jr nz,51192$
        ret
    __endasm;
}
void expand_post_maps(void) BANKED {
    expand_map();
}
void expand_posts(void) BANKED {
    /* Propagate the same wall silhouette as the color map into every sprite lane. */
    uint8_t width = POST_WIDTH;
    spread_depth();
    expand_strip(WALL_TOP);expand_strip(WALL_BOTTOM);
    if (*(uint8_t *)0xd5f7) {
        expand_strip(LEDGE_INNER_Y);expand_strip(LEDGE_OUTER_Y);
    }
    if (*(uint8_t *)0xd5a9) {
        expand_strip(SHORE_HEIGHT);expand_strip(SHORE_HEIGHT+32);
    }
    if (!*(uint8_t *)0xce04) return;
    SVBK_REG=7;
    for(uint8_t x=0;x<20;x+=width) {
        uint8_t n=COUNTS[x];if(!n) continue;
        for(uint8_t i=x+1;i<x+width;++i) {
            COUNTS[i]=n;
            memcpy(CUTS+16u*i,CUTS+16u*x,2*n);
            memcpy(SUPPORT+8u*i,SUPPORT+8u*x,n);
        }
    }
    SVBK_REG=G.performance_buffer;
}

#include "step_materials.inc"
#include "flat_walls.inc"
#include "material_halves.inc"
/* In dithered views DE60..DEFF replaces the textured deck blitter. A
   nonzero entry is one plus the full CGB palette for a uniform material.
   Split faces, relief, switches and stair or door art retain their UV pass. */
void prepare_plain_spans(void) BANKED {
    uint8_t *span=(uint8_t *)0xde60;
    for (uint8_t t=0;t<128;++t) {
        span[t]=0;
        if (t>=FLAT_PIER_MATERIAL || t==FLAT_GREEN_PANEL || t==FLAT_TAN_PANEL ||
            (t>=WAD_STEP1 && t<WAD_STEP6) || perf_other_half[t]!=t) continue;
        uint8_t attr=((uint8_t *)0xb000)[4u*t+3];
        if (!(attr&0x38)) span[t]=1+(attr&0x17);
    }
}
