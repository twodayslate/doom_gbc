#pragma bank 255
#include "doom.h"
#include "flat_floor_shades.inc"
#include "flat_faces.h"

/* One mapped phase holds four near-ceiling rows followed by four floor rows.
   DE60 is in WRAM so the code can read either half from the same ROM bank. */
extern const uint8_t deck_copy_end;
static void deck_copy(const uint8_t *src) NAKED {
    src;
    __asm
        ld h,d
        ld l,e
        ld a,(#0xd5a4)
        call _pcm_map_render_bank
        ld de,#0xd000
        ld a,(#0xd5a3)
        bit 1,a
        jr z,48604$
        ld de,#80
        add hl,de
        ld de,#0xd140
48604$:
        ld b,h
        ld c,l
        ld a,(#0xd558)
        ld h,a
48605$:
        ; One ROM byte contains the pattern index and its two CGB flips.
        ; The page-aligned lookup maps that byte to its resident VRAM tile.
        .rept 5
        ld a,(bc)
        inc bc
        ld l,a
        ld a,(hl)
        ld (de),a
        set 1,d
        ld a,l
        and #0x60
        or #13
        ld (de),a
        res 1,d
        inc e
        .endm
        ld a,e
        and #31
        cp #20
        jr nz,48605$
        ld a,e
        add #12
        ld e,a
        bit 0,d
        jr nz,48607$
        bit 7,e
        jr z,48605$
        ; FF99 is the bottom edge of the solid fill. 34 leaves four
        ; floor rows for the deck. B4 includes them (liquid or carpet).
        ldh a,(#0xff99)
        bit 7,a
        jr nz,48606$
        ld de,#0xd140
        jr 48605$
48607$:
        cp #0xc0
        jr nz,48605$
48606$:
        ldh a,(#__current_bank)
        jp _pcm_restore_render_bank
_deck_copy_end::
    __endasm;
}
void prepare_deck(void) BANKED {
    memcpy((void *)0xde60, deck_copy, (uint16_t)&deck_copy_end - (uint16_t)deck_copy);
}
static void run_deck(const uint8_t *src) NAKED {
    src;
    __asm
        jp 0xde60
    __endasm;
}
static void draw_deck(void) {
    uint8_t angle = G.yaw, x = (G.x + 4u) >> 3, y = (G.y + 8u) >> 4;
    const Rom *view = (const Rom *)0xde00 + ((angle & 127) >> 2);
    uint8_t phase;
    if (angle & 128) { x = -x; y = -y; }
    phase = (x & 7) | ((y & 3) << 3) | ((angle & 2) << 4);
    *(uint8_t *)0xd5a4 = view->bank;
    /* The attribute fill has released its saved-SP slot. */
    *(uint8_t *)0xd558 = (uint16_t)view->ptr >> 8;
    run_deck(view->ptr + 128 + ((uint16_t)phase << 7) + ((uint16_t)phase << 5));
}

/* Mask the sample interrupt while SP writes the ten tile
   pairs in each visible row, then skips the twelve hidden map columns. */
static void fill_attributes(uint8_t ceiling, uint8_t floor) NAKED {
    ceiling; floor;
    __asm
        di
        ld (#0xd558),sp
        ld sp,#0xd3b4
        ld d,a
        ld b,e
        ld c,e
        .rept 7
        .rept 10
        push bc
        .endm
        add sp,#-12
        .endm
        ld b,d
        ld c,d
        .rept 7
        .rept 10
        push bc
        .endm
        add sp,#-12
        .endm
        ld hl,#0xd558
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld sp,hl
        ei
        ret
    __endasm;
}

/* SP fills ten pairs per visible row. Rows are ordered bottom to top in
   the active renderer ROM bank. No ROM switching or sample decode is needed. */
static void fill_planes(const uint8_t *rows) NAKED {
    rows;
    __asm
        di
        ld (#0xd55a),sp
        ldh a,(#0xff99)
        ld l,a
        ld h,#0xd1
        ld sp,hl
        ld h,d
        ld l,e
        ldh a,(#0xff98)
        ld b,a
46304$:
        ld a,(hl+)
        ld d,a
        ld e,a
        .rept 10
        push de
        .endm
        add sp,#-12
        dec b
        jr nz,46304$
        ld hl,#0xd55a
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld sp,hl
        ei
        ret
    __endasm;
}

/* The camera height and sector light select a row of projected shades
   once per span. Fourteen visible rows fit in a sixteen-byte ROM record. */
typedef char FloorViewOffset[(offsetof(Game,view_floor)==0x1d9) ? 1 : -1];
void fill_floor_span(uint16_t rows) BANKED NAKED {
    rows;
    __asm
        ; Select the original light/height ramp. Bias both signed floors
        ; before subtracting so extreme sector heights clamp correctly.
        ld a,(#0xce06)
        ld hl,#0xd3fe
        cp (hl)
        jr nz,50960$
        inc l
        ld d,(hl)
        jr 50961$
50960$:
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add #0xc5
        ld h,a
        ld a,(hl)
        xor #128
        ld c,a
        ld a,(#0xc2d9)
        xor #128
        sub c
        jr nc,49470$
        ; The eye is41 world units above view_floor. A floor six native
        ; height steps (48 units) above it has no visible horizontal face.
        ; Refuse it before committing the cache or touching a map cell.
        add #6
        ret nc
        ret z
        jr 49472$
49470$:
        cp #19
        jr c,49471$
        ld a,#18
49471$:
        add #6
49472$:
        ld c,a
        ld a,l
        or #7
        ld l,a
        ld a,(#0xcdce)
        ld b,a
        ld a,(#0xcdcf)
        or b
        ld a,#3
        jr nz,49473$
        ld a,(hl)
        and #3
49473$:
        ld b,a
        add a
        add a
        add a
        ld e,a
        add a
        add e
        add b
        add c
        ld (#0xd3ff),a
        ld d,a
        ld a,(#0xce06)
        ld (#0xd3fe),a
50961$:
        ld a,d
        swap a
        and #0xf0
        ld e,a
        ld a,d
        swap a
        and #15
        ld d,a
        ldhl sp,#6
        ld a,(hl+)
        ld b,(hl)
        ld c,a
        ld hl,#_floor_shades
        add hl,de
        ld e,c
        ld d,#0
        add hl,de
        ld a,c
        rrca
        rrca
        rrca
        ld e,a
        and #1
        or #0xd0
        ld d,a
        ld a,e
        and #0xe0
        ld e,a
        ldh a,(#0xffa8)
        or e
        ld e,a
        ld a,b
        or a
        ret z
49474$:
        ld a,(hl+)
        ld (de),a
        set 1,d
        ld a,#13
        ld (de),a
        res 1,d
        ld a,e
        add #32
        ld e,a
        jr nc,49475$
        inc d
49475$:
        dec b
        jr nz,49474$
        ret
    __endasm;
}

static void save_ceiling_rows(const uint8_t *rows) NAKED {
    rows;
    __asm
        ld hl,#13
        add hl,de
        ld de,#0xd514
        .rept 7
        ld a,(hl-)
        ld (de),a
        inc e
        .endm
        ret
    __endasm;
}

static void draw_level_planes(uint8_t flags) {
    static const uint8_t planes[4][14] = {
        {1,1,1,1,5,0,0,0,0,0,0,0,0,0},
        {1,1,1,1,5,0,0,0,0,0,0,0,0,0},
        {119,119,119,119,119,119,119,0,0,0,0,0,0,0},
        {1,1,1,1,1,1,1,0,0,0,0,0,0,0},
    };
    uint8_t palette = SECT[G.zone].palette;
    if (palette == 4 || palette == 7) palette = 5;
    else if (palette == 2) palette = 4; /* Red paving, separate from tread class 4. */
    if (view_mode) {
        memset((void *)0xd014, 0, 12);
        /* The solid, half-dither and dark plane tiles share palette indices
           with the crossing tiles. A dark room retains its WAD lighting. */
        /* Near-floor rows at the default eye height, in LCD fill order. */
        static const uint8_t dry[4][14] = {
            {0,0,2,2,2,2,2,2,2,2,2,2,0,0},
            {0,0,0,0,0,2,2,2,2,2,2,0,0,0},
            {5,5,0,0,0,2,2,2,2,2,0,0,0,5},
            {1,1,5,5,5,0,0,2,2,0,0,0,5,5},
        };
        static const uint8_t carpet[14] = {119,119,119,119,119,119,119,2,2,2,2,0,0,0};
        static const uint8_t solid[14] = {1,1,1,1,1,1,1,2,2,2,2,0,0,0};
        uint8_t light = LIGHT_GOGGLES ? 3 : SECT[G.zone].light_ramp & 3;
        *(uint8_t *)0xd5aa = 3 - light;
        *(uint8_t *)0xff98 = 14;
        *(uint8_t *)0xff99 = 0xb4;
        *(uint8_t *)0xd5a3 = flags;
        const uint8_t *rows = (flags & 32) && (palette || (flags & 192) == 192)
                             ? carpet : palette == 5 && !(flags & 16) ? dry[light] : solid;
        /* Cache the reversed ceiling pattern for the far-flat painter. */
        save_ceiling_rows(rows);
        fill_planes(rows);
        fill_attributes(flags & 2 ? 0 : 13, 8 | (palette ? palette : 3));
        return;
    }
    uint8_t bottom = palette == 5 && !(flags & 0x30) ? 4 : 0;
    uint8_t top = flags & 2 ? 7 : 4;
    /* Outdoor sky covers seven rows. An indoor ceiling has its own
       panels, independent of whether the floor is metal, carpet or waste. */
    *(uint8_t *)0xff98 = 14 - bottom - top;
    *(uint8_t *)0xff99 = bottom ? 0x34 : 0xb4;
    fill_planes(planes[(flags & 192) == 128 || !palette ? 3 : (flags >> 4) & 3] + bottom);
    *(uint8_t *)0xd5a3 = flags;
    fill_attributes(flags & 2 ? 8 : 13, 8 | (palette ? palette : 3));
    if (bottom || top == 4) draw_deck();
}

void draw_planes(uint8_t flags) BANKED {
    DETAIL_COUNT = 0;
    reset_flat_faces();
    *(uint8_t *)0xd3fe=255; /* first floor span in this view */
    *(uint8_t *)0xd5a9 = 0;
    *(uint8_t *)0xd5f7 = (flags & 192) == 64;
    if (*(uint8_t *)0xd5f7) memset(LEDGE_OUTER_Y,0,20);
    if ((flags & 192)==128 || *(uint8_t *)0xd5f7) memset(SHORE_HEIGHT,0,52);
    if (view_mode) {
        /* A sky ray has a bearing but no parallax. Both sides of an indoor
           portal sample exactly the same panorama as the outdoor sector. */
        static const int8_t angle[20] = {-31,-29,-26,-23,-20,-17,-14,-10,-6,-2,2,6,10,14,17,20,23,26,29,31};
        static const uint8_t sector[64] = {0,0,1,1,1,2,2,2,3,3,3,3,4,4,4,5,5,5,6,6,6,7,7,7,8,8,8,8,9,9,9,10,10,10,11,11,11,12,12,12,13,13,13,13,14,14,14,15,15,15,16,16,16,17,17,17,18,18,18,18,19,19,19,0};
        for (uint8_t x=0; x<20; x+=POST_WIDTH) {
            uint8_t u = (G.yaw + angle[x]) & 63;
            ((uint8_t *)0xd530)[x] = sector[u];
        }
    }
    draw_level_planes(flags);
    if (HORIZON_ROW>=7) return;
    /* Looking down exposes floor in rows normally occupied by ceiling.
       Use the same tread/flat mapping as the plane crossings on each ray. */
    uint8_t material=SECT[G.zone].palette;
    uint8_t tile=view_mode ? 1 : 0;
    uint8_t attr=8 | material;
    if (material==2) attr=12;
    if (material==4 || material==7) { tile=material==7; attr=8; }
    else if (material==0) { tile=view_mode && (flags & 192)==192 ? 119 : 1; attr=11; }
    else if (material==3) tile=119;
    for (uint8_t row=HORIZON_ROW; row<7; ++row) {
        memset(PERF_TILES + 32u*row,tile,20);
        memset(PERF_ATTR + 32u*row,attr,20);
    }
}

void draw_sky_rows(void) BANKED NAKED {
    __asm
        ld a,(#_view_mode)
        or a
        jr nz,46903$
        ld a,(#0xc197)
        ; The 160px SKY1 strip covers 90 degrees. Advance it as a unit
        ; so neighboring tile edges stay connected through a turn.
        and #63
        ld e,a
        add a
        add a
        add e               ; Carry:A = (yaw % 64) * 5
        .rept 4
        rra
        .endm
        and #31             ; tile = floor(20 * bearing / 64)
        add #10
        cp #20
        jr c,46921$
        sub #20
46921$:
        ld c,#20
        ld de,#0xd530
46900$:
        ld (de),a
        inc a
        cp #20
        jr c,46922$
        xor a
46922$:
        inc e
        dec c
        jp nz,46900$
46903$:
        ld de,#0xd000
        ld c,#0
        ld h,#0xb7
46901$:
        ; Keep H on the skyline page. Each of the twenty screen columns
        ; has a fixed bearing address throughout all seven projected rows.
        sky_offset = 0
        .rept 20
        ld a,(#0xd530+sky_offset)
        add c
        ld l,a
        ld a,(hl)
        ld (de),a
        inc e
        sky_offset = sky_offset+1
        .endm
        ld a,e
        add #12
        ld e,a
        ld a,c
        add #32
        ld c,a
        cp #224
        jp nz,46901$
        ret
    __endasm;
}

#include "edge_tables.inc"

/* A silhouette tile changes the background's appearance, not visibility.
   A retained face owns its exact projected interval and saved horizontal
   background. Leave those cells for the compositor: rebasing their background
   to a wall-colored edge would extend the wall past its projected silhouette.
   Foreign walls never qualify.
   expand_post_maps will copy the sampled tile to the remaining post lanes. */
/* Native DE/BC arguments. FF98/99/9A/9D are phase-owned here, after
   every native/door ray and before the next render initializes them. The
   strict background check uses at most eight additional stack bytes. */
static void stamp_projected_edge(uint8_t *cell,uint16_t replacement) NAKED {
    cell; replacement;
    __asm
        push de
        ld a,c
        ldh (#0xff98),a
        ld a,b
        ldh (#0xff99),a
        xor a
        ldh (#0xff9e),a
        ld a,e
        and #31
        ld c,a
        ld a,e
        swap a
        rrca
        and #7
        ld h,a
        ld a,d
        and #1
        rlca
        rlca
        rlca
        or h
        ldh (#0xff9a),a
        ld a,(#0xd136)
        bit 7,a
        jp z,53709$
        ld a,c
        cp #20
        jp nc,53709$
        ld a,(#0xd1bc)
        add c
        jr c,53701$
        cp #20
        jr c,53702$
53701$:
        ld a,#20
53702$:
        cp c
        jp z,53709$
        ldh (#0xff9d),a
        ; The shared index belongs to exactly one render WRAM page. Native
        ; finish_edges enters and leaves SRAM0; do not use a RAM-bank shadow.
        ld a,#1
        ld (#0x4000),a
        ld hl,#0xa0cd
        ldh a,(#0xff70)
        and #7
        cp (hl)
        ld a,#0
        ld (#0x4000),a
        jp nz,53709$
53703$:
        ld a,c
        add #0x90
        ld l,a
        ld h,#0xa0
        ld a,#1
        ld (#0x4000),a
        ld b,(hl)
        xor a
        ld (#0x4000),a
53714$:
        ld a,b
        cp #40
        jr nc,53715$
        push bc
        ; The record index is global, but its six fields retain the same
        ; hidden-map layout. Every column has strictly increasing append-only links.
        ld b,#0
53704$:
        cp #10
        jr c,53705$
        sub #10
        ld l,a
        ld a,b
        add #32
        ld b,a
        ld a,l
        jr 53704$
53705$:
        add b
        add #0x36
        ld l,a
        ld h,#0xd0
        ld a,(de)
        ld b,a
        inc d
        inc d
        ld a,(de)
        ld c,a
        dec d
        dec d
        call 53710$
        pop bc
        ld a,b
        add #0xa4
        ld l,a
        ld h,#0xa0
        ld a,#1
        ld (#0x4000),a
        ld a,(hl)
        ld h,a
        xor a
        ld (#0x4000),a
        ld a,h
        cp b
        jr c,53715$
        jr z,53715$
        ld b,a
        jr 53714$
53715$:
        inc de
        inc c
        ldh a,(#0xff9d)
        cp c
        jr nz,53703$
53709$:
        pop de
        ; An exact queued boundary will reconstruct this cell from its saved
        ; horizontal background. Do not replace its acknowledged coarse wall
        ; by a cosmetic edge tile with a different palette fingerprint.
        ldh a,(#0xff9e)
        or a
        ret nz
        ldh a,(#0xff98)
        ld (de),a
        inc d
        inc d
        ldh a,(#0xff99)
        ld (de),a
        ret
53710$:
        ; Reject EMPTY, conflict and consumed. A certified current background
        ; already belongs to the compositor; a cosmetic wall edge must not
        ; replace the plane or nearer face outside its precise interval.
        ld a,(hl)
        and #0x60
        ret nz
        ldh a,(#0xff9a)
        xor (hl)
        and #15
        ret nz
        bit 4,(hl)
        jr z,54700$
        ld a,#1
        ldh (#0xff9e),a
        ret
54700$:
        ; A retained face can also own the complete-row shader currently in
        ; this cell. Require its explicit COARSE acknowledgement, matching
        ; exact light tile and palette. A merely similar foreign wall never
        ; gains authority: nearer unqueued writers already invalidate it.
        push hl
        ld a,l
        add #128
        ld l,a
        jr nc,54701$
        inc h
54701$:
        bit 6,(hl)
        jr z,54704$
        ld a,l
        add #128
        ld l,a
        jr nc,54702$
        inc h
54702$:
        ld a,(hl)
        and #7
        cp c
        jr nz,54704$
        ld a,(hl)
        and #127
        srl a
        srl a
        srl a
        add #DEPTH_TILE_BASE
        cp b
        jr nz,54704$
        ld a,#1
        ldh (#0xff9e),a
        pop hl
        ret
54704$:
        pop hl
        inc h
        inc h
        ld a,(hl)
        cp b
        jr nz,53713$
        push hl
        ld a,l
        add #128
        ld l,a
        jr nc,53711$
        inc h
53711$:
        ld a,(hl)
        cp c
        jr nz,53712$
        ld a,#1
        ldh (#0xff9e),a
        pop hl
        jr 53713$
53712$:
        pop hl
53713$:
        dec h
        dec h
        ret
    __endasm;
}

/* Late in a frame FF98..FF9E are available again. Copy one of the resident
   edge patterns only where the drawn map has a wall next to an exposed plane.
   Table addresses already include the 32-byte tilemap stride and the floor
   reversal. Perpendicular door jambs stay vertical across a depth break. */
static void top_edges(void) NAKED {
    __asm
        .macro projected_edges floor
        ld c,#0
48501$:
        ld a,c
        .if floor
        add #0xd0
        .else
        add #0xb0
        .endif
        ld l,a
        ld h,#0xd5
        ld a,(hl)
        ld b,a
        sub #4
        cp #105
        jp nc,48509$
        inc l
        ld a,(hl-)
        dec l
        sub (hl)
        add #16
        cp #33
        jr c,48503$
        ld a,#16
48503$:
        .if floor
        add #33
        .endif
        ld e,a
        ld d,#0
        ld hl,#_edge_slopes
        add hl,de
        ld a,(hl)
        ldh (#0xff9b),a
        ld h,#0
        ld l,b
        .if floor
        set 7,l
        .endif
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#_edge_rows
        add hl,de
        ld a,(hl+)
        add c
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(de)
        and #15
        cp #7
        jr z,48511$
        cp #3
        jr nc,48509$
48511$:
        ldh (#0xff9c),a
        dec d
        dec d
        ld a,(de)
        ld b,a
        ld a,(hl+)
        add c
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(de)
        and #15
        cp #13
        jr nz,48509$
        ; The textured dictionary sorts light tiles above a map-specific
        ; boundary. Geometry tiles instead sort by their dithered light.
        ld a,(#_view_mode)
        or a
        jr z,48512$
        ld a,b
        sub #DEPTH_TILE_BASE
        cp #13
        jr nc,48512$
        ld a,#(DEPTH_TILE_BASE+6)
        jr 48513$
48512$:
        ld a,(#0xd5a2)
48513$:
        cp b
        ld b,#0
        jr z,48505$
        jr c,48505$
        .if floor
        jr 48509$
        .else
        ld b,#64
        jr 48506$
        .endif
48505$:
        .if floor
        ld b,#32
        .endif
48506$:
        ld a,(hl+)
        add c
        ld e,a
        ld a,(hl+)
        ld d,a
        ldh a,(#0xff9b)
        and #24
        add b
        add (hl)
        ldh (#0xff98),a
        inc hl
        ldh a,(#0xff9b)
        and #32
        or (hl)
        ld b,a
        ldh a,(#0xff9c)
        or b
        ld h,a
        ldh a,(#0xff98)
        ld l,a
        push bc
        ld b,h
        ld c,l
        call _stamp_projected_edge
        pop bc
48509$:
        ld a,(#0xd1bc)
        add c
        ld c,a
        and #7
        jr nz,48510$
        push bc
        call _poll_frame
        pop bc
48510$:
        ld a,c
        cp #20
        jp c,48501$
        ret
        .endm
        projected_edges 0
    __endasm;
}
static void draw_edges(void) NAKED {
    __asm
        call _top_edges
        projected_edges 1
    __endasm;
}

void expand_post_maps(void) BANKED;
void finish_edges(uint8_t flags) BANKED {
    draw_edges();
    if (POST_WIDTH>1) expand_post_maps();
    if (*(uint8_t *)0xd5a5) draw_switches();
    if (*(uint8_t *)0xd5f7 & 2) draw_recess_sides();
    if ((flags & 192) == 64 && *(uint8_t *)0xd5a9) draw_recess_treads();
    if (*(uint8_t *)0xd5eb != 255) blend_door_probe();
}
