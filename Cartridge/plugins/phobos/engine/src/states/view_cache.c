#pragma bank 255
/* Emit the fixed-size packer and its lookup pages before inline helpers.
   A compiler-dependent helper here could push the lookup off its page. */
#include "source_render.h"
#include "fast_color.h"
#include "masked_view.h"
#include "plane_memory.h"
#include "flat_faces.h"
#include "plane_palette.h"
#define SURFACE_BLOCKS ((SurfaceBlock *)0xb300u)
#define LAST_CX (*(int16_t *)0xb1f6u)
#define LAST_CY (*(int16_t *)0xb1f8u)
#define LAST_FLOOR (*(int16_t *)0xd524u)
void load_fast_details(void) BANKED;
void prepare_view(void) BANKED {
    int8_t floor = G.view_floor;
    if (floor != LAST_FLOOR || G.redraw == 1) {
        update_projection(floor, G.redraw == 1 || LAST_FLOOR == -32768);
        LAST_FLOOR = floor;
    }
    if (RAPID_GRID) return; /* Wall texture blocks are unused by the span renderer. */
    if (LAST_CX != G.cx || LAST_CY != G.cy) {
        int16_t x = G.cx >> 3, y = G.cy >> 3;
        int16_t left = x < 0 ? -x : 0, end = x+8 > G.level.width ? G.level.width-x : 8;
        uint8_t j;
        LAST_CX = G.cx; LAST_CY = G.cy;
        for (j = 0; j < 8; ++j, ++y) {
            poll_frame();
            if (y < 0 || y >= G.level.height || left >= end) continue;
            copy_rom(&G.performance_map, (y*G.level.width+x+left)*4u,
                     SURFACE_BLOCKS+j*8+left, (end-left)*4u);
        }
    }
}

void reset_room_spans(void) BANKED;
void prepare_room_spans(void) BANKED;
void install_span_kernel(void) BANKED;
void prepare_plain_spans(void) BANKED;
void prepare_render_buffers(void) BANKED {
    uint16_t i;
    uint8_t mip;
    /* perf_scale[8*i+3] expressed at the even source depths used by the
       ray kernel. Rows 32..63 advance every entry, then advance in pairs. */
    for (i = 32; i < 64; ++i) ((uint8_t *)0xb280u)[i] = i + 32;
    for (; i < 128; ++i) ((uint8_t *)0xb280u)[i] = 64 + (i >> 1);
    /* MOVERS occupies eight bytes per sector at D000 in WRAM bank 6.
       Pages below DA00 cache stationary ray crossings. The upper six pages
       hold optical openings and projected masked segments. */
    uint8_t cache_page = 0xd0 + ((G.level.sectors + 31u) >> 5);
    *(uint8_t *)0xc0b6u = cache_page;
    *(uint8_t *)0xc0b7u = 0xda - cache_page - 2;
    for (i=0; i<96; ++i)
        ((uint8_t *)0xb500u)[(uint8_t)(5*(i+1))] = i*2;
    SWITCH_RAM(1);
    for (i=0; i<G.level.height*2u; ++i)
        ((const uint8_t **)0xbe00)[i] = G.performance_far.ptr + i*(G.level.width*2u);
    SWITCH_RAM(0);
    if (!geometry_only) load_view_art();
    if (CACHED_VIEW(view_mode)) {
        install_fast_color();
        load_fast_details();
        SWITCH_RAM(1);
        FLAT_FACE_WRITER[0]=255;
        /* Fast Play owns the detailed ray extension pages in SRAM1.
           B400..BBFF holds 64 posts, each four bytes of key plus 28
           bands. BC00 indexes the immutable sky bit by sector. */
        for (i=0;i<G.level.sectors;++i) ((uint8_t *)0xbc00u)[i]=SECT[i].flags;
        /* Post tags, pin and foreground travel accumulator through A345. */
        memset((void *)0xa300,0,70);
        SWITCH_RAM(0);
    }
    G.performance_buffer = 2;
    for (mip=2; mip<=3; ++mip) {
        SVBK_REG = mip;
        DETAIL_COUNT = 0;
        if (!geometry_only) {
            /* DE60 is scratch for the projected deck in Textured Play. */
            if (!view_mode) prepare_deck();
            else if (!CACHED_VIEW(view_mode)) prepare_plain_spans();
        }
        install_ray_kernels();
        install_span_kernel();
        *(uint8_t *)0xd598=G.level.width*2;
        *(uint8_t *)0xd599=G.level.height*2;
        *(uint8_t *)0xd59a=G.performance_far.bank;
        *(uint8_t *)0xd5a1 = ((uint16_t)G.performance_far.ptr
                             + 4u*G.level.width*G.level.height + 255u) >> 8;
        LAST_CX = LAST_CY = LAST_FLOOR = -32768;
        *(uint16_t *)0xd550u = *(uint16_t *)0xd552u = 65535;
        *(uint8_t *)0xd555u = 255;
    }
}

