#pragma bank 255
#include "doom.h"
#include "source_render.h"
#include "source_projection.inc"

uint8_t correct_plane_crossing(uint16_t sectors,uint8_t guess) BANKED;
void project_far_wall(void) BANKED;
static uint8_t query_geometry_crossing(uint16_t sectors,uint8_t guess) {
    return correct_plane_crossing(sectors,guess);
}
static void project_geometry_far_wall(void) { project_far_wall(); }

#include "geometry_tables.inc"
extern const uint8_t perf_row[];
#define BANDS ((uint8_t *)0xd530u) /* 28 half-tile scanlines in the back buffer */
enum { CEILING, FLOOR, FLOOR_NEAR, WALL_DARK, WALL_MID, WALL_LIGHT, RISER, SOFFIT };

/* The native scene owns VBlank in the geometry view. A completed map is a
   one-byte mailbox. DMA runs only at the start of VBlank, even if the main
   thread is in the middle of a ray with a different ROM or WRAM bank. */
extern void VBL_isr(void) NONBANKED;
extern void _standard_VBL_handler(void) NONBANKED;
typedef char DisplayOffsets[(offsetof(Game,pg)==0xa7 && offsetof(Game,front_buffer)==0x1db &&
                            offsetof(Game,pending_buffer)==0x18a) ? 1 : -1];
