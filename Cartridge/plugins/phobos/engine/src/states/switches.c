#pragma bank 255
#include "doom.h"
#include "sin128.inc"

typedef struct {
    int16_t x, y, height;
    int8_t half_x, half_y;
    uint8_t half_height, action, image;
} Panel;
#include "switch_geometry.inc"
#include "switch_layout.inc"
#include "source_render.h"
#include "fast_detail.inc"
#include "shared_tiles.h"

/* The shared deck lookup is [0, 1, 4, 6..8, 17..31, 80..87].
   Load the same art contiguously in the unused end of the signed BG
   bank so a five-bit code can select a tile directly on each frame. */
static void load_projected_deck(void) {
    VBK_REG=1;
    copy_rom(&G.performance_flats,0,(void *)0x8e30u,32);
    copy_rom(&G.performance_flats,4u*16u,(void *)0x8e50u,16);
    copy_rom(&G.performance_flats,6u*16u,(void *)0x8e60u,48);
    copy_rom(&G.performance_flats,17u*16u,(void *)0x8e90u,240);
    copy_rom(&G.performance_flats,80u*16u,(void *)0x8f80u,128);
    /* The cached renderer uses a darker near-plane ramp. */
    uint8_t *pixels=(uint8_t *)0x8e40u;
    for (uint8_t i=0;i<8;++i) { *pixels++=255; *pixels++=0; }
    pixels=(uint8_t *)0x8f20u;
    for (uint8_t i=0;i<112;++i) {
        pixels[0]=pixels[1];
        pixels[1]=0;
        pixels+=2;
    }
    VBK_REG=0;
}

/* Each frame consumes 160 codes. The upper three bits include both
   hardware flips. Preserve the material palette of the destination.
   Leave mixed tiles, steps, walls, openings and liquid boundaries intact. */
static void tile_projected_deck(void) NAKED {
    __asm
        ld de,#0xde60
        ld hl,#0xd000
        ld b,#8
74200$:
        ld c,#20
74201$:
        ld a,(hl)
        ; Bank 0 tiles 148, 153..206 and 233..249 are slab interiors.
        ; At this point the shared bank 1 atlas ends at 225.
        cp #148
        jr z,74203$
        cp #233
        jr nc,74203$
        sub #153
        cp #54
        jr nc,74204$
74203$:
        ld a,(de)
        and #31
        add #227
        ld (hl),a
        inc h
        inc h
        ld a,(hl)
        and #7
        or #8
        ld (hl),a
        ld a,(de)
        and #0x60
        or (hl)
        ld (hl),a
        dec h
        dec h
74204$:
        inc de
        inc l
        dec c
        jr nz,74201$
        ld a,l
        add #12
        ld l,a
        dec b
        ret z
        ld a,b
        cp #4
        jr nz,74200$
        ld hl,#0xd140
        jr 74200$
    __endasm;
}

/* DE00 is the shared directory installed by load_level_data. DE60
   through DEFF is free here because the cached renderer does not
   execute the detailed wall spans. Keep the same phase as draw_deck. */
static void project_deck(void) {
    uint8_t angle=G.yaw, x=(G.x+4u)>>3, y=(G.y+8u)>>4;
    if (angle&128) { x=-x; y=-y; }
    uint8_t phase=(x&7) | ((y&3)<<3) | ((angle&2)<<4);
    const Rom *view=(const Rom *)0xde00+((angle&127)>>2);
    copy_rom(view,128u+160u*phase,(void *)0xde60u,160);
    /* Shared Tiles consumes the 160 codes in its final writer. */
    if (view_mode!=VIEW_SHARED) tile_projected_deck();
}

/* The normal renderer loads flats and deck extensions here. Fast Play
   owns these two signed tile ranges until the next mode change. */
