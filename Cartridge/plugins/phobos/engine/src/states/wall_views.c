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

/* C is the screen column. B is the face (axis and distance), D the
   distance band and E the selected strip base. Keep the scan in registers
   so material selection does not spill to the stack for each column.
   GameAssemblyOffsets and RapidOffsets check the WRAM layout. */
void draw_wall_views(void) BANKED NAKED {
    __asm
        ld c,#0
53100$:
        ; A zero face is an opening or a mixed column.
        ld h,#0xd4
        ld a,c
        add #0xe0
        ld l,a
        ld a,(hl)
        or a
        jp z,53190$
        ld b,a
        and #127
        ld d,#0
        cp #34
        jr c,53110$
        inc d
        cp #64
        jr c,53110$
        inc d
53110$:
        ld a,c
        add #0xa8
        ld l,a
        ld a,(hl)
        add d
        ld e,a
        ; The incoming material already has stride 5.
        ld a,(_view_mode)
        cp #9
        ld hl,#_materials
        jr nz,53120$
        ld hl,#_shared_materials
53120$:
        ld a,l
        add e
        ld l,a
        jr nc,53121$
        inc h
53121$:
        ld a,(hl)
        or a
        jp z,53190$
        ld e,a
        ; Preserve the emitting face. The unlit face uses wall U.
        cp #80
        jr nz,53140$
        bit 7,b
        jr z,53190$
        ld h,#0xd4
        ld a,c
        add #0xc0
        ld l,a
        ld a,(hl)
        rrca
        and #12
        add #80
        jr 53180$
53140$:
        ld hl,#_rays
        ld a,l
        add c
        ld l,a
        jr nc,53141$
        inc h
53141$:
        ; Use actual ray direction before rounding to an angle bucket.
        ; A monitor back keeps its neutral panels when viewed from
        ; the opposite side. Skip those strips at every distance.
        ld a,(#0xc197)
        add (hl)
        bit 7,b
        jr z,53142$
        bit 7,a
        jr nz,53142$
        ld b,a
        ld a,e
        cp #16
        jr z,53190$
        ld a,b
        ld b,#128
53142$:
        add #4
        bit 7,b
        jr z,53150$
        add #64
53150$:
        and #248
        ld b,a
        ld a,c
        add #0xc0
        ld l,a
        ld h,#0xd4
        ld a,(hl)
        swap a
        rlca
        and #7
        or b
        ; wall_angles[scale*256 + ((angle & 248) | ((u>>3)&7))].
        ld hl,#_wall_angles
        add l
        ld l,a
        ld a,h
        adc d
        ld h,a
        ld a,(hl)
        add e
53180$:
        ld e,a
        push bc
        ld a,c
        call _strip
        pop bc
53190$:
        inc c
        ld a,c
        cp #20
        jp nz,53100$
        xor a
        ld (#0x4000),a
        ret
    __endasm;
}
