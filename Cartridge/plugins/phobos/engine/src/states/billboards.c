#pragma bank 255
#include "billboard.h"
#include "masked_view.h"
#include "plane_flat_tiles.h"
#include "plane_pool.h"
#include "flat_faces.h"
#include "plane_palette.h"
void paint_plane_contours(void) BANKED;
void paint_feature_ceilings(void) BANKED;
void cache_plane_background(uint8_t safe) BANKED;

/* Slow path for a native pose which exceeds the OAM/scanline budget. Borrow
   only tiles unused by BOTH pages. Restore the old atlas entries after the
   flip. The signed background tile addresses never overlap hardware OBJ art.
   The two persistent 256-byte ownership lists live above the spill IDs in
   WRAM 7. SRAM 3 holds compositor scratch independently of cached rays. */
#define OWN ((uint8_t *)0xde00u)
#define NEXT ((uint8_t *)0xdf00u)
#define OLD ((uint8_t *)0xa400u)
#define USED ((uint8_t *)0xa500u)
#define NEW ((uint8_t *)0xa600u)
#define ALIAS ((uint8_t *)0xa700u)
#define XS ((uint8_t *)0xa800u)
#define YS ((uint8_t *)0xa8a0u)
#define COLORS ((uint8_t *)0xa920u) /* one row of 20 tiles, 8 scanlines */
/* The presenter can retire tiles between movement ticks. Use the free
   aligned slot after the spill cache and before the palette kernel at BFB0. */
#define DMA_TILE ((uint8_t *)0xbf80u)
typedef char SpillBeforeDmaTile[(0xbb00u + SPILL_CACHE_CAPACITY * sizeof(Seen) <= 0xbf80u) ? 1 : -1];
#define ROW ((uint8_t *)0xb300u)
#define PAINTED ((uint8_t *)0xb100u) /* per screen cell, distinguishes aliases from painted tiles */
/* The monster block cache ends at B2C8 and blend scratch begins at B2D0.
   Only allocate_tile sets ownership, in strictly increasing atlas order. */
#define VISIBLE_LIMIT (*(uint16_t *)0xb2cau)
#define QUEUED_LIMIT (*(uint16_t *)0xb2ccu)
#define ALLOCATED_LIMIT (*(uint16_t *)0xb2ceu)
#define NEXT_ID (*(uint16_t *)0xb2c0u)

#include "door_shades.inc"
#include "billboard_shades.inc"
#include "flat_walls.inc"
static const uint8_t solid_ids[] = {FLAT_WALL_BLACK, FLAT_WALL_SHADOW, FLAT_WALL_LIGHT,
                                    FLAT_WALL_HIGHLIGHT};
#define VALID ((uint8_t *)0xb860u)
#define HASH ((uint8_t *)0xb900u)
#define USERS ((uint8_t *)0xba00u)
static uint8_t map_palette(uint8_t object) {
    static const uint8_t colors[] = {0, 1, 2, 4, 4, 3, 0, 1};
    return object == G.palette_next ? 6 : colors[object];
}
static uint8_t *tile_addr(uint8_t id) { return (uint8_t *)(0x9000 + (int16_t)(int8_t)id * 16); }
static void write_tile(uint8_t id, const uint8_t *src) {
    uint16_t dst = (uint16_t)tile_addr(id);
    /* General DMA transfers one aligned tile in the HBlank/OAM interval.
       The raster band is already aligned. Stage stack or ROM copies first. */
    uint16_t addr = (uint16_t)src;
    if ((addr & 15) || addr < 0xa000 || addr >= 0xe000) {
        memcpy(DMA_TILE, src, 16);
        addr = (uint16_t)DMA_TILE;
    }
    VBK_REG = 0;
    HDMA1_REG = addr >> 8;
    HDMA2_REG = addr;
    HDMA3_REG = (dst >> 8) & 31;
    HDMA4_REG = dst;
    while ((LCDC_REG & 128) && (STAT_REG & 3) == 3) {
    }
    HDMA5_REG = 0;
}
/* A=attributes, DE=tile; in-place flips avoid a second C-stack tile. */
static void flip_background(uint8_t attr, uint8_t *out) NAKED {
    attr; out;
    __asm
        ld c,a
        and #96
        ret z
        push de
        ld h,d
        ld l,e
        bit 5,c
        jr z,47631$
        ld b,#16
47630$:
        ld e,(hl)
        xor a,a
        .rept 8
            rr e
            rla
        .endm
        ld (hl+),a
        dec b
        jr nz,47630$
47631$:
        pop hl
        bit 6,c
        ret z
        ld d,h
        ld e,l
        ld a,e
        add #14
        ld e,a
        jr nc,47632$
        inc d
47632$:
        ld b,#4
47633$:
        ld a,(de)
        ld c,(hl)
        ld (hl+),a
        ld a,c
        ld (de),a
        inc de
        ld a,(de)
        ld c,(hl)
        ld (hl+),a
        ld a,c
        ld (de),a
        dec de
        dec de
        dec de
        dec b
        jr nz,47633$
        ret
    __endasm;
}
static uint8_t read_detail_tile(uint8_t id,uint8_t *data) {
    uint8_t slot;
    if (G.performance_buffer==2) {
        if ((uint8_t)(id-152)<4) slot=id-152;
        else if ((uint8_t)(id-172)<4) slot=id-168;
        else return 0;
    } else {
        if ((uint8_t)(id-192)<4) slot=id-192;
        else if ((uint8_t)(id-212)<4) slot=id-208;
        else return 0;
    }
    uint8_t bank=SVBK_REG&7;
    SVBK_REG=G.performance_buffer;
    uint8_t active=slot<DETAIL_COUNT;
    if (active) memcpy(data,DETAIL_TILES+16u*slot,16);
    SVBK_REG=bank;
    return active;
}
static void background_tile(uint8_t id, uint8_t attr, uint8_t *out) {
    if (!(attr & 8) && !NEW[id] &&
        !(view_mode && !geometry_only && ((attr&7)==6 || (PLANE_PALETTE_SLOT<8 && (attr&7)==PLANE_PALETTE_SLOT)) && IS_PLANE_STATIC(id))) {
        read_atlas_tile(id, out);
    } else if ((attr & 8) && read_detail_tile(id,out)) {
        /* Staged door detail art has not reached VRAM yet. */
    } else {
        VBK_REG = (attr >> 3) & 1;
        volatile uint8_t *src = tile_addr(id);
        for (uint8_t i = 0; i < 16; ++i) {
            while (STAT_REG & 2) {}
            out[i] = src[i];
        }
        VBK_REG = 0;
    }
    flip_background(attr, out);
}
/* Find only cells that refer to borrowed atlas entries. Most rows have
   none. Keep the scan in registers and skip each row's hidden columns. */