void load_fast_details(void) BANKED {
    VBK_REG=1;
    memcpy((void *)0x8800u, fast_extra, 16u*16u);
    memcpy((void *)0x8e00u, fast_extra+16u*16u, 32u*16u);
    VBK_REG=0;
    /* Signed background tiles 128..255. Sprite overflow restores these
       through read_atlas_tile before returning a borrowed tile. */
    memcpy((void *)0x8800u,relief_patterns,sizeof(relief_patterns));
    if (view_mode==VIEW_SHARED) load_shared_tiles();
    else if (view_mode==VIEW_PROJECTED) {
        load_projected_deck();
        load_wall_views();
    }
}

void read_relief_tile(uint8_t id, uint8_t *pixels) BANKED {
    memcpy(pixels,relief_patterns+((uint16_t)(id-128)<<4),16);
}
/* Refine only the foreground. C holds this post's original two samples
   and B holds the previous post. D400..D413 tag wet southern edges
   until the switch painter takes over the finished ray scratch. */
static void relief_pass(const uint8_t *floor_base) NAKED {
    floor_base;
    __asm
        push de
        ld hl,#0xd000
        ld de,#_relief_sky
        ld b,#2
74120$:
        ld c,#20
74121$:
        ld a,(hl)
        cp #148
        jr nz,74122$
        ld a,(de)
        ld (hl),a
74122$:
        inc de
        inc l
        dec c
        jr nz,74121$
        dec b
        jr z,74123$
        ld l,#32
        ld de,#(_relief_sky+32)
        jr 74120$
74123$:
        ld hl,#0xd400
        ld a,#255
        .rept 20
        ld (hl+),a
        .endm
        pop de
        ld hl,#0xd100
        ; Compare 144..147 for wet/dry contours and 148 for plain deck.
        ; A dry interior returns Z and shares the regular floor painter.
        .macro relief_cell mirror
        ld a,(hl)
        sub #144
        ld c,a
        cp #4
        call c,74101$
        .if mirror
        ; Skip the 8 bytes that write a mirrored tile.
        jr nz,.+10
        ld a,(de)
        ld (hl),a
        inc h
        inc h
        set 5,(hl)
        dec h
        dec h
        .else
        ; Skip the 2 bytes that write the left half.
        jr nz,.+4
        ld a,(de)
        ld (hl),a
        .endif
        ld b,c
        inc l
        inc de
        .endm
74100$:
        ld b,#255
        .rept 10
        relief_cell 0
        .endm
        .rept 10
        relief_cell 1
        .endm
        ld a,e
        add #12
        ld e,a
        jr nc,74111$
        inc d
74111$:
        ld a,l
        add #12
        ld l,a
        cp #192
        jp c,74100$
        ret

74101$:
        push de
        ld a,l
        and #31
        ld e,a
        ld d,#0xd4
        ld a,(de)
        sub l
        cp #2
        jr c,74132$
        ld a,c
        rra
74132$:
        bit 0,a
        jr z,74130$
        set 6,c
74130$:
        ld a,c
        and #1
        add l
        add #32
        ld (de),a
        ; Two wet bits per tile. Reuse this column at a clipped edge.
        ld a,b
        cp #4
        jr c,74102$
        ld a,c
        and #3
74102$:
        add a
        add a
        ld b,a
        ld a,c
        or b
        res 6,c
        ld b,a
        ld a,e
        cp #19
        jr z,74103$
        inc l
        ld a,(hl)
        dec l
        sub #144
        cp #4
        jr c,74105$
74103$:
        ld a,c
        and #3
74105$:
        swap a
        or b
        ld b,a
        ld a,l
        cp #160
        jr nc,74108$
        add #32
        ld l,a
        ld a,(hl)
        ld d,a
        ld a,l
        sub #32
        ld l,a
        ld a,d
        sub #144
        cp #4
        jr c,74109$
74108$:
        ld a,c
        add a
74109$:
        bit 1,a
        jr z,74112$
        set 7,b
74112$:
        ld a,b
        ld de,#_relief_edges
        add e
        ld e,a
        jr nc,74113$
        inc d
74113$:
        ld a,(de)
        pop de
        cp #144
        ret z
        ld (hl),a
        cp #147
        jr z,74119$
        ; Keep the warm palette for the two dry edge caps.
        cp #151
        jr z,74119$
        cp #152
        jr z,74119$
        inc h
        inc h
        ld (hl),#0
        dec h
        dec h
74119$:
        or a
        ret
    __endasm;
}