/* B200..B29F is available after the texture palettes are unpacked. One
   indexed read per projection preserves the fast path in level views. */
void set_view_pitch(uint8_t pitch) BANKED {
    static const uint8_t rows[] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71,72,73,74,75,76,77,78,79,80,81,82,83,84,85,86,87,88,89,90,91,92,93,94,95,96,97,98,99,100,101,102,103,104,105,106,107,108,109,110,111,112};
    uint8_t *lookup=(uint8_t *)0xb200;
    memset(lookup,0,pitch);
    memcpy(lookup+pitch,rows,sizeof(rows));
    memset(lookup+pitch+sizeof(rows),112,47-pitch);
    VIEW_PITCH_NEG=-pitch;
    HORIZON_Y=56-pitch;
    HORIZON_ROW=(HORIZON_Y+4)>>3;
}

#define CACHE_EPOCH (*(uint8_t *)0xd555u)
/* Bank 1 A000 contains the battery checkpoint. A100 and A200 hold the
   per-heading epoch and portal metadata. A400..B3FF hold the sixteen hit bytes. */
void invalidate_rays(void) BANKED {
    if (++CACHE_EPOCH) return;
    SWITCH_RAM(1);
    memset((void *)0xa100, 0, 256);
    SWITCH_RAM(0);
    CACHE_EPOCH = 1;
}
void prepare_render_buffers(void) BANKED;
void prepare_performance(void) BANKED {
    if (geometry_only) G.footing_block=65535;
    VIEW_PITCH_NEG=1; /* Rebuild the projection lookup after menus or a map load. */
    reset_room_spans();
    prepare_render_buffers();
    SVBK_REG = 2;
    invalidate_rays();
    /* Setup may borrow the frame scratch through its deeper stack. */
    *(uint8_t *)PLANE_CACHE_VALID_ADDR=0;
    G.redraw = 1;
}

#define CACHE_X (*(uint16_t *)0xd550u)
#define CACHE_Y (*(uint16_t *)0xd552u)
#define CACHE_ENABLED (*(uint8_t *)0xd554u)
void begin_ray_frame(void) BANKED {
    uint8_t epoch, cached;
    SVBK_REG = G.performance_buffer;
    /* Finite terminal-cell proofs use the exact camera, including its
       position inside a compiled ray's four-unit starting cell. */
    cached = !G.redraw && G.x == CACHE_X && G.y == CACHE_Y;
    epoch = CACHE_EPOCH;
    if (G.redraw == 1) LAST_FLOOR = -32768;
    G.performance_buffer ^= 1;
    SVBK_REG = G.performance_buffer;
    CACHE_EPOCH = epoch;
    CACHE_X = G.x; CACHE_Y = G.y;
    CACHE_ENABLED = cached;
    if (!CACHE_ENABLED) {
        invalidate_rays();
    }
}

