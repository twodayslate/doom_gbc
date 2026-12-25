#ifndef FAST_COLOR_H
#define FAST_COLOR_H

#include "fast_color_data.inc"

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
        ; Only the outer two rows of each plane need a second lookup.
        ; C holds the original material pair for the palette lookup.
        .macro read_shape phase
        .if phase
        .if phase-1
        call 01512$
        .else
        call 01511$
        .endif
        .else
        ld a,(bc)
        .endif
        .endm
        .macro fast_pair advance,phase
        ld a,(hl+)
        swap a
        or (hl)
        inc hl
        ld c,a
        read_shape phase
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
        read_shape phase
        ld (de),a
        .endm
        .macro next_pair
        ld a,e
        add #32
        ld e,a
        .endm
        ; Walk tile pages 0/2/4 through their shared attribute pages 1/3.
        fast_pair inc,1
        next_pair
        fast_pair dec,0
        next_pair
        fast_pair inc,0
        next_pair
        fast_pair inc,0
        next_pair
        inc d
        fast_pair dec,0
        next_pair
        fast_pair dec,0
        next_pair
        fast_pair inc,2
        pop bc
        inc c
        ld a,c
        cp #20
        jp nz,01502$
        xor a
        ld (#0x4000),a
        ret

        ; E holds (row * 32 + x) & 255. Both pairs of rows use a
        ; 52-byte window ending immediately before the aligned tables.
01511$:
        ld a,c
        or a
        jr nz,01514$
        ld a,e
        add #152
        jr 01513$
01512$:
        ld a,c
        ; Only complete neutral paving or a join between its two shades.
        and #0xdd
        jr nz,01514$
        ld a,e
        add #76
01513$:
        push hl
        ld l,a
        ld h,#>(_fast_pairs)
        ld a,(hl)
        pop hl
        ret
01514$:
        ld a,(bc)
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

static void pack_fast_color(void) {
    const uint8_t *index=fast_pairs+FAST_INK_PAD;
    /* Sector lighting uses the two low bits. Only the neutral material
       ramp changes. Never relight the HUD, actors, liquid or hazard bands. */
    uint8_t light=SECT[G.zone].light_ramp & 3u;
    uint8_t bright=light<2u ? 0u : (light==3u ? 1u : 2u);
    if (bright!=G.fast_bright) {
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
            if (y<2u && !pair) shape=fast_pairs[FAST_INK_PAD-104u+cell];
            if (y>=12u && !(pair&0xddu))
                shape=fast_pairs[FAST_INK_PAD-52u+cell-12u*32u];
            PERF_TILES[cell]=shape;
            PERF_ATTR[cell]=column[(y>=6 && y<=9 ? 768u : 256u)+pair];
        }
    }
    SWITCH_RAM(0);
}
#endif