static uint16_t next_borrowed(uint16_t cell) NAKED {
    cell;
    __asm
        ld a,d
        add #0xd2
        ld h,a
        ld l,e
        ld d,#0xa4
47554$:
        ld a,l
        and #31
        cp #20
        jr c,47555$
        ld a,l
        add #12
        ld l,a
        jr nc,47555$
        inc h
47555$:
        ld a,h
        cp #0xd3
        jr c,47556$
        ld a,l
        cp #0xc0
        jr nc,47558$
47556$:
        bit 3,(hl)
        jr nz,47557$
        dec h
        dec h
        ld e,(hl)
        inc h
        inc h
        ld a,(de)
        or a
        jr nz,47558$
47557$:
        inc hl
        jr 47554$
47558$:
        ld a,h
        sub #0xd2
        ld b,a
        ld c,l
        ret
    __endasm;
}
static uint16_t allocate_tile(void) {
    while (NEXT_ID < 256 && USED[NEXT_ID])
        ++NEXT_ID;
    if (NEXT_ID >= 256)
        return 256;
    NEW[NEXT_ID] = USED[NEXT_ID] = 1;
    ALLOCATED_LIMIT=NEXT_ID+1;
    return NEXT_ID++;
}
static void reserve_map(uint8_t bank) NAKED {
    bank;
    // clang-format off
    __asm
        ldh (#0x70),a
        ld hl,#0xd200
        ld d,#0xa5
        ld c,#14
47550$:
        ld b,#20
47551$:
        bit 3,(hl)
        jr nz,47552$
        dec h
        dec h
        ld e,(hl)
        ld a,#1
        ld (de),a
        inc h
        inc h
47552$:
        inc hl
        dec b
        jr nz,47551$
        ld a,#12
        add l
        ld l,a
        jr nc,47553$
        inc h
47553$:
        dec c
        jr nz,47550$
        ret
    __endasm;
    // clang-format on
}
static void prepare_tiles(void) {
    G.footing_block=65535;
    SVBK_REG = 7;
    memcpy(OLD, OWN, 256);
    memset(USED, 0, 256);
    memset(NEW, 0, 256);
    memset(PAINTED, 0, 448);
    NEXT_ID = ALLOCATED_LIMIT = 0;
    if (view_mode && !geometry_only) reserve_static_plane();
    memset(VALID, 0, 32);
    memset(USERS, 0, 256);
    for (uint8_t i = 0; i < 4; ++i)
        USED[solid_ids[i]] = 1;
    if (G.front_buffer)
        reserve_map(G.front_buffer);
    reserve_map(G.performance_buffer);
    if (!G.sprite_bg)
        return;
    /* If this new background actually uses an atlas entry currently showing
       a sprite, relocate the original before swapping the display pages. */
    for (uint16_t i = next_borrowed(0); i < 448; i = next_borrowed(i + 1)) {
        uint8_t original = PERF_TILES[i];
        if (OLD[original] == 1) {
            uint8_t tile[16];
            uint16_t replacement = allocate_tile();
            if (replacement >= 256)
                continue;
            read_atlas_tile(original, tile);
            write_tile(replacement, tile);
            ALIAS[original] = replacement;
            OLD[original] = 2;
        }
        PERF_TILES[i] = ALIAS[original];
    }
}
/* Nearest texel at each LCD pixel center. Only divide at the clipped edge. */
static void axis(uint8_t *out, int16_t edge, uint16_t extent, uint8_t source, uint8_t lo, uint8_t hi) {
    uint32_t phase = (uint32_t)(2 * ((int16_t)lo - edge) + 1) * source;
    uint16_t period = extent * 2, rest = phase % period;
    uint8_t pos = phase / period;
    for (uint8_t i = lo; i < hi; ++i) {
        out[i] = pos;
        rest += 2 * source;
        while (rest >= period) {
            rest -= period;
            ++pos;
        }
    }
}
/* One color lookup per pixel. Pack each eight-pixel group directly into its
   Game Boy bitplanes. XS is a page-aligned list of source X coordinates and
   ROW[255] is transparent, including pixels clipped by a nearer wall. */
static void pack_row(uint8_t *indices, uint8_t *planes, uint8_t groups) NAKED {
    indices;
    planes;
    groups;
    // clang-format off
    __asm
        ldhl sp,#2
        ld a,(hl)
        ld h,d
        ld l,e
        push bc
        ld d,#0xb3
47540$:
        push af
        .rept 8
            ld a,(hl+)
            ld e,a
            ld a,(de)
            rrca
            rl b
            rrca
            rl c
        .endm
        ld d,b
        ld e,c
        pop af
        pop bc
        push af
        ld a,d
        ld (bc),a
        inc bc
        ld a,e
        ld (bc),a
        ld a,#15
        add c
        ld c,a
        jr nc,47541$
        inc b
47541$:
        pop af
        push bc
        ld d,#0xb3
        dec a
        jr nz,47540$
        pop bc
        pop hl
        inc sp
        jp (hl)
    __endasm;
    // clang-format on
}
/* A four-pixel group in a magnified pose can advance at most one source
   pixel per sample. Bake its three advances once for the whole silhouette.
   Two nibble lookups then return both native bitplanes. The OLD/ALIAS mask
   and current background tiles remain available while this scratch is used. */
#define ROW_GROUPS ((uint8_t *)0xaf00u)
#define PACKED_ROW ((uint8_t *)0xafc0u)
#include "sprite_stretch.inc"

static void row_groups(uint8_t lo,uint8_t groups) {
    uint8_t *out=ROW_GROUPS;
    const uint8_t *xs=XS+8u*lo;
    for (uint8_t half=0;half<groups*2;++half,xs+=4) {
        uint8_t mask=0, first=255, last=255, advance=0;
        for (uint8_t k=0;k<4;++k) {
            mask<<=1;
            if (xs[k]==255) continue;
            mask|=1;
            if (first==255) first=xs[k];
            else if (xs[k]!=last) advance|=1u<<(k-1);
            last=xs[k];
        }
        *out++=first;
        *out++=advance;
        *out++=mask | (mask<<4);
    }
}

/* Four successive bits-shifts of the same source pair supply all
   overlapping four-texel windows. ROW[255] supplies transparent padding. */
static void window_row(const uint8_t *packed,uint8_t bytes) NAKED {
    packed; bytes;
    __asm
        ld h,d
        ld l,e
        ld de,#0xb300
49440$:
        push af
        ld b,(hl)
        inc hl
        ld c,(hl)
        cp #1
        jr nz,49441$
        ld c,#0
49441$:
        push hl
        ld h,b
        ld l,c
        .rept 3
            ld a,h
            ld (de),a
            inc e
            add hl,hl
            add hl,hl
        .endm
        ld a,h
        ld (de),a
        inc e
        pop hl
        pop af
        dec a
        jr nz,49440$
        ret
    __endasm;
}
static void stretch_row(uint8_t groups) NAKED {
    groups;
    __asm
        ; DE walks the three-byte group descriptors. C is the output offset.
        ld de,#0xaf00
        ld c,#0xc0
49442$:
        push af
        call 49443$
        swap a
        push af
        call 49443$
        ld b,a
        pop af
        ld h,a
        xor b
        and #0xf0
        xor b
        ld l,a
        ld a,h
        xor b
        and #15
        xor b
        swap a
        ld b,a
        ld a,l
        ld l,c
        ld h,d
        ld (hl+),a
        ld (hl),b
        inc l
        ld c,l
        pop af
        dec a
        jr nz,49442$
        ret
49443$:
        ld a,(de)
        inc e
        ld l,a
        ld h,#0xb3
        ld b,(hl)
        ld a,(de)
        inc e
        add #>_stretch_pixels
        ld h,a
        ld a,b
        add #<_stretch_pixels
        ld l,a
        jr nc,49444$
        inc h
49444$:
        ld a,(de)
        inc e
        and (hl)
        ret
    __endasm;
}
/* Repeated vertical texels can populate several consecutive LCD rows. */
static void repeat_row(uint8_t *tile,uint16_t span) NAKED {
    tile; span;
    __asm
        ld hl,#0xafc0
49450$:
        push bc
        push de
        ld a,(hl+)
        ld b,(hl)
        inc hl
49451$:
        ld (de),a
        inc de
        push af
        ld a,b
        ld (de),a
        pop af
        inc de
        dec c
        jr nz,49451$
        pop de
        ld a,e
        add #16
        ld e,a
        jr nc,49452$
        inc d
49452$:
        pop bc
        dec b
        jr nz,49450$
        ret
    __endasm;
}

/* The CGB stores eight pixels in two bytes. A palette conversion is two
   Boolean functions of those bytes. Install the two three-instruction
   functions once per tile, then apply them to eight pixels at a time.
   SRAM 3 is already mapped throughout the software composition pass. */
#define BACK_PIXELS ((uint8_t *)0xb2d0u)
#define MASK_ROWS   ((uint8_t *)0xb2f0u)
#define REMAP_CODE  ((uint8_t *)0xbfb0u)
extern const uint8_t remap_low, remap_high, remap_end;
static void remap_kernel(void) NAKED {
    __asm
        ld l,#8
_remap_row:
        ld a,(de)
        ld b,a
        inc de
        ld a,(de)
        ld c,a
        dec de
_remap_low::
        nop
        nop
        nop
        ld (de),a
        inc de
_remap_high::
        nop
        nop
        nop
        ld (de),a
        inc de
        dec l
        jr nz,_remap_row
        ret
_remap_end::
    __endasm;
}
static void remap_pixels(uint8_t *pixels, uint16_t code) NAKED {
    pixels; code;
    __asm
        push de
        ld b,#2
        ld de,#(0xbfb0+_remap_low-_remap_kernel)
47601$:
        ; Gather bits 0,2,4,6 of the palette code into a truth-table index.
        ld a,c
        and #0x55
        ld l,a
        rrca
        or l
        and #0x33
        ld l,a
        rrca
        rrca
        or l
        and #15
        ld l,a
        add a
        add l
        ld hl,#47602$
        add l
        ld l,a
        jr nc,47603$
        inc h
47603$:
        .rept 2
            ld a,(hl+)
            ld (de),a
            inc de
        .endm
        ld a,(hl)
        ld (de),a
        ld de,#(0xbfb0+_remap_high-_remap_kernel)
        srl c
        dec b
        jr nz,47601$
        pop de
        jp 0xbfb0
47602$:
        ; Inputs B and C are the low and high bitplanes. Each row is
        ; three bytes so its truth table entry has a fixed address.
        .db 0xaf,0,0          ; zero
        .db 0x78,0xb1,0x2f    ; ~(B|C)
        .db 0x79,0x2f,0xa0    ; B & ~C
        .db 0x79,0x2f,0      ; ~C
        .db 0x78,0x2f,0xa1    ; ~B & C
        .db 0x78,0x2f,0      ; ~B
        .db 0x78,0xa9,0      ; B ^ C
        .db 0x78,0xa1,0x2f    ; ~(B&C)
        .db 0x78,0xa1,0      ; B & C
        .db 0x78,0xa9,0x2f    ; ~(B^C)
        .db 0x78,0,0         ; B
        .db 0x79,0x2f,0xb0    ; B | ~C
        .db 0x79,0,0         ; C
        .db 0x78,0x2f,0xb1    ; ~B | C
        .db 0x78,0xb1,0      ; B | C
        .db 0x3e,0xff,0      ; all ones
    __endasm;
}
static void merge_pixels(uint8_t *ink) NAKED {
    ink;
    __asm
        ld hl,#0xb2d0
        .irp mask,0xb2f0,0xb2f1,0xb2f2,0xb2f3,0xb2f4,0xb2f5,0xb2f6,0xb2f7
            ld a,(#mask)
            ld b,a
            .rept 2
                ld a,(de)
                xor (hl)
                and b
                xor (hl)
                inc hl
                ld (de),a
                inc de
            .endm
        .endm
        ret
    __endasm;
}
/* Capture coverage before either layer is remapped, including the original
   transparent mask on a tile where the palette maps ink to zero. */
static uint16_t tile_coverage(const uint8_t *ink) NAKED {
    ink;
    __asm
        ld h,d
        ld l,e
        ld bc,#0x00ff
        ld de,#0
        .irp mask,0xb2f0,0xb2f1,0xb2f2,0xb2f3,0xb2f4,0xb2f5,0xb2f6,0xb2f7
            ld a,(hl+)
            and (hl)
            or e
            ld e,a
            ld a,(hl)
            or d
            ld d,a
            dec hl
            ld a,(hl+)
            or (hl)
            inc hl
            ld (#mask),a
            and c
            ld c,a
            ld a,(#mask)
            or b
            ld b,a
        .endm
        ld a,d
        ld (#0xb2f8),a
        ld a,e
        ld (#0xb2f9),a
        ret
    __endasm;
}
/* DE is the tile-map cell, BC the aligned sixteen bytes of final ink. The
   palette is the single stack argument. This is the inner loop for every
   software sprite, including scenery, grilles with actors and clipped strips.
   B2D0..DB is the background blend scratch, dead once the tile is complete. */
static void publish_ink(uint16_t cell, const uint8_t *ink, uint8_t palette) NAKED {
    cell; ink; palette;
    __asm
        ld hl,#0xb2d0
        ld a,e
        ld (hl+),a
        ld a,d
        ld (hl+),a
        ld a,c
        ld (hl+),a
        ld (hl),b
        ld l,e
        ld a,d
        add #0xd0
        ld h,a
        ld a,(hl)
        ld (#0xb2d4),a              ; current pattern ID
        ld a,d
        add #0xb1
        ld h,a
        ld a,(hl)
        or a
        jr z,48301$
        ld a,(#0xb2d4)
        ld l,a
        ld h,#0xba                  ; USERS[id]
        ld a,(hl)
        or a
        jr z,48301$
        cp #255
        jr z,48301$
        dec (hl)
        jr nz,48301$
        ld h,#0xa6                  ; reclaimable only if this page owns it
        ld a,(hl)
        jr 48302$
48301$:
        xor a
48302$:
        ld (#0xb2d5),a
        ld h,b
        ld l,c
        ld a,(hl)
        .rept 5
        inc l
        inc l
        inc l
        xor (hl)
        .endm
        and #31
        ld (#0xb2d6),a
        ld e,a
        ld d,#0
        ld l,a
        ld h,#0xb8
        set 6,l
        set 5,l                     ; VALID[hash]
        ld a,(hl)
        or a
        jr z,48305$
        ld h,d
        ld l,e
        .rept 4
        add hl,hl
        .endm
        ld a,h
        add #0xb4
        ld h,a
        push bc
        ld e,#16
48303$:
        ld a,(bc)
        cp (hl)
        jr nz,48304$
        inc c
        inc hl
        dec e
        jr nz,48303$
        pop bc
        ld a,(#0xb2d6)
        ld l,a
        ld h,#0xb8
        set 6,l
        ld a,(hl)
        jp 48311$
48304$:
        pop bc
48305$:
        ld h,b
        ld l,c
        ld a,(hl+)
        ld d,a
        inc a
        cp #2                       ; only 0 and FF are constant bitplanes
        jr nc,48307$
        ld a,(hl+)
        ld e,a
        inc a
        cp #2
        jr nc,48307$
        ld b,#7
48306$:
        ld a,(hl+)
        cp d
        jr nz,48307$
        ld a,(hl+)
        cp e
        jr nz,48307$
        dec b
        jr nz,48306$
        ld a,e
        and #1
        add a
        srl d
        adc #0
        ld hl,#_solid_ids
        add l
        ld l,a
        jr nc,48316$
        inc h
48316$:
        ld a,(hl)
        jr 48310$
48307$:
        ld a,(#0xb2d5)
        or a
        jr z,48308$
        ld a,(#0xb2d4)
        ld c,a
        ld l,a
        ld h,#0xb9
        ld l,(hl)                   ; previous hash can still point at this ID
        ld h,#0xb8
        set 6,l
        ld a,(hl)
        cp c
        jr nz,48317$
        set 5,l
        ld (hl),#0
48317$:
        ld a,c
        jr 48309$
48308$:
        call _allocate_tile
        ld a,b
        or a
        jr z,48318$
        ld hl,#0xb2d2
        ld a,(hl+)
        add #8
        ld h,(hl)
        ld l,a
        ld a,(hl+)
        rrca
        rrca
        rrca
        and #1
        ld d,a
        ld a,(hl)
        rrca
        rrca
        and #2
        or d
        ld hl,#_solid_ids
        add l
        ld l,a
        jr nc,48319$
        inc h
48319$:
        ld a,(hl)
        jr 48312$                  ; saturation uses an immutable solid
48318$:
        ld a,c
48309$:
        push af
        ld hl,#0xb2d2
        ld e,(hl)
        inc l
        ld d,(hl)
        call _write_tile
        pop af
        ld l,a
        ld h,#0xb9
        ld b,a
        ld a,(#0xb2d6)
        ld (hl),a
        ld a,b
48310$:
        ld b,a                      ; publish cache record for the final ink
        ld a,(#0xb2d6)
        ld l,a
        ld h,#0xb8
        set 6,l
        ld (hl),b
        set 5,l
        ld (hl),#1
        ld h,#0
        ld l,a
        .rept 4
        add hl,hl
        .endm
        ld a,h
        add #0xb4
        ld h,a
        ld a,(#0xb2d2)
        ld e,a
        ld a,(#0xb2d3)
        ld d,a
        .rept 16
        ld a,(de)
        inc e
        ld (hl+),a
        .endm
        ld a,b
48311$:
        ld l,a
        ld h,#0xba
        inc (hl)
        jr nz,48312$
        dec (hl)                    ; 255 owners is pinned
48312$:
        ld b,a
        ld hl,#0xb2d0
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ld l,e
        ld a,d
        add #0xb1
        ld h,a
        set 0,(hl)
        ld a,d
        add #0xd0
        ld h,a
        ld (hl),b
        inc h
        inc h
        pop de                      ; consume palette and return in place
        dec sp
        pop bc                      ; C is saved PC high, B is the palette
        ld (hl),b
        push de
        ret
    __endasm;
}

void load_plane_tile(uint16_t cell) BANKED {
    background_tile(PERF_TILES[cell],PERF_ATTR[cell],DMA_TILE);
}
void publish_plane_tile(uint16_t cell) BANKED {
    if (!publish_plane_pool(cell)) publish_ink(cell,DMA_TILE,*(uint8_t *)0xa9c4u);
}

static void composite(uint16_t cell, uint8_t *ink, uint8_t shade, uint8_t soldier, uint8_t behind_grille) {
    uint8_t *pixels = BACK_PIXELS;
    uint8_t id = PERF_TILES[cell], attr = PERF_ATTR[cell];
    uint16_t coverage = tile_coverage(ink);
    if (!(coverage >> 8))
        return;
    uint8_t palette = map_palette(shade);
    /* The HUD portrait ramp also carries a shadow, skin and a face highlight
       when the scene already needs the spare BG palette for another actor. */
    if (soldier && palette != 6)
        palette = 7;
    if ((uint8_t)coverage != 255) {
        background_tile(id, attr, pixels);
        uint8_t source = attr & 7, keep_back = 0, code;
        uint16_t row = (uint16_t)G.light << 6;
        uint8_t shared_back = 0;
        if (view_mode && soldier && palette != source) {
            /* When this plane shares color zero with the sprite, the tile
               can reproduce both the wall and all three soldier inks. */
            if (palette == 6 && G.sprite_back_next >> 2 == source) {
                uint8_t back = G.sprite_back_next & 3;
                uint8_t matches = 0;
                for (uint8_t y = 2; y < 16; y += 4) {
                    uint8_t sample = ((pixels[y] >> 4) & 1) | ((pixels[y+1] >> 3) & 2);
                    matches += sample == back;
                }
                shared_back = matches >= 3;
            }
        }
        if (palette != source && !shared_back) {
            static const uint8_t bits[] = {0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4};
            uint8_t covered = 0;
            for (uint8_t i = 2; i < 16; i += 4) {
                uint8_t m = MASK_ROWS[i >> 1];
                covered += bits[m >> 4] + bits[m & 15];
            }
            /* A forehead or the muzzle flash can be the only bright pixels in
               a tile. Mapping those to a dark floor palette erases the face. */
            keep_back = covered < 16 && !(soldier && *(uint8_t *)0xb2f9) &&
                        !(shade == 3 && palette == 6 && *(uint8_t *)0xb2f8);
        }
        if (keep_back || behind_grille) {
            code = source==PLANE_PALETTE_SLOT ? PLANE_OBJ_TO_SLOT[shade] :
                source == 6 && G.palette_next != 255 ? 0xe4 : obj_to_bg[row + shade * 8 + source];
            palette = source;
        } else if (source == palette)
            code = 0xe4;
        else if (source==PLANE_PALETTE_SLOT)
            code=PLANE_SLOT_TO_BG[palette];
        else if (palette == 6 && G.palette_next != 255) {
            code = bg_to_obj[row + source * 8 + G.palette_next];
            if (shared_back)
                code &= ~(3u << (2 * (G.sprite_back_next & 3)));
        }
        else if (source == 6 && G.palette_next != 255)
            code = obj_to_bg[row + G.palette_next * 8 + palette];
        else
            code = door_shades[row + source * 8 + palette];
        if (code != 0xe4 && (code || keep_back))
            remap_pixels(keep_back ? ink : pixels, code);
        if (code || keep_back) merge_pixels(ink);
    }
    publish_ink(cell, ink, palette);
}
static void unpack_row(const uint8_t *packed, uint8_t bytes) NAKED {
    packed;
    bytes;
    // clang-format off
    __asm
        ld h,#0xb3
        ld l,#0
        ld b,a
47560$:
        ld a,(de)
        inc de
        .rept 4
            rlca
            rlca
            ld c,a
            and #3
            ld (hl+),a
            ld a,c
        .endm
        dec b
        jr nz,47560$
        ret
    __endasm;
    // clang-format on
}
/* Converted OAM strips already have their final pixel size. Merge their
   two adjacent bitplanes directly, including a partial four-pixel wall lane. */
#define NATIVE_PIXELS ((uint8_t *)0xaae0)
#define NATIVE_PALS ((uint8_t *)0xb000)
typedef struct {
    const uint8_t *left;
    uint8_t *out;
    uint8_t stride, shift, count;
} ShiftRow;
#define SHIFT (*(ShiftRow *)0xb2e0)
static void native_row(void) NAKED {
    // clang-format off
    __asm
        ld hl,#0xb2e0
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ; The right strip is exactly one source-column stride after the left.
        ld a,(#0xb2e4)
        add c
        ld e,a
        ld a,#0
        adc b
        ld d,a
        push de
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        push de
        inc hl
        ld a,(hl+)
        add a
        ld e,a
        ld d,#0
        ld a,(hl)
        ld hl,#47570$
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        push de
        ret
47570$:
        .dw 47571$,47572$,47573$,47574$,47575$,47576$,47577$,47578$
47571$:
        pop de
47579$:
        ld d,a
        ld a,(bc)
        inc bc
        ld (hl+),a
        ld a,d
        dec a
        jr nz,47579$
        ret
        .macro shift_loop name,loop,count,mask1,mask2
name:
        pop de
loop:
        push af
        ld a,(bc)
        inc bc
        .rept count
            rlca
        .endm
        and #mask1
        ld (hl),a
        ld a,(de)
        inc de
        .rept count
            rlca
        .endm
        and #mask2
        or (hl)
        ld (hl+),a
        pop af
        dec a
        jr nz,loop
        ret
        .endm
        shift_loop 47572$,47581$,1,254,1
        shift_loop 47573$,47582$,2,252,3
        shift_loop 47574$,47583$,3,248,7
        shift_loop 47575$,47584$,4,240,15
        shift_loop 47576$,47585$,5,224,31
        shift_loop 47577$,47586$,6,192,63
        shift_loop 47578$,47587$,7,128,127
    __endasm;
    // clang-format on
}


/* The same four depth samples mask both the hardware fallback and scaled
   sprites. A nearer actor and the foreground weapon retain their pixels. */
/* The relocation pass is complete. Its two pages can hold the seven packed
   coverage bytes of each screen lane at this actor's depth. */
static void prepare_actor_mask(uint8_t x0,uint8_t x1,uint16_t depth) {
    uint8_t previous=SVBK_REG;
    SVBK_REG=6;
    const MaskLane *lane=mask_lane(x0>>2);
    for (uint8_t x=x0>>2;x<=((x1-1)>>2);++x,++lane) {
        const MaskLayer *p=lane->layers;
        uint8_t *out=((x&1) ? ALIAS : OLD)+(x>>1)*8;
        uint8_t a=p[0].z && p[0].z+2<depth, b=p[1].z && p[1].z+2<depth;
        if (a && b)
            for (uint8_t i=0;i<7;++i) out[i]=p[0].rows[i]|p[1].rows[i];
        else if (a || b) memcpy(out,p[b].rows,7);
        else memset(out,0,7);
    }
    SVBK_REG=previous;
}
static uint8_t mask_actor(uint16_t cell,uint8_t *ink) {
    if (!(PAINTED[cell]&2)) return 0;
    uint8_t index=(cell&31)*8+(cell>>6);
    uint8_t left=OLD[index],right=ALIAS[index];
    if (cell&32) { left>>=4; right>>=4; }
    for (uint8_t half=0;half<2;++half,ink+=8,left>>=2,right>>=2) {
        uint8_t keep=((left&3) ? 0 : 240) | ((right&3) ? 0 : 15);
        if (keep!=255) {
            for (uint8_t i=0;i<8;++i) ink[i]&=keep;
        }
    }
    return ((OLD[index]|ALIAS[index]) & (cell&32 ? 240 : 15))!=0;
}

/* The largest native sprite staging area ends before AF00. Cache each
   distinct four-quadrant grille tile once per frame. */
#define GRILLE_IDS ((uint8_t *)0xaf00u)

/* Fully open cells retain the world behind the bars. A mixed tile uses
   the existing background palette and its shadow ink for the small holes.
   This keeps a midtone bar visible against a wall of the same brightness. */
static void new_grille_tile(uint16_t cell, uint8_t code) {
    uint8_t holes=~(code | (code>>1)) & 0x55;
    uint8_t palette=holes ? PERF_ATTR[cell]&7 : 0;
    uint16_t target=GRILLE_IDS[code];
    if (target==255) {
        uint8_t first=code&3;
        if (code==first*0x55u) target=solid_ids[first];
        else {
            target=allocate_tile();
            if (target<256) {
                static const uint8_t nibble_plane[]={0,240,15,255};
                for (uint8_t half=0;half<2;++half) {
                    uint8_t quad=half ? code>>4 : code;
                    uint8_t lo=nibble_plane[(quad&1)|((quad>>1)&2)];
                    uint8_t hi=nibble_plane[((quad>>1)&1)|((quad>>2)&2)];
                    uint8_t *tile=DMA_TILE+8*half;
                    for (uint8_t row=0;row<4;++row) { *tile++=lo; *tile++=hi; }
                }
                write_tile(target,DMA_TILE);
            } else target=solid_ids[first];
        }
        GRILLE_IDS[code]=target;
    }
    /* Shared grille IDs stay immutable until this frame has been published. */
    USERS[target]=255;
    PERF_TILES[cell]=target; PERF_ATTR[cell]=palette; PAINTED[cell]=3;
}

/* The same grille pattern is common across a whole column. The cached
   path writes the two tile-map bytes and its ownership directly. */
static void grille_tile(uint16_t cell,uint8_t code) NAKED {
    cell; code;
    __asm
        ld l,a
        ld h,#0xaf
        ld b,(hl)
        inc b
        jp z,_new_grille_tile
        dec b
        ld c,a
        rrca
        or c
        cpl
        and #0x55
        ld l,e
        ld h,d
        set 4,h
        set 6,h
        set 7,h
        ld (hl),b
        set 1,h
        jr z,49480$
        ld a,(hl)
        and #7
49480$:
        ld (hl),a
        ld a,d
        add #0xb1
        ld h,a
        ld (hl),#3
        ld l,b
        ld h,#0xba
        ld (hl),#255
        ret
    __endasm;
}

static void paint_masks(void) {
    uint8_t previous=SVBK_REG;
    memset(GRILLE_IDS,255,256);
    for (uint8_t col=0; col<20; ++col) {
        SVBK_REG=6;
        const MaskLane *left=mask_lane(col*2), *right=left+1;
        if (!(left->layers[0].z | right->layers[0].z)) continue;
        uint8_t inks[2][7];
        for (uint8_t x=0;x<2;++x) {
            const MaskLayer *a=(left+x)->layers, *b=a+1;
            if (b->z && (!a->z || b->z<a->z)) { const MaskLayer *t=a; a=b; b=t; }
            memcpy(inks[x],a->rows,7);
            if (b->z) for (uint8_t i=0;i<7;++i) {
                uint8_t holes=~(inks[x][i] | (inks[x][i]>>1)) & 85;
                inks[x][i] |= b->rows[i] & (holes | (holes<<1));
            }
        }
        SVBK_REG=previous;
        for (uint8_t row=0;row<14;++row) {
            uint8_t l=inks[0][row>>1], r=inks[1][row>>1];
            if (row&1) { l>>=4; r>>=4; }
            uint8_t code=(l&3) | ((r&3)<<2) | ((l&12)<<2) | ((r&12)<<4);
            if (code) grille_tile((uint16_t)row*32+col,code);
        }
    }
    SVBK_REG=previous;
}

/* Keep the original patch origin when a riser hides only its lower rows. */
static void crop_floor(uint8_t *tile, uint8_t band, uint8_t cap) {
    if (cap >= band + 8) return;
    uint8_t keep = cap <= band ? 0 : (cap - band) * 2;
    memset(tile + keep, 0, 16 - keep);
}

/* Bounds live through one actor's raster pass. SRAM3 BFD0..BFEF is the
   palette manager, BFF0..BFFF is this descriptor.
   Native/raw staging, palette remapping, and PCM never use it. A
   dispatcher C frame must not retain raw raster locals across composition. */
static __at (0xbff0) uint16_t actor_width;
static __at (0xbff2) uint16_t actor_height;
static __at (0xbff4) int16_t actor_left;
static __at (0xbff6) int16_t actor_top;
static __at (0xbff8) uint8_t actor_x0;
static __at (0xbff9) uint8_t actor_x1;
static __at (0xbffa) uint8_t actor_y0;
static __at (0xbffb) uint8_t actor_y1;
static __at (0xbffc) int16_t actor_right;
static __at (0xbffe) int16_t actor_bottom;
/* The culling-only right/bottom values are dead when either raster starts.
   Native strips reuse those four bytes; raw pictures retain their bounds. */
static __at (0xbffc) uint8_t native_n;
static __at (0xbffd) uint8_t native_stride;
static __at (0xbffe) uint8_t native_lo;
static __at (0xbfff) uint8_t native_hi;
static void paint_native(const Billboard *p) {
    native_n = p->cols * p->rows;
    native_stride = p->rows * 32;
    native_lo = actor_x0 >> 3;
    native_hi = (actor_x1 - 1) >> 3;
    copy_rom(&p->image, 2, NATIVE_PALS, native_n);
    memset(NATIVE_PIXELS, 0, native_stride);
    copy_rom(&p->image, 2 + native_n, NATIVE_PIXELS + native_stride, (uint16_t)native_n * 32);
    memset(NATIVE_PIXELS + native_stride + (uint16_t)native_n * 32, 0, native_stride);
    if (p->hardware[0] | p->hardware[1] | p->hardware[2]) {
        uint8_t *strip = NATIVE_PIXELS + native_stride;
        for (uint8_t i = 0; i < native_n; ++i, strip += 32)
            if (p->hardware[i >> 3] & (1u << (i & 7))) memset(strip, 0, 32);
    }
    SHIFT.stride = native_stride;
    SHIFT.shift = (uint8_t)(-actor_left) & 7;
    for (uint8_t tx = native_lo; tx <= native_hi; ++tx) {
        uint16_t z = p->depth - 2;
        if (p->clipped) YS[tx] = floor_clip_row(tx,p->depth);
        XS[tx] = (G.depth[2 * tx] >= z ? 240 : 0) | (G.depth[2 * tx + 1] >= z ? 15 : 0);
    }
    for (uint8_t band = actor_y0 & 248; band < actor_y1; band += 8) {
        poll_controls();
        uint8_t start = band < actor_y0 ? actor_y0 : band, end = band + 8 < actor_y1 ? band + 8 : actor_y1;
        uint8_t sy = start - actor_top, middle_row = (sy + (end - start) / 2) >> 4;
        SHIFT.count = (end - start) * 2;
        for (uint8_t tx = native_lo; tx <= native_hi; ++tx) {
            if (!XS[tx] || (p->clipped && band >= YS[tx]))
                continue;
            int16_t sx = tx * 8 - actor_left;
            uint8_t pair = (sx >> 3) + 1;
            uint8_t *tile = COLORS + 16u * tx;
            SHIFT.left = NATIVE_PIXELS + (uint16_t)pair * native_stride + sy * 2u;
            SHIFT.out = tile + 2 * (start - band);
            if (SHIFT.count < 16)
                memset(tile, 0, 16);
            native_row();
            if (XS[tx] != 255)
                for (uint8_t i = 0; i < 16; ++i)
                    tile[i] &= XS[tx];
            if (p->clipped) crop_floor(tile, band, YS[tx]);
            int16_t center = (sx + 4) >> 3;
            uint8_t col = center < 0 ? 0 : center >= p->cols ? p->cols - 1 : center;
            uint8_t shade = NATIVE_PALS[col * p->rows + middle_row];
            if (shade >= 8) {
                if (col && NATIVE_PALS[(col - 1) * p->rows + middle_row] < 8)
                    --col;
                else if (col + 1 < p->cols)
                    ++col;
                shade = NATIVE_PALS[col * p->rows + middle_row];
                if (shade >= 8)
                    shade = p->palette;
            }
            uint8_t covered=MASK_ACTIVE && mask_actor((uint16_t)band*4+tx,tile);
            composite((uint16_t)band * 4 + tx, tile, shade, p->palette == 1 || p->palette == 6, covered);
        }
    }
}
static void paint_raw(const Billboard *p) {
    memset(XS, 255, 160);
    ROW[255] = 0;
    axis(XS, actor_left, actor_width, p->source_width, actor_x0, actor_x1);
    axis(YS, actor_top, actor_height, p->source_height, actor_y0, actor_y1);
    for (uint8_t x = actor_x0; x < actor_x1; ++x)
        if (G.depth[x >> 2] < p->depth - 2)
            XS[x] = 255;
    uint8_t lo = actor_x0 >> 3, groups = ((actor_x1 - 1) >> 3) - lo + 1;
    uint8_t *caps=NATIVE_PIXELS+64; /* Raw and native staging are mutually exclusive. */
    if (p->clipped)
        for (uint8_t tx = lo; tx < lo + groups; ++tx) caps[tx] = floor_clip_row(tx,p->depth);
    uint8_t stride = (p->source_width + 3) >> 2;
    uint8_t magnified=actor_width>=p->source_width, prior=255;
    if (magnified) row_groups(lo,groups);
    for (uint8_t band = actor_y0 & 248; band < actor_y1; band += 8) {
        poll_controls();
        uint8_t end = band + 8 < actor_y1 ? band + 8 : actor_y1;
        memset(COLORS + lo * 16, 0, (uint16_t)groups * 16);
        for (uint8_t y = band < actor_y0 ? actor_y0 : band; y < end;) {
            uint8_t sy=YS[y];
            if (prior!=sy) {
                copy_rom(&p->image,(uint16_t)sy*stride,NATIVE_PIXELS,stride);
                if (magnified) {
                    window_row(NATIVE_PIXELS,stride);
                    stretch_row(groups);
                } else unpack_row(NATIVE_PIXELS,stride);
                prior=sy;
            }
            uint8_t *dest=COLORS+(uint16_t)lo*16+2*(y&7);
            if (magnified) {
                uint8_t next=y+1;
                while (next<end && YS[next]==sy) ++next;
                repeat_row(dest,((uint16_t)groups<<8)|(next-y));
                y=next;
            } else {
                pack_row(XS+lo*8,dest,groups);
                ++y;
            }
        }
        for (uint8_t tx = lo; tx < lo + groups; ++tx) {
            uint8_t *ink=COLORS+(uint16_t)tx*16;
            if (p->clipped) {
                if (band >= caps[tx]) continue;
                crop_floor(ink,band,caps[tx]);
            }
            uint8_t covered=MASK_ACTIVE && mask_actor((uint16_t)band*4+tx,ink);
            composite((uint16_t)band*4+tx,ink,p->palette,0,covered);
        }
    }
}
static void paint(const Billboard *p) {
    CLIP_SUPPORT = p->support;
    actor_width = p->raw ? p->width : p->cols * 8;
    actor_height = p->raw ? p->height : p->rows * 16;
    actor_left = p->x - (int16_t)(actor_width / 2);
    actor_top = p->foot - (int16_t)actor_height;
    actor_right = actor_left + actor_width;
    actor_bottom = p->foot;
    if (actor_right <= 0 || actor_left >= 160 || actor_bottom <= 0 || actor_top >= 112)
        return;
    actor_x0 = actor_left < 0 ? 0 : actor_left;
    actor_x1 = actor_right > 160 ? 160 : actor_right;
    actor_y0 = actor_top < 0 ? 0 : actor_top;
    actor_y1 = actor_bottom > 112 ? 112 : actor_bottom;
    if (MASK_ACTIVE) prepare_actor_mask(actor_x0&248,(actor_x1+7u)&248,p->depth);
    if (p->raw) paint_raw(p);
    else paint_native(p);
}

void reset_billboard_tiles(void) BANKED {
    G.footing_block=65535;
    SWITCH_RAM(3);
    VISIBLE_LIMIT=QUEUED_LIMIT=ALLOCATED_LIMIT=0;
    memcpy(REMAP_CODE, remap_kernel, (uint16_t)&remap_end - (uint16_t)remap_kernel);
    SWITCH_RAM(0);
    SVBK_REG = 7;
    memset(OWN, 0, 512);
    SVBK_REG = 5;
    G.front_buffer = G.sprite_bg = G.bg_pending = 0;
    reset_plane_palettes();
    G.palette_live = G.palette_next = 255;
    G.sprite_back_live = G.sprite_back_next = 255;
}

/* Banked bridges let the rare partial-face pass use the same atlas and
   ownership protocol without enlarging this nearly full sprite bank. */
void read_flat_background(uint16_t id_attr) BANKED {
    background_tile((uint8_t)id_attr,id_attr>>8,DMA_TILE);
}
void remap_flat_pixels(uint8_t *pixels, uint16_t code) BANKED {
    remap_pixels(pixels,code);
}
void publish_flat_face(uint16_t cell, uint8_t palette) BANKED {
    publish_ink(cell,DMA_TILE,palette);
}

void paint_billboards(Billboard *pictures, uint8_t count) BANKED {
    /* The descriptors and raster scratch share SRAM 3 across WRAM switches. */
    uint8_t painted = count != 0;
    SWITCH_RAM(3);
    choose_billboard_palette(pictures, count);
    prepare_tiles();
    PLANE_POOL_USED=STATIC_PLANE_USED=PLANE_POOL_READY=0;
    SVBK_REG=G.performance_buffer;
    PLANE_POOL_RESERVED=DETAIL_COUNT;
    prepare_plane_palette(pictures,count);
    paint_plane_contours();
    paint_feature_ceilings();
    paint_flat_faces();
    uint8_t planes_painted=PLANE_POOL_USED || STATIC_PLANE_USED;
    cache_plane_background(!PLANE_POOL_USED && !ALLOCATED_LIMIT);
    if (MASK_ACTIVE) paint_masks();
    while (count)
        paint(&pictures[--count]);
    SVBK_REG = 7;
    uint16_t updated=ALLOCATED_LIMIT;
    uint16_t used=updated>QUEUED_LIMIT ? updated : QUEUED_LIMIT;
    if (used) memcpy(NEXT,NEW,used);
    QUEUED_LIMIT=updated;
    G.sprite_bg=painted || updated || planes_painted;
    G.bg_pending = 1;
    SWITCH_RAM(0);
    VBK_REG = 0;
    SVBK_REG = 5;
}
void retire_billboard_tiles(void) BANKED {
    uint8_t tile[16];
    SWITCH_RAM(3);
    SVBK_REG = 7;
    uint16_t previous=VISIBLE_LIMIT, queued=QUEUED_LIMIT;
    for (uint16_t i = 0; i < previous; ++i)
        if (OWN[i] && !NEXT[i]) {
            read_atlas_tile(i, tile);
            write_tile(i, tile);
            if (!(i & 7))
                poll_controls();
        }
    uint16_t used=previous>queued ? previous : queued;
    if (used) memcpy(OWN,NEXT,used);
    VISIBLE_LIMIT=queued;
    G.bg_pending = 0;
    SWITCH_RAM(0);
    SVBK_REG = 5;
}