void expand_post_maps(void) BANKED;
void expand_posts(void) BANKED;
void render_columns(uint8_t probe) BANKED;
void draw_performance(void) BANKED {
    /* Contours and other transient render data can overwrite cache pages. */
    /* The Fast Play canvas ends before the line cache. Keep the live
       collision pages through simple frames, expiring them before spills. */
    if (!CACHED_VIEW(view_mode)) G.footing_block=65535;
    /* Recenter a view facing away from the resident grid before drawing.
       Discovering this after column projection discards an entire back page. */
    if (!RAPID_GRID && (uint8_t)(G.yaw-G.cache_yaw-96)<=64) {
        fill_cache();
        G.redraw=2;
    }
retry_window:
    /* A new camera, material, moving sector or mode invalidates the
       stationary sprite backdrop before any of its rays are consumed. */
    if (!geometry_only) {
        SWITCH_RAM(3);
        *(uint8_t *)0xb830=0;
        SWITCH_RAM(0);
    }
    uint16_t start = 0xa000u + (((G.y >> 4) - G.cy) << 6) + (G.x >> 4) - G.cx;
    uint8_t phase = ((G.x & 12) >> 2) | (G.y & 12);
    uint8_t flags = SECT[G.zone].flags;
    SVBK_REG = 7;
    memset((void *)0xd3c0,0,20);
    *(uint8_t *)0xce04 = 0;
    begin_ray_frame();
    if (CACHED_VIEW(view_mode) && !geometry_only) {
        /* Slot pins are nonzero. A wrapped pin can at worst deny a
           replacement. Invalidate for map changes and sector edits. */
        SWITCH_RAM(1);
        if (G.redraw) memset((void *)0xa300,0,64);
        uint8_t *pin=(uint8_t *)0xa340;
        if (!++*pin) ++*pin;
        SWITCH_RAM(0);
    }
    *(uint8_t *)0xd3f6 = view_mode && !geometry_only &&
        (uint8_t)(G.yaw-G.cache_yaw-96)<=64;
    *(uint8_t *)0xffe2 = (uint8_t)G.cx << 4;
    *(uint8_t *)0xffe3 = (uint8_t)G.cy << 4;
    *(uint8_t *)0xffc1 = 0xa0u + (phase < 8 ? phase : phase ^ 12)*4u;
    *(uint8_t *)0xffc3 = phase & 8;
    *(uint8_t *)0xffde = 0xff;
    uint8_t pitch = CACHED_VIEW(view_mode) ? 0 : terrain_pitch();
    if (VIEW_PITCH_NEG != (uint8_t)-pitch) set_view_pitch(pitch);
    *(uint8_t *)0xffc2 = G.view_floor*8 + 41;
    poll_frame();
    if (RAPID_GRID && render_source_bsp()) {
        /* All twenty columns share the same live sector-height tables.
           The canvas ends before the player's collision-line cache. */
        POST_WIDTH=1;
        if (geometry_only) geometry_source_pack();
        else {
            pack_fast_color();
            draw_switches();
        }
        if (!geometry_only) {
            /* Hardware sprites and overflow share the same depth pairs.
               This page has no leased plane palette or deferred edge work. */
            PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
            FLAT_FACE_PENDING=DETAIL_COUNT=0;
            *(uint8_t *)PLANE_FINE_ACTIVE_ADDR=0;
            project_masked_faces();
            if (MASK_ACTIVE) G.footing_block=65535;
        }
        return;
    }
    G.footing_block=65535;
    prepare_view();
    if (!geometry_only) select_door_probe();
    uint8_t width = 1;
    uint8_t turn = G.prev & (J_LEFT | J_RIGHT | J_B);
    if (turn == J_LEFT || turn == J_RIGHT) {
        if (geometry_only) {
            width = 2;
        } else if (view_mode && !(SECT[G.zone].light_ramp & 16) && *(uint8_t *)0xd5eb == 255) {
            /* Hazard shores keep eight-pixel lanes. Cabinet rooms need sixteen.
               Other walls can share a wider sample while the camera turns. */
            if ((flags & 192) == 192) width = 2;
            else if ((flags & 192) != 128) width = 4;
        }
    }
    POST_WIDTH = width;

    if (!geometry_only) {
        draw_planes(flags);
        if (flags & 2) draw_sky_rows();
    }
    /* Keep exact room semantics on the camera; the marcher and imported
       source-plane directory share the importer's canonical sector IDs. */
    volatile uint8_t ray_sector=canonical_plane_sector(G.zone);
    *(uint8_t *)0xff9a = ray_sector;
    *(uint8_t *)0xff9f = 8 | (SECT[G.zone].palette==2 ? 4 : SECT[G.zone].palette);
    *(uint8_t *)0xffac = G.x & 0xf0; *(uint8_t *)0xffad = G.y & 0xf0;
    *(uint16_t *)0xffb0 = start;
    *(uint8_t *)0xffc9 = 255;
    *(uint8_t *)0xffdd = 255;
    *(uint8_t *)0xd5a5 = 0;
    *(uint8_t *)0xd3f0=0;
    apply_sight_portals(0);
    if (geometry_only) {
        /* This diagnostic never stages a door half-column. Do not let an
           uninitialized or retired art-page probe veto its source proof. */
        *(uint8_t *)0xd5ebu=255;
        prepare_room_spans();
        render_columns(0);
        if (width>1) expand_post_maps();
        apply_sight_portals(255);
        return;
    }
    prepare_room_spans();
    render_columns(0);
    if (*(uint8_t *)0xd3f6 == 2) {
        apply_sight_portals(255);
        fill_cache();
        G.redraw=2;
        /* begin_ray_frame flips pages again. Redraw the unpublished page. */
        G.performance_buffer ^= 1;
        goto retry_window;
    }
    if (POST_WIDTH==0) {
        SVBK_REG=7; memset((void *)0xd3c0,0,20); *(uint8_t *)0xce04=0;
        SVBK_REG=G.performance_buffer; POST_WIDTH=1;
        draw_planes(flags);
        if (flags & 2) draw_sky_rows();
        *(uint8_t *)0xffc9=*(uint8_t *)0xffde=255;
        render_columns(2);
        if (*(uint8_t *)0xd3f6==2) {
            apply_sight_portals(255); fill_cache(); G.redraw=2; G.performance_buffer^=1;
            goto retry_window;
        }
    }
    *(uint8_t *)0xd3f6=0;
    if (*(uint8_t *)0xd5eb != 255) {
        stage_door_probe();
        render_columns(1);
        restore_door_column();
    }
    apply_sight_portals(255);
    if (POST_WIDTH>1) expand_posts();
    finish_edges(flags);
    project_masked_faces();
}