/* Travel in camera space, in 1/64 world units. A turn in place has
   zero displacement even when the heading crosses an axis. Scratch in
   SRAM1 follows the post pins, before the bearing cache at A400. */
static void draw_relief(void) {
    uint8_t *last = (uint8_t *)0xa341u;
    uint16_t *distance = (uint16_t *)0xa344u;
    SWITCH_RAM(1);
    uint16_t phase = *distance;
    if (last[0]) {
        int8_t dx = (uint8_t)G.x - last[1];
        int8_t dy = (uint8_t)G.y - last[2];
        if (dx || dy) {
            phase -= (int16_t)dx*sin128[(uint8_t)(G.yaw+64)];
            phase -= (int16_t)dy*sin128[G.yaw];
            *distance = phase;
        }
    }
    last[0] = 1;
    last[1] = G.x;
    last[2] = G.y;
    SWITCH_RAM(0);
    relief_pass(relief_floor+192u*((phase>>10)&3));
}


/* Match a wall at the projected depth before writing anything. A moving
   floor, an open doorway and a partial tile must not host the panel. */
static void fast_column(uint8_t x, int16_t first, int16_t end, int16_t top,
                        int16_t bottom, uint8_t style) {
    uint8_t active=style&1;
    uint8_t upper=style&4, beyond=style&8;
    int16_t w=end-first, h=bottom-top;
    const uint8_t *src=((const uint8_t **)SOURCE_BSP_POINTER_ADDR)[x];
    uint8_t y=top<0 ? 0 : top, stop=bottom>14 ? 14 : bottom;
    uint8_t *dst=PERF_TILES+(uint16_t)y*32+x;
    uint8_t side=x==first || x+1==end;
    uint8_t ink=12u | (x+1==end ? 32u : 0u);
    const uint8_t *ids=fast_panel_ids+(active ? 5 : 0);
    /* A wide control has a central track and a handle which moves
       between the two stops. Mirror the right half about its axis. */
    int16_t center=2*x-first-end+1;
    uint8_t right=center>0 ? 32u : 0u;
    uint16_t offset=center<0 ? -center : center;
    int16_t handle=active ? top+h/3 : bottom-1-h/3;
    SWITCH_RAM((uint16_t)src>=0xb400u ? 1 : 3);
    src+=y*2;
    for (; y<stop; ++y,src+=2,dst+=32) {
        uint8_t pair=(src[0]<<4)|src[1];
        if (pair==0x77 ? !upper : (beyond || !fast_panel_host[pair])) continue;
        uint8_t cap=y==top || y+1==bottom;
        uint8_t flip=y+1==bottom ? 64u : 0u;
        if (!(style&2)) {
            *dst=ids[(w==1 || h==1) ? 4 : (cap ? 0 : 2)+!side];
            /* Tile 87 moves out of the shared dictionary for the dark inset. */
            if (view_mode==VIEW_SHARED && *dst==87) *dst=226;
            dst[512]=ink|flip;
            continue;
        }
        uint8_t part, palette=10;
        if (w<3 || h<3) {
            part=11;
            palette=active ? 8 : 12;
        } else if (cap || side) {
            part=cap ? !side : 2;
        } else if (y==handle && offset<=3) {
            part=offset>=2 ? 5 : (center ? 6 : 10);
            palette=9;
        } else if (offset<=1 && y==top+1) {
            part=center ? 7 : 9;
            palette=active ? 8 : 12;
        } else {
            part=offset>1 ? 3 : (center ? 4 : 8);
        }
        *dst=fast_lever_ids[part];
        dst[512]=palette|right|flip;
    }
    SWITCH_RAM(0);
}

