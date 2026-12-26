#ifndef FAST_COLOR_H
#define FAST_COLOR_H

#include "fast_color_data.inc"
#include "plane_palette.h"

/* Columns may live in the SRAM3 canvas or in the SRAM1 post cache. Two four-row material codes form
   one index into adjacent tile and attribute pages. Alternating store order
   across rows saves two pointer adjustments per output tile. */
static void pack_fast_aligned(uint8_t page) NAKED {
    page;
    __asm
        ld b,a
        ld c,#0
01502$:
        ; Use the wall material selected by this ray.
        push bc
        ld a,c
        add #0xa8
        ld e,a
        ld d,#0xd4
        ld a,(de)
        add b
        ld b,a
        ld a,c
        add a
        add #0x80
        ld l,a
        ld h,#0xd4
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,#3
        ; A7..A9 selects live SRAM3, B4..BB selects cached SRAM1.
        bit 4,h
        jr z,01504$
        ld a,#1
01504$:
        ld (#0x4000),a
        ld d,#0xd0
        ld e,c
        .macro fast_pair advance
        ld a,(hl+)
        swap a
        or (hl)
        inc hl
        ld c,a
        ld a,(bc)
        ld (de),a
        inc d
        inc d
        advance b
        ld a,(bc)
        ld (de),a
        ; The even row begins with bit 5 clear, including row 8.
        set 5,e

        ld a,(hl+)
        swap a
        or (hl)
        inc hl
        ld c,a
        ld a,(bc)
        ld (de),a
        dec d
        dec d
        advance b
        ld a,(bc)
        ld (de),a
        .endm
        .macro next_pair
        ld a,e
        add #32
        ld e,a
        .endm
        ; Walk tile pages 0/2/4 through their shared attribute pages 1/3.
        fast_pair inc
        next_pair
        fast_pair dec
        next_pair
        fast_pair inc
        next_pair
        fast_pair inc
        next_pair
        inc d
        fast_pair dec
        next_pair
        fast_pair dec
        next_pair
        fast_pair inc
        pop bc
        inc c
        ld a,c
        cp #20
        jp nz,01502$
        xor a
        ld (#0x4000),a
        ret

    __endasm;
}

static void install_fast_color(void) {
    /* Bank 1 signed tiles 0..31 and 48..127. Leave 32..47 for the portrait. */
    VBK_REG=1;
    memcpy((void *)0x9000u,fast_shapes,32u*16u);
    memcpy((void *)0x9300u,fast_shapes+32u*16u,sizeof(fast_shapes)-32u*16u);
    VBK_REG=0;
    set_bkg_palette(0,4,fast_colors);
    set_bkg_palette(5,1,fast_colors+16);
    G.fast_bright=0;
}

/* The first ramp matches the atlas installed with the LCD off. Keep this
   table visible to the desktop projector, which bakes light per surface. */
const uint16_t shared_light[]={
    RGB(2,2,2),RGB(4,4,4),RGB(6,6,6),RGB(9,9,9),
    RGB(5,5,4),RGB(10,10,9),RGB(13,14,12),RGB(19,20,17),
    RGB(2,2,2),RGB(5,5,5),RGB(9,9,8),RGB(14,14,12),
};

void present_shared_light(uint8_t buffer) BANKED {
    /* Relighting while drawing recolors the old page. Publish only the
       incoming page's ramp, from either VBlank presentation path. */
    uint8_t previous=SVBK_REG;
    SVBK_REG=buffer;
    uint8_t bright=SHARED_PAGE_LIGHT;
    SVBK_REG=previous;
    if (bright!=G.fast_bright) {
        G.fast_bright=bright;
        set_bkg_palette(5,1,shared_light+4u*bright);
    }
}

static void pack_fast_color(void) {
    const uint8_t *index=fast_pairs+FAST_INK_PAD;
    /* Sector lighting uses the two low bits. Only the neutral material
       ramp changes. Never relight the HUD, actors, liquid or hazard bands. */
    uint8_t light=SECT[G.zone].light_ramp & 3u;
    uint8_t bright=light<2u ? 0u : (light==3u ? 1u : 2u);
    if (view_mode==VIEW_SHARED) {
        SHARED_PAGE_LIGHT=bright;
    } else if (bright!=G.fast_bright) {
        G.fast_bright=bright;
        set_bkg_palette(5,1,fast_colors+16u+4u*bright);
    }
    if (((uint16_t)index & 255u)==0) {
        pack_fast_aligned((uint16_t)index>>8);
        return;
    }
    /* Relinking can move the module. Keep correct colors even if a build
       cannot use the fast single-register index. */

    for (uint8_t x=0;x<SOURCE_BSP_COLUMNS;++x) {
        const uint8_t *src=((const uint8_t **)SOURCE_BSP_POINTER_ADDR)[x];
        const uint8_t *column=index+((uint16_t)((const uint8_t *)SOURCE_BSP_MATERIAL_ADDR)[x]<<8);
        SWITCH_RAM((uint16_t)src>=0xb400u ? 1 : 3);
        for (uint16_t cell=x;cell<14u*32u;cell+=32u) {
            uint8_t pair=(src[0]<<4)|src[1];
            src+=2;
            uint8_t y=cell>>5;
            uint8_t shape=column[((uint16_t)fast_tile_page[y]<<8)+pair];
            PERF_TILES[cell]=shape;
            PERF_ATTR[cell]=column[(y>=6 && y<=9 ? 768u : 256u)+pair];
        }
    }
    SWITCH_RAM(0);
}
#endif

