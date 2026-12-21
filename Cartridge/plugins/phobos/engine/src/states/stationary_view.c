#pragma bank 255
#include "doom.h"
#include "plane_memory.h"
#include "plane_palette.h"

/* The first 32 entries in the compositor's SRAM3 dictionary occupy B400..B5FF.
   The pristine tile and attribute rows fit in the following 560 bytes. */
#define SAVED_MAP ((uint8_t *)0xb600u)
#define SAVED_ATTR (SAVED_MAP + 280)
#define SAVED_VALID (*(uint8_t *)0xb830u)

static void pack_map(uint8_t *dst,const uint8_t *src) NAKED {
    dst; src;
    __asm
        ld h,b
        ld l,c
        ld b,#14
50160$:
        .rept 20
        ld a,(hl+)
        ld (de),a
        inc de
        .endm
        ld a,l
        add #12
        ld l,a
        jr nc,50161$
        inc h
50161$:
        dec b
        jr nz,50160$
        ret
    __endasm;
}
static void unpack_map(uint8_t *dst,const uint8_t *src) NAKED {
    dst; src;
    __asm
        ld h,b
        ld l,c
        ld b,#14
50162$:
        .rept 20
        ld a,(hl+)
        ld (de),a
        inc de
        .endm
        ld a,e
        add #12
        ld e,a
        jr nc,50163$
        inc d
50163$:
        dec b
        jr nz,50162$
        ret
    __endasm;
}
void stationary_background(void) BANKED {
    SWITCH_RAM(3);
    if (SAVED_VALID) {
        SVBK_REG=G.performance_buffer;
        uint8_t epoch=*(uint8_t *)0xd555;
        G.performance_buffer ^= 1;
        SVBK_REG=G.performance_buffer;
        /* Next camera change must revalidate cached intersections. The
           live depth, mask and floor-occlusion arrays still describe this pose. */
        *(uint16_t *)0xd550=65535;
        *(uint8_t *)0xd555=epoch;
        DETAIL_COUNT=0;
        unpack_map(PERF_TILES,SAVED_MAP);
        unpack_map(PERF_ATTR,SAVED_ATTR);
        PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
        SWITCH_RAM(0);
        return;
    }
    SWITCH_RAM(0);
    draw_performance();
    finish_frame();
    SVBK_REG=G.performance_buffer;
    /* Detail patterns use different VRAM IDs on alternating pages. */
    if (!DETAIL_COUNT && PLANE_PALETTE_SLOT>=8) {
        SWITCH_RAM(3);
        *(uint8_t *)PLANE_CACHE_VALID_ADDR=0; /* The pose cache shares this region. */
        pack_map(SAVED_MAP,PERF_TILES);
        pack_map(SAVED_ATTR,PERF_ATTR);
        SAVED_VALID=1;
        SWITCH_RAM(0);
    }
}

/* Capture the pristine scene after fine plane coverage and before actors.
   Leased patterns require a fresh draw so another page cannot recycle them. */
void cache_plane_background(uint8_t safe) BANKED {
    uint8_t previous=SVBK_REG;
    SWITCH_RAM(3);
    SAVED_VALID=0;
    SVBK_REG=G.performance_buffer;
    if (safe && PLANE_PALETTE_SLOT>=8 && !DETAIL_COUNT && !(G.prev&(J_LEFT|J_RIGHT))) {
        *(uint8_t *)PLANE_CACHE_VALID_ADDR=0;
        pack_map(SAVED_MAP,PERF_TILES);
        pack_map(SAVED_ATTR,PERF_ATTR);
        SAVED_VALID=1;
    }
    SVBK_REG=previous;
}
