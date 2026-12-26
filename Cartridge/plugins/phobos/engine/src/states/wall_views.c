#pragma bank 255
#include "source_render.h"
#include "wall_views.inc"

void load_wall_views(void) BANKED {
    /* Bank zero, signed BG. Leave the portrait and the low flat IDs alone. */
    VBK_REG=0;
    memcpy((void *)0x9300u,wall_strips,512);
    memcpy((void *)0x9600u,wall_strips+512,512);
}

void read_wall_view(uint8_t id, uint8_t *pixels) BANKED {
    memcpy(pixels,wall_strips+((uint16_t)(id-(id<96 ? 48 : 64))<<4),16);
}

/* Walk the same two-band pairs as the regular color packer. Only whole
   masonry cells qualify. Never replace horizontal trim, silhouettes,
   switch/door parts, mixed floor cells or the upper rims of portals. */
static void strip(uint8_t x, uint8_t tile) NAKED {
    x; tile;
    __asm
        ld c,e
        ld e,a
        add a
        add #0x80
        ld l,a
        ld h,#0xd4
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,#3
        bit 4,h
        jr z,53001$
        ld a,#1
53001$:
        ld (#0x4000),a
        ld d,#0xd0
        ; C is the start of a four-tile strip. The offsets follow
        ; the display pitch, crossing one page boundary after row 7.
        .macro wall_cell row, next
        ld a,(hl+)
        ld b,a
        ld a,(hl+)
        and #254
        cp #4
        jr nz,next
        ld a,b
        dec a
        cp #5
        jr nc,next
        dec a
        jr z,next
        ld a,c
        add #row
        ld (de),a
        set 1,d
        ld a,(de)
        and #7
        ld (de),a
        res 1,d
next:
        ld a,e
        add #32
        ld e,a
        .endm
        wall_cell 0, 53010$
        wall_cell 1, 53011$
        wall_cell 2, 53012$
        wall_cell 3, 53013$
        wall_cell 0, 53014$
        wall_cell 1, 53015$
        wall_cell 2, 53016$
        wall_cell 3, 53017$
        inc d
        wall_cell 0, 53018$
        wall_cell 1, 53019$
        wall_cell 2, 53020$
        wall_cell 3, 53021$
        wall_cell 0, 53022$
        wall_cell 1, 53023$
        .mdelete wall_cell
        ret
    __endasm;
}

static const uint8_t rays[]={225,227,230,233,236,239,242,246,250,254,2,6,10,14,17,20,23,26,29,31};
/* Material offsets have a stride of five. Preserve light banks,
   electronics, inset dark walls and the existing close alloy fittings.
   Sage siding uses a darker strip at depth. */
static const uint8_t materials[]={
    48,48,48,0,0,  0,0,0,0,0,  112,112,112,0,0,  0,0,0,0,0,
    0,0,0,0,0,  0,96,96,0,0,  96,96,96,0,0,  64,64,48
};

/* The shared library adds two more world-space strips. These numbers
   select temporary material keys, never the resident VRAM tile IDs.
   The back of a luminous panel has rails, the emitting side keeps its
   continuous lights. Leave the other view's shorter strip set intact. */
static const uint8_t shared_materials[]={
    48,48,48,0,0,  80,80,80,0,0,  112,112,112,0,0,  16,16,16,0,0,
    0,0,0,0,0,  0,96,96,0,0,  96,96,96,0,0,  64,64,48
};

void draw_wall_views(void) BANKED {
    const uint8_t *profiles=view_mode==VIEW_SHARED ? shared_materials : materials;
    for (uint8_t x=0;x<SOURCE_BSP_COLUMNS;++x) {
        uint8_t face=((uint8_t *)SOURCE_BSP_FACE_ADDR)[x];
        if (!face) continue;
        uint8_t z=face&127;
        uint8_t scale=z<34 ? 0 : z<64 ? 1 : 2;
        uint8_t base=profiles[((uint8_t *)SOURCE_BSP_MATERIAL_ADDR)[x]+scale];
        if (!base) continue;
        uint8_t angle=G.yaw+rays[x]+4u;
        if (face&128) angle+=64;
        uint8_t u=((uint8_t *)SOURCE_BSP_TANGENT_ADDR)[x];
        if (base==80) {
            if (face&128) strip(x,80+((u>>1)&12));
            continue;
        }
        uint8_t index=(angle&248u)|((u>>3)&7);
        const uint8_t *page=wall_angles+((uint16_t)scale<<8);
        strip(x,base+page[index]);
    }
    SWITCH_RAM(0);
}