static void geometry_vblank(void) NONBANKED NAKED {
    __asm
        ld hl,#0xc2fd
        inc (hl)
        ld hl,#0xc28a
        ld a,(hl)
        or a
        ret z
        ld (hl),#0
        ld b,a
        ldh a,(#0x70)
        ld c,a
        ld a,b
        ldh (#0x70),a
        call 0xd2c0
        ld a,c
        ldh (#0x70),a
        ret
    __endasm;
}

/* In geometry mode both back buffers leave the attribute map unused.
   Install the bank-independent transfer at the same address in each. */
extern const uint8_t geometry_transfer_end;
static void geometry_transfer(void) NAKED {
    __asm
        ld (#0xc2db),a
        ld hl,#0xc1a7
        ld a,#1
        xor (hl)
        ld (hl),a
        ld b,#0x85
        ld a,#0x18
        jr z,50120$
        ld b,#0x8d
        ld a,#0x1c
50120$:
        ldh (#0x53),a
        ld a,#0xd0
        ldh (#0x51),a
        ldh a,(#0x4f)
        ld d,a
        xor a
        ldh (#0x4f),a
        ldh (#0x52),a
        ldh (#0x54),a
        ld a,#27
        ldh (#0x55),a
        ld a,b
        ldh (#0x40),a
        ld a,d
        ldh (#0x4f),a
        ret
_geometry_transfer_end::
    __endasm;
}

static const uint8_t ink[8][2] = {
        {1,1},{0,1},{1,2},{1,2},{2,2},{2,3},{3,3},{0,0}
    };
/* Signed BG tile IDs above 127 map below 9000, as on the LCD. */
static void make_tile(uint8_t id,uint8_t above,uint8_t below,uint8_t cut) {
    uint8_t *dst=(uint8_t *)(0x9000u+(int16_t)(int8_t)id*16);
    for (uint8_t row=0;row<8;++row) {
        const uint8_t *color=ink[row<cut ? above : below];
        uint8_t phase=(row&1) ? 0x22 : 0x88;
        *dst++=((color[0]&1) ? (uint8_t)~phase : 0) | ((color[1]&1) ? phase : 0);
        *dst++=((color[0]&2) ? (uint8_t)~phase : 0) | ((color[1]&2) ? phase : 0);
    }
}
void geometry_tiles(void) BANKED {
    /* A tile combines two four-pixel bands. The prebuilt transitions also
       cover short risers and ledges, without generating tiles during play. */
    static const uint16_t palette[4] = {
        RGB(4,5,6), RGB(9,12,14), RGB(18,21,20), RGB(28,29,25)
    };
    if (!geometry_only) {
        /* Bank 1 patterns 64..127 are above the HUD portrait at 32..47.
           Bank 0 stays available for the near-actor compositor. */
        VBK_REG=1;
        for (uint8_t t=0;t<64;++t) make_tile(t+64,t>>3,t&7,4);
        VBK_REG=0;
        set_bkg_palette(2,1,palette);
        return;
    }
    VBK_REG=0;
    for (uint8_t t=0;t<64;++t) make_tile(t,t>>3,t&7,4);
    for (uint8_t shade=WALL_DARK;shade<=WALL_LIGHT;++shade) {
        for (uint8_t y=0;y<8;++y) {
            uint8_t t=64+(shade-WALL_DARK)*8+y;
            make_tile(t,CEILING,shade,y);
            make_tile(t+24,shade,FLOOR,y);
            make_tile(t+48,shade,FLOOR_NEAR,y);
            make_tile(t+72,shade,SOFFIT,y); /* darkest distant floor */
            make_tile(t+96,shade,CEILING,y); /* solid floor midtone */
        }
    }
    /* With actors disabled their spill cache is available for three pages
       of opaque spans. Each entry covers one half of a complete column. */
    SWITCH_RAM(3);
    for (uint8_t shade=WALL_DARK;shade<=WALL_LIGHT;++shade) {
        uint8_t *table=(uint8_t *)0xbb00+((uint16_t)(shade-WALL_DARK)<<8);
        for (uint8_t cut=0;cut<=14;++cut) {
            for (uint8_t row=0;row<7;++row) {
                uint8_t a=2*row,b=a+1;
                table[8*cut+row]=((a<cut ? CEILING : shade)<<3)|(b<cut ? CEILING : shade);
                uint8_t lo=geometry_floor_bands[32*32+14+a];
                uint8_t hi=geometry_floor_bands[32*32+14+b];
                table[128+8*cut+row]=((a<cut ? shade : lo)<<3)|(b<cut ? shade : hi);
            }
        }
    }
    SWITCH_RAM(0);
    /* Initialize both full-width maps before enabling their VBlank transfer. */
    VBK_REG=0;
    memset((void *)0x9800,63,14*32);
    memset((void *)0x9c00,63,14*32);
    for (uint8_t bank=2;bank<=3;++bank) {
        SVBK_REG=bank;
        memset(PERF_TILES,63,14*32);
        memcpy((void *)0xd2c0,geometry_transfer,(uint16_t)&geometry_transfer_end-(uint16_t)geometry_transfer);
    }
    VBK_REG=1;
    memset((void *)0x9800,2,14*32);
    memset((void *)0x9c00,2,14*32);
    VBK_REG=0;
    set_bkg_palette(2,1,palette);
    __critical {
        remove_VBL(VBL_isr);
        remove_VBL(_standard_VBL_handler);
        remove_VBL(geometry_vblank);
        add_VBL(geometry_vblank);
        GEOMETRY_SEEN=GEOMETRY_REFRESH=0;
    }
}

/* DE holds the projected depth in E and the sector pointer page in D. */
static uint8_t band(uint8_t sector, uint16_t page_depth) NAKED {
    sector; page_depth;
    __asm
        ld l,a
        ld h,d
        ld a,(hl)
        inc h
        ld h,(hl)
        ld l,a
        ld a,l
        sub #<(_perf_row)
        ld l,a
        ld a,h
        sbc #>(_perf_row)
        ld h,a
        add hl,hl
        ld a,h
        add a
        add a
        add #<(_band_rows)
        ld l,a
        ld a,#>(_band_rows)
        adc #0
        ld h,a
        ld a,e
        sub (hl)
        inc hl
        jr nc,50660$
        ld a,(hl)
        jr 50662$
50660$:
        inc hl
        ld e,(hl)
        inc hl
        ld h,(hl)
        add e
        ld l,a
        jr nc,50661$
        inc h
50661$:
        ld a,(hl)
50662$:
        ld (#0xd269),a
        add #2
        rrca
        rrca
        and #31
        ret
    __endasm;
}

/* DE points to14 threshold words; BC is the unsigned world depth.
   Only AFE8 is scratch. The row pointer remains on the native stack while
   registers D/E carry the binary search bounds. The return in A is0..14. */
static uint8_t source_band_positive(const int16_t *row,uint16_t depth) NAKED {
    row; depth;
    __asm
        ld h,d
        ld l,e
        push hl
        ld d,#0
        ld e,#14
52800$:
        ld a,d
        add e
        srl a
        ld (#0xafe8),a
        add a
        pop hl
        push hl
        add l
        ld l,a
        jr nc,52801$
        inc h
52801$:
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,l
        sub c
        ld a,h
        sbc b
        ld a,(#0xafe8)
        jr c,52802$
        inc a
        ld d,a
        jr 52803$
52802$:
        ld e,a
52803$:
        ld a,d
        cp e
        jr c,52800$
        pop hl
        ret
    __endasm;
}

/* DE points to14 threshold words; BC is the unsigned world depth.
   Only AFE8 is scratch. The row pointer remains on the native stack while
   registers D/E carry the binary search bounds. The return in A is0..14. */
static uint8_t source_band_negative(const int16_t *row,uint16_t depth) NAKED {
    row; depth;
    __asm
        ld h,d
        ld l,e
        push hl
        ld d,#0
        ld e,#14
52900$:
        ld a,d
        add e
        srl a
        ld (#0xafe8),a
        add a
        pop hl
        push hl
        add l
        ld l,a
        jr nc,52901$
        inc h
52901$:
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,c
        sub l
        ld a,b
        sbc h
        ld a,(#0xafe8)
        jr c,52902$
        inc a
        ld d,a
        jr 52903$
52902$:
        ld e,a
52903$:
        ld a,d
        cp e
        jr c,52900$
        pop hl
        ret
    __endasm;
}

/* Exact precompiled band boundaries for the source renderer's perpendicular
   world depth. A direct band lookup avoids four long products and divisions
   per portal crossing. bit15 selects the current live ceiling plane. */
uint8_t geometry_source_band(uint8_t sector,uint16_t depth_plane) BANKED {
    uint8_t ceiling=depth_plane>>15;
    uint16_t depth=depth_plane&32767u;
    int16_t height=ceiling ? SECT[sector].ceil : SECT[sector].floor;
    int16_t relative=height-G.view_floor;
    if (!depth) depth=1;
    if (relative>=-32 && relative<=31) {
        const int16_t *row=source_band_thresholds+(uint16_t)(relative+32)*14u;
        return relative<=5 ? 14u+source_band_positive(row,depth) : source_band_negative(row,depth);
    }
    int16_t delta=41-relative*8;
    int32_t scaled=(int32_t)delta*320;
    int32_t divisor=(int32_t)depth*3;
    int32_t offset=scaled>=0 ? (scaled+divisor/2)/divisor : -((-scaled+divisor/2)/divisor);
    int32_t pixel=56+offset;
    return pixel<0 ? 0 : pixel>112 ? 28 : ((uint8_t)pixel+2u)>>2;
}

/* Top and bottom occupy the low and high byte of cuts. One wall face
   costs fourteen ROM-independent tile copies, including both edge tiles. */
static void opaque_column(uint8_t shade,uint16_t cuts) NAKED {
    shade; cuts;
    __asm
        add #(0xbb-3)
        ld h,a
        ld a,#3
        ld (#0x4000),a
        ld a,e
        add a
        add a
        add a
        ld l,a
        ld a,d
        sub #14
        add a
        add a
        add a
        or #128
        ld c,a
        ldh a,(#0xffa8)
        ld e,a
        ld d,#0xd0
        .macro copy_rows count
        .rept count
        ld a,(hl+)
        ld (de),a
        ld a,e
        add #32
        ld e,a
        .endm
        .endm
        ; Each row is 32 bytes and every starting column is below 20.
        ; Only the transition from row 7 to row 8 crosses a WRAM page.
        copy_rows 7
        ld l,c
        copy_rows 1
        inc d
        copy_rows 6
        xor a
        ld (#0x4000),a
        ret
    __endasm;
}

static void pack_column(uint8_t col) NAKED {
    col;
    __asm
        ld e,a
        ld d,#0xd0
        ld hl,#0xd530
        .macro pack_rows count
        .rept count
        ld a,(hl+)
        add a
        add a
        add a
        or (hl)
        inc l
        ld (de),a
        ld a,e
        add #32
        ld e,a
        .endm
        .endm
        pack_rows 8
        inc d
        pack_rows 6
        ret
    __endasm;
}

/* Pack complete 28-band posts without a per-tile branch. The row stride
   crosses a page boundary exactly once, after the eighth tile. */
void geometry_source_pack(void) BANKED NAKED {
 __asm
  ld a,#3
  ld (#0x4000),a
  ld b,#0
  ld a,(#_geometry_only)
  or a
  jr nz,61001$
  ld b,#64
61001$:
  ld hl,#0xa700
  ld c,#0
61000$:
  ld d,#0xd0
  ld e,c
  .macro pack_post count
  .rept count
  ld a,(hl+)
  add a
  add a
  add a
  or (hl)
  or b
  inc hl
  ld (de),a
  ld a,e
  add #32
  ld e,a
  .endm
  .endm
  pack_post 8
  inc d
  pack_post 6
  inc c
  ld a,c
  cp #20
  jp nz,61000$
  xor a
  ld (#0x4000),a
  ret
 __endasm;
}

/* A=first band, B=exclusive end, C=actual floor owner. Use the live plane
   height, including eye easing on stairs, rather than a fixed screen split.
   All temporaries are registers; geometry borrows no IRQ or actor memory. */
static void fill_floor_bands(void) NAKED {
    __asm
        ld e,a
        ld a,b
        sub e
        ret z
        ret c
        ld b,a
        ld h,#0xd8
        ld l,c
        ld c,(hl)
        ld a,(#0xc2d9)
        xor #128
        ld l,a
        ld a,c
        sub l
        jr nc,51800$
        add #32
        jr c,51802$
        xor a
        jr 51802$
51800$:
        cp #32
        jr c,51801$
        ld a,#31
51801$:
        add #32
51802$:
        ld c,e
        ld l,a
        ld h,#0
        .rept 5
        add hl,hl
        .endm
        ld de,#_geometry_floor_bands
        add hl,de
        ld e,c
        ld d,#0
        add hl,de
        ld d,h
        ld e,l
        ld a,c
        add #0x30
        ld l,a
        ld h,#0xd5
51803$:
        ld a,(de)
        inc de
        ld (hl+),a
        dec b
        jr nz,51803$
        ret
    __endasm;
}

/* D260..D268 are private to the geometry back buffer. The ray kernel
   returns the far wall at D400, the farthest portal at D407 and earlier
   portals below it on the two-part stack. Paint the same aligned bands
   far to near. Every projected wall consumes the ray's actual sector. */
void geometry_column(void) BANKED NAKED {
    __asm
        .macro project_band loc,page
        ld a,(#0xd263)
        ld e,a
        ld d,#page
        ld a,(#loc)
        call _band
        .endm
        ld a,(#0xd1bc)
        srl a
        ld hl,#0xffa8
        add (hl)
        cp #10
        jr c,50200$
        cpl
        add #20
50200$:
        add #>(_geometry_z)
        ld (#0xd264),a
        ld a,(#0xd402)
        call 50220$
        ld c,a
        ld a,(#0xd405)
        and #1
        ld b,a
        ld a,#5
        sub b
        ld b,a
        ld a,c
        cp #72
        jr c,50201$
        dec b
50201$:
        ld a,b
        ld (#0xd262),a
        ld a,c
        call 50221$
        ld a,(#0xd406)
        cp #1
        jr nz,50202$
        ld de,#8191
        ld a,#14
        ld (#0xd260),a
        ld (#0xd261),a
        jr 50203$
50202$:
        cp #2
        jr nz,51600$
        ; The diagnostic consumes the same live far-wall span as gameplay.
        ; Preserve its pixel contours before reducing to four-pixel bands.
        call _project_geometry_far_wall
        ld a,(#0xd5fa)
        ld (#0xd26a),a
        add #2
        srl a
        srl a
        ld (#0xd260),a
        ld a,(#0xd5fb)
        ld (#0xd269),a
        add #2
        srl a
        srl a
        ld (#0xd261),a
        ld a,(#0xd5f8)
        ld e,a
        ld a,(#0xd5f9)
        ld d,a
        jr 50203$
51600$:
        ld l,c
        ld h,#0
        add hl,hl
        add hl,hl
        push hl
        project_band 0xd404,0xdc
        ld (#0xd260),a
        ld a,(#0xd269)
        ld (#0xd26a),a
        project_band 0xd404,0xda
        ld (#0xd261),a
        pop de
50203$:
        ldh a,(#0xffa8)
        add a
        add a
        ld hl,#0xc1b8
        add l
        ld l,a
        jr nc,50204$
        inc h
50204$:
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,(#0xd410)
        or a
        jp nz,50205$
        ld a,(#0xd412)
        inc a
        jp nz,50205$
        ; The prebuilt opaque rows use the ordinary41-unit eye. During a
        ; height transition use the generic live-height ramp below instead.
        ld a,(#0xd404)
        ld l,a
        ld h,#0xd8
        ld a,(#0xc2d9)
        xor #128
        cp (hl)
        jp nz,50205$
        ld a,(#0xd260)
        cp #15
        jp nc,50205$
        ld e,a
        ld a,(#0xd261)
        cp #14
        jp c,50205$
        ld d,a
        ld a,(#0xd262)
        call _opaque_column
        ld a,(#0xd406)
        cp #1
        ret z
        ; Only opaque columns own both silhouettes. A nearer portal always
        ; retains its original span. Two cuts in one tile keep the band tile.
        ld a,(#0xd269)
        and #248
        ld c,a
        ld a,(#0xd26a)
        and #248
        cp c
        ret z
        ld a,(#0xd262)
        sub #3
        add a
        add a
        add a
        add #64
        ld b,a
        ld a,(#0xd26a)
        call 50226$
        ld a,(#0xd269)
        cp #112
        ret nc
        ld e,a
        add #<(_geometry_floor_edges)
        ld l,a
        ld a,#>(_geometry_floor_edges)
        adc #0
        ld h,a
        ; Precomputed zero keeps a mixed floor tile. Other entries contain
        ; both its shade family and the exact wall-foot pixel within it.
        ld a,(hl)
        or a
        ret z
        add b
        ld c,a
        jp 50227$
50205$:
        ld a,(#0xd260)
        ld b,a
        ld c,#0
        xor a
        call 50224$
        ld a,(#0xd262)
        ld c,a
        ld a,(#0xd261)
        ld b,a
        ld a,(#0xd260)
        call 50224$
        ld a,(#0xd261)
        ld b,#28
        ld hl,#0xd404
        ld c,(hl)
        call _fill_floor_bands
        ld a,(#0xd410)
        or a
        jp z,50212$
        ld a,(#0xd411)
        ld (#0xd265),a
        ld hl,#0xd409
50207$:
        ld a,(hl)
        push hl
        call 50220$
        ; Geometry-only views consume the same original plane boundaries
        ; as the material renderer. HL still identifies this saved portal.
        push af
        ldhl sp,#2
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld de,#5
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ldhl sp,#1
        ld a,(hl)
        call _query_geometry_crossing
        or a
        jr z,51420$
        add sp,#2
        jr 51421$
51420$:
        ld a,(#0xcec1)
        dec a
        jr nz,51422$
        add sp,#2
        pop hl
        jp 50209$
51422$:
        pop af
51421$:
        call 50221$
        pop hl
        ld a,l
        add #5
        ld l,a
        inc hl
        ; The shared query may replace a raster-only near sector at a join.
        ; Keep the cached hit immutable and project its actual source owner.
        ld a,(#0xcec3)
        ld (#0xd266),a
        ld e,a
        ld a,(hl)
        ld (#0xd267),a
        ld l,a
        ld h,#0xd8
        ld a,(hl)
        ld l,e
        cp (hl)
        jr z,50208$
        project_band 0xd266,0xda
        ld (#0xd268),a
        ld b,#28
        ld hl,#0xd266
        ld c,(hl)
        call _fill_floor_bands
        project_band 0xd267,0xda
        ld hl,#0xd268
        ld b,(hl)
        ld c,#6
        call 50224$
50208$:
        ld a,(#0xd266)
        ld l,a
        ld h,#0xd9
        ld a,(hl)
        ld b,a
        ld a,(#0xd267)
        ld l,a
        ld a,(hl)
        cp b
        jr z,50209$
        project_band 0xd266,0xdc
        ld (#0xd268),a
        ld b,a
        ld c,#0
        xor a
        call 50224$
        project_band 0xd267,0xdc
        ld b,a
        ld a,(#0xd268)
        ld c,#7
        call 50224$
50209$:
        ld hl,#0xd265
        ld a,(hl)
        or a
        jr z,50211$
        dec (hl)
        ld a,(hl)
        swap a
        ld h,#0xd4
        cp #0x60
        jr c,50210$
        ld l,a
        ld a,#1
        ld (#0x4000),a
        ld a,l
        sub #0x40
        ld h,#0xbd
50210$:
        add #0x22
        ld l,a
        jp 50207$
50211$:
        xor a
        ld (#0x4000),a
50212$:
        ld a,(#0xd412)
        inc a
        jr z,50213$
        dec a
        call 50220$
        call 50221$
        project_band 0xc1af,0xdc
        ld b,a
        ld c,#0
        xor a
        call 50224$
        project_band 0xc1af,0xda
        ld b,#28
        ld hl,#0xc1af
        ld c,(hl)
        call _fill_floor_bands
50213$:
        ldh a,(#0xffa8)
        jp _pack_column
        ; Perpendicular distance, with C preserved for solid-wall depth.
50220$:
        add #<(_geometry_z)
        ld l,a
        ld a,(#0xd264)
        adc #0
        ld h,a
        ld a,(hl)
        ret
50221$:
        add #<(_geometry_bin)
        ld l,a
        ld a,#>(_geometry_bin)
        adc #0
        ld h,a
        ld a,(hl)
        ld (#0xd263),a
        ret
        ; A=first, B=exclusive limit, C=surface ink. All 28 bands fit in
        ; one page. Jump to the matching suffix of the straight-line fill.
50224$:
        ld e,a
        ld a,b
        sub e
        ret z
        ret c
        ld b,a
        ld a,#<(50225$)
        sub b
        ld l,a
        ld a,#>(50225$)
        sbc #0
        ld h,a
        ld a,e
        add #0x30
        ld e,a
        ld d,#0xd5
        push hl
        ld h,d
        ld l,e
        ld a,c
        ret
        .rept 28
        ld (hl+),a
        .endm
50225$:
        ret
        ; A is a projected LCD pixel, B the edge family. Replace just the
        ; containing tile. The remaining tiles still come from the span LUT.
50226$:
        cp #112
        ret nc
        ld e,a
        and #7
        add b
        ld c,a
50227$:
        ld a,e
        and #248
        add a
        add a
        ld l,a
        ld a,#0xd0
        adc #0
        ld h,a
        ldh a,(#0xffa8)
        add l
        ld l,a
        ld (hl),c
        ret
    __endasm;
}
void geometry_present(void) BANKED {
    /* First map after a menu is published while the LCD is disabled. */
    G.pending_buffer=G.performance_buffer;
    __critical {
        geometry_vblank();
        IF_REG &= ~VBL_IFLAG;
        IE_REG=TIM_IFLAG|VBL_IFLAG;
    }
}