typedef struct { int16_t x, top, bottom, z; } Edge;

/* Both projection constants are divided by camera depth only once. The
   fractional reciprocal table also covers the near-plane clip. */
static Edge project(int16_t lateral, int16_t depth, int16_t height, uint8_t half_height) {
    uint16_t scale = panel_scale[depth];
    Edge e;
    e.z = depth;
    e.x = 80 + ((int32_t)lateral * scale >> 8);
    scale += (scale + 1) / 3;
    e.top = HORIZON_Y - ((int32_t)(height + half_height) * scale >> 8);
    e.bottom = HORIZON_Y - ((int32_t)(height - half_height) * scale >> 8);
    return e;
}

static void paint(const Panel *p, Edge left, Edge right) {
    int16_t width = right.x - left.x;
    int16_t first = (left.x + 4) >> 3, end = (right.x + 4) >> 3;
    int16_t x = first < 0 ? 0 : first;
    if (end <= first) end = first+1;
    int16_t w = end-first;
    if (x >= end || x >= 20) return;
    uint8_t image = p->image;
    if (p->action != 255) image ^= !!(G.used_switches[p->action >> 3] & (1u << (p->action & 7)));
    uint8_t style=(p->half_height>11 ? 2u : 0u) | (image!=p->image);
    /* Upper faces of a short portal use the shadow ink (77). The far
       side can be much deeper than the switch. Only allow this exception
       inside the action's own facing sector, and never in open sky. */
    if (CACHED_VIEW(view_mode) && p->action!=255 && !(SECT[G.zone].flags&2u)) {
        uint8_t bank=SVBK_REG;
        SVBK_REG=7;
        if (TRIGGERS[p->action].front==G.zone) style|=4;
        SVBK_REG=bank;
    }
    /* The edges of a projected rectangle are straight. Advance them in
       fixed point across the screen, even if the left edge is off-screen. */
    int16_t top_step = (int32_t)(right.top-left.top)*64/width;
    int16_t bottom_step = (int32_t)(right.bottom-left.bottom)*64/width;
    int16_t offset = x*8+4-left.x;
    int32_t top8 = (int32_t)left.top*8+((int32_t)top_step*offset >> 3)+32;
    int32_t bottom8 = (int32_t)left.bottom*8+((int32_t)bottom_step*offset >> 3)+32;
    int16_t near_z = left.z < right.z ? left.z : right.z;
    uint8_t x_shift=0;
    while (w>32) { w=(w+1)>>1; ++x_shift; }
    const uint8_t *columns=panel_u + panel_offsets_1d[w];
    int8_t dx = ((left.x+right.x)>>1) - (first+end)*4;
    const Rom *patch = G.panel_images + image;
    /* The wall-ray scratch is free after all columns have been drawn. */
    *(const uint8_t **)0xd400 = patch->ptr;
    *(uint8_t *)0xd403 = patch->bank;
    uint8_t cells[28];  /* Fourteen native rows fit on the LCD. */
    for (; x<end && x<20; ++x,top8+=top_step,bottom8+=bottom_step) {
        if (near_z>(int16_t)G.depth[2*x]+16) continue;
        int16_t top=top8>>6, bottom=bottom8>>6;
        if (bottom<=top) bottom=top+1;
        if (top>=14 || bottom<=0) continue;
        if (CACHED_VIEW(view_mode)) {
            int16_t depth=G.depth[2*x];
            int16_t far_z=left.z>right.z ? left.z : right.z;
            /* The reciprocal depth varies linearly across an angled face.
               In 1/64 tile units the full height is half_height*scale/12.
               Use that span for the nearer-wall test, allowing 12 world
               units of grid rounding and two pixels of projection error.
               Fast faces are bounded to 224 units along each axis. */
            if (depth>=0 && depth+12 < far_z &&
                (bottom8-top8+16)*12L < (int32_t)panel_scale[depth+12]*p->half_height)
                continue;
            uint8_t beyond=depth>far_z+16 ? 8u : 0u;
            if (!beyond || (style&4))
                fast_column(x,first,end,top,bottom,style|beyond);
            continue;
        }
        int16_t h=bottom-top;
        uint8_t shift=0;
        while (h>32) { h=(h+1)>>1; ++shift; }
        const uint8_t *rows=panel_v + panel_offsets_1d[h];
        uint8_t column=columns[(x-first)>>x_shift];
        uint16_t addr = (uint16_t)column*PANEL_COLUMN_BYTES;
        if (w<=3 && h<=5 && !x_shift && !shift) {
            int8_t dy=((top8+bottom8-64)>>4) - (top+bottom)*4;
            uint8_t phase=0;
            uint8_t ax=dx<0 ? -dx : dx, ay=dy<0 ? -dy : dy;
            if (ax>=2 && ax>=ay) phase=dx<0 ? 1 : 2;
            else if (ay>=2) phase=dy<0 ? 3 : 4;
            if (phase) addr=PANEL_FINE_OFFSET+(phase-1)*PANEL_FINE_BYTES+column*PANEL_FINE_COLUMN;
        }
        *(uint8_t *)0xd402 = panel_v_count[h];
        read_panel_column(patch->ptr+512u+addr+panel_v_start[h], cells);
        uint8_t y=top<0 ? 0 : top, stop=bottom>14 ? 14 : bottom;
        uint8_t row=y-top;
        uint8_t *dst=PERF_TILES+(uint16_t)y*32+x;
        for (; y<stop; ++y,++row,dst+=32) {
            if (dst[512]&16) {
                const uint8_t *cell=cells+2u*rows[row>>shift];
                *dst=*cell++;
                dst[512]=*cell;
            }
        }
    }
}

void draw_switches(void) BANKED {
    if (CACHED_VIEW(view_mode)) {
        draw_relief();
        if (view_mode>=VIEW_PROJECTED) {
            project_deck();
            draw_wall_views();
            if (view_mode==VIEW_SHARED) draw_shared_tiles();
        }
    }
    int8_t cs = sin128[(uint8_t)(G.yaw+64)], sn = sin128[G.yaw];
    for (uint8_t i=panel_offsets[G.mission]; i<panel_offsets[G.mission+1]; ++i) {
        const Panel *p=&panels[i];
        int16_t dx=p->x-G.x, dy=p->y-G.y;
        if (CACHED_VIEW(view_mode) && (dx < -224 || dx > 224 || dy < -224 || dy > 224)) continue;
        if (dx < -520 || dx > 520 || dy < -520 || dy > 520) continue;
        int16_t z=((int32_t)dx*cs+(int32_t)dy*sn)>>6;
        int16_t lat=((int32_t)dy*cs-(int32_t)dx*sn)>>6;
        int16_t dz=(p->half_x*cs+p->half_y*sn)>>6;
        int16_t dl=(p->half_y*cs-p->half_x*sn)>>6;
        int16_t za=z-dz, zb=z+dz, la=lat-dl, lb=lat+dl;
        if ((za<4 && zb<4) || lat < -z-32 || lat > z+32) continue;
        if (za < 4) { la += (int32_t)(lb-la)*(4-za)/(zb-za); za=4; }
        if (zb < 4) { lb += (int32_t)(la-lb)*(4-zb)/(za-zb); zb=4; }
        int16_t height=p->height-G.view_floor*8-41;
        Edge a=project(la,za,height,p->half_height), b=project(lb,zb,height,p->half_height);
        if (a.x < b.x) paint(p,a,b);
    }
}
