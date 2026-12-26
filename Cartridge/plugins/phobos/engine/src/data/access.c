#pragma bank 255
#include "masked_view.h"
#include "source_render.h"
#include "shared_tiles.h"
#include "combat_index.h"
#include "sector_lookup.h"
#include "thing_solidity.h"
#include "episode.inc"

/* Reflect the upper eight camera phases across Y. Non-axial rays then
   share their exact ROM address with the opposite bearing in the lower
   half. The two horizontal bearings retain their original sub-cell U. */
static void prepare_ray_addresses(void) {
    uint8_t phase;
    SWITCH_RAM(2);
    for (phase = 0; phase < 16; ++phase) {
        uint16_t bearing;
        uint8_t *page = (uint8_t *)0xa000u + (uint16_t)(phase & 7)*1024u;
        for (bearing = 0; bearing < 256; bearing += phase < 8 ? 1 : 128) {
            uint8_t fold = bearing & 127, angle = fold > 64 ? 128-fold : fold;
            uint8_t rx = bearing > 64 && bearing < 192, ry = bearing > 128;
            uint8_t reflected = phase ^ (rx ? 3 : 0) ^ (ry ? 12 : 0);
            const Rom *group = &perf_rays[reflected*5 + (angle >> 4)];
            uint16_t ray = (uint16_t)group->ptr + 1u + (uint16_t)(angle & 15)*673u;
            if (phase < 8) {
                page[bearing] = group->bank;
                page[256+bearing] = ray;
                page[512+bearing] = ray >> 8;
                if (!phase) ((uint8_t *)0xa300)[bearing] = rx | (ry << 1);
            } else {
                uint8_t *axis = (uint8_t *)0xa700 + (phase ^ 12)*4 + (bearing >> 2);
                axis[0] = group->bank;
                axis[1] = ray;
                axis[2] = ray >> 8;
            }
        }
    }
    SWITCH_RAM(0);
}
void load_assets(void) BANKED {
    uint8_t t;
    uint16_t i;
    SWITCH_RAM(0);
    for (i = 0; i < 512; ++i) {
        uint16_t square = ((uint32_t)i*i) >> 2;
        uint8_t *lo = (uint8_t *)0xba00, *hi = (uint8_t *)0xbe00;
        lo[i] = lo[-(int16_t)i] = (uint8_t)square;
        hi[i] = hi[-(int16_t)i] = square >> 8;
    }
    for (t=0; t<sizeof(perf_textures)/sizeof(Rom); ++t) {
        uint8_t *record = (uint8_t *)0xb000 + (uint16_t)t*4;
        record[0] = perf_textures[t].bank;
        memcpy(record+1, &perf_textures[t].ptr, 2);
    }
    copy_rom(&perf_palette, 0, PERF_PAL, sizeof(perf_textures)/sizeof(Rom));
    for (t=0; t<sizeof(perf_textures)/sizeof(Rom); ++t)
        ((uint8_t *)0xb000)[(uint16_t)t*4+3] = PERF_PAL[t];
    memcpy(G.faces, faces, sizeof(faces));
    G.images[0] = art_title;
    G.images[1] = art_hud;
    G.images[2] = art_intermission;
    G.images[3] = art_world_palette;
}
void load_sky_lookup(void) BANKED {
    /* Indoor portals and outdoor spans sample the same bearing table. */
    use_flat_landmarks();
    if (!view_mode) copy_rom(&perf_sky, 0, PERF_SKY, 256);
}
/* D9A0..D9F3 in WRAM7 lies between the 16 timed buttons and the
   projected actor cache. The caller saves the previous WRAM bank.
   No stack accesses or ROM calls while either MBC5 register is changed. */
extern const uint8_t combat_reader_end;
static void combat_reader(void) NAKED {
    __asm
        ld a,c
        rrca
        rrca
        and #63
        ld e,a
        ld d,#0
        di
        ld a,#1
        ld (#0x3000),a
        ld a,b
        ld (#0x2000),a
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        ld e,(hl)
        ldh a,(#__current_bank)
        ld (#0x2000),a
        xor a
        ld (#0x3000),a
        ei
        ret
_combat_reader_end::
    __endasm;
}

void load_level_data(uint8_t n) BANKED {
    static uint8_t rays_ready;
    if (!rays_ready) {
        prepare_ray_addresses();
        rays_ready = 1;
    }
    {
        uint8_t i;
        for (i=0; i<4; ++i)
            memcpy((uint8_t *)0xb1c0u + i*4, &perf_corrections[n][i], sizeof(Rom));
    }
    /* Each texture is 256-byte aligned. The first seventeen pages contain its
       eight UV grids, followed by the translation pages for maps using it. */
    SWITCH_RAM(0);
    uint8_t count = sizeof(perf_textures) / sizeof(Rom);
    SVBK_REG = 6;
    copy_rom(&perf_translations, (uint16_t)n * count, (void *)0xd800, count);
    for (uint8_t i = 0; i < count; ++i) {
        uint8_t translation = ((uint8_t *)0xd800)[i];
        ((uint8_t *)0xb001)[(uint16_t)i*4] = translation == 255 ? 0 :
            translation + 17 + (((uint16_t)perf_textures[i].ptr) >> 8);
    }
    // DE00..DE5F holds deck references and DE60..DEFF holds the transfer routine.
    for (uint8_t bank = 2; bank <= 3; ++bank) {
        SVBK_REG = bank;
        memcpy((void *)0xde00, perf_decks, sizeof(perf_decks));
        copy_rom(&perf_finishes[n], 0, (void *)0xd5a2, 1);
    }
    G.performance_flats = perf_plane_atlas;
    G.deck_extra = perf_deck_extra[n];
    memcpy(G.panel_images, panel_images[n], sizeof(G.panel_images));
    SWITCH_RAM(1);
    copy_rom(&perf_corners[n], 0, (void *)0xbd00, 64);
    copy_rom(&perf_corners[n], 64, (void *)0xa300, 256);
    SWITCH_RAM(0);
    G.performance_atlas = perf_atlases[n];
    G.wall_edges = perf_wall_edges;
    copy_rom(&perf_split_faces[n], 0, (void *)0xc400, 256);
    copy_rom(&perf_split_faces[n], 256, (void *)0xc4c0, 64);
    G.performance_map = perf_maps[n];
    G.performance_far = perf_far[n];
    memcpy(&G.level, &levels[n], sizeof(Level));
    SWITCH_RAM(0);
    copy_rom(&G.level.sector_data, 0, SECT, (uint16_t)G.level.sectors * 8u);
    SVBK_REG = 4;
    copy_rom(&G.level.things, 0, THINGS, G.level.objects * sizeof(Thing));
    copy_rom(&G.level.song, 0, &G.songlen, 2);
    SVBK_REG = 6;
    copy_rom(&movers[n], 0, MOVERS, (uint16_t)G.level.sectors * sizeof(Mover));
    SVBK_REG = 7;
    memcpy((void *)0xd9a0, combat_reader, (uint16_t)&combat_reader_end-(uint16_t)combat_reader);
    *(uint8_t *)0xd774u=0; /* Invalidate the prefetched directory on mission load. */
    memset((void *)0xd900, 0xfe, 128); /* No resident collision blocks on mission load. */
    copy_rom(&segments[n], 0, LINE_EXTENT, G.level.actions * 4);
    copy_rom(&G.level.specials, 0, TRIGGERS, G.level.actions * sizeof(Action));
    G.shot_actions = 0;
    for (uint8_t i=0; i<G.level.actions; ++i)
        if (TRIGGERS[i].type == 46) SHOT_ACTIONS[G.shot_actions++] = i;
}
void load_sprite_directory(void) BANKED {
    SVBK_REG = 5;
    memcpy(SPRITE_SHAPES, sprite_shapes, sizeof(sprite_shapes));
    memcpy(SPRITE_IMAGES, sprites, sizeof(sprites));
}
void get_gun(uint8_t idx, Rom *out) BANKED { *out = guns[idx]; }
/* Scan the six-byte records once, keeping the source, output and object ID
   in registers. A biased unsigned difference tests the full ±959-unit box. */
static uint16_t nearby_objects(void) NAKED {
    __asm
        ld hl,#0xd000
        ld de,#0xd900
        ld bc,#0
47200$:
        ld a,(#0xd8f4)
        cp c
        jr nz,47201$
        ld a,(#0xd8f5)
        cp b
        jr z,47208$
47201$:
        push bc
        ld a,(#0xd8f0)
        ld c,a
        ld a,(hl+)
        sub c
        ld b,a
        ld a,(#0xd8f1)
        ld c,a
        ld a,(hl+)
        sbc c
        cp #7
        jr c,47202$
        jr nz,47205$
        ld a,b
        cp #127
        jr nc,47205$
47202$:
        ld a,(#0xd8f2)
        ld c,a
        ld a,(hl+)
        sub c
        ld b,a
        ld a,(#0xd8f3)
        ld c,a
        ld a,(hl+)
        sbc c
        cp #7
        jr c,47203$
        jr nz,47206$
        ld a,b
        cp #127
        jr nc,47206$
47203$:
        ld a,(hl+)
        inc a
        jr z,47207$
        inc hl
        pop bc
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        inc bc
        jr 47200$
47205$:
        inc hl
        inc hl
47206$:
        inc hl
47207$:
        inc hl
        pop bc
        inc bc
        jr 47200$
47208$:
        ld h,d
        ld l,e
        ld de,#0x2700
        add hl,de
        srl h
        rr l
        ld b,h
        ld c,l
        ret
    __endasm;
}
/* Build the wrapped grid and its contact lists in source order. WRAM4
   D8F4..5 holds the end of ACTIVE. D8F6 is the remaining ID capacity
   before GRID_HEAD. Saturate each list separately at its fallback count.
   In particular, a long draw list must never overwrite the collision grid. */
typedef char CompactIndexLayout[(AI_LIMIT==120 && SOLID_LIMIT==128 &&
    GRID_LIMIT==192 && sizeof(Thing)==6 && offsetof(Thing,kind)==4) ? 1 : -1];
static void compact_indexes(void) NAKED {
    __asm
        xor a
        ld (#0xd8f8),a
        ld (#0xd8f9),a
        ld (#0xd8fd),a
        ld (#0xd8ff),a
        ld hl,#0xd900
48600$:
        ld a,(#0xd8f4)
        cp l
        jr nz,48611$
        ld a,(#0xd8f5)
        cp h
        ret z
48611$:
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        push hl
        ld h,b
        ld l,c
        add hl,hl
        add hl,bc
        add hl,hl
        ld de,#0xd004
        add hl,de
        ld a,(hl)
        cp #6
        jp c,48601$
        cp #20
        jp z,48602$
        sub #10
        cp #3
        jp c,48607$
        ld a,(hl)
        cp #21
        jp z,48603$
        cp #27
        jp z,48603$
        sub #39
        cp #2
        jp c,48603$
        dec hl
        dec hl
        dec hl
        dec hl
        jp 48606$
48601$:
        ; AI membership requires a cell in the unsealed interior.
        push bc
        push hl
        dec hl
        ld a,(hl-)
        ld b,a
        ld a,(hl-)
        ld c,a
        ld a,(hl-)
        ld d,a
        ld e,(hl)
        call _sector_at
        pop hl
        pop bc
        inc a
        jp z,48609$
        push hl
        ld hl,#0xd8f8
        ld a,(hl)
        cp #121
        jr nc,48612$
        inc (hl)
        cp #120
        jr nc,48612$
        add a
        add #16
        ld l,a
        ld h,#0xde
        ld a,c
        ld (hl+),a
        ld (hl),b
48612$:
        pop hl
48609$:
        inc hl
        ld a,(hl-)
        or a
        jp z,48607$
        jr 48604$
48602$:
        inc hl
        ld a,(hl-)
        bit 7,a
        jp nz,48607$
48604$:
        ; Shots and hitscan use live pointers only for monsters and barrels.
        push hl
        ld de,#0xfffc
        add hl,de
        ld d,h
        ld e,l
        ld hl,#0xd8fd
        ld a,(hl)
        inc (hl)
        cp #96
        jr nc,48613$
        add a
        add #64
        ld l,a
        ld h,#0xdb
        ld a,e
        ld (hl+),a
        ld (hl),d
48613$:
        pop hl
48603$:
        ; Add this solid to the head of its wrapped spatial cell.
        push hl
        ld hl,#0xd8f9
        ld a,(hl)
        cp #128
        jr c,48614$
        ld (hl),#129
        pop hl
        ld a,(hl)
        cp #21
        jp c,48607$
        dec hl
        dec hl
        dec hl
        dec hl
        jp 48606$
48614$:
        inc (hl)
        ld e,a
        add a
        ld h,#0xdf
        ld l,a
        ld a,c
        ld (hl+),a
        ld (hl),b
        pop hl
        push bc
        dec hl
        dec hl
        dec hl
        dec hl
        push hl
        ld a,(hl+)
        add a
        ld a,(hl+)
        rla
        and #7
        ld c,a
        ld a,(hl+)
        add a
        ld a,(hl+)
        rla
        and #7
        add a
        add a
        add a
        or c
        or #128
        ld l,a
        ld h,#0xda
        ld c,(hl)
        ld (hl),e
        ld d,#0
        ld hl,#0xdac0
        add hl,de
        ld (hl),c
        pop hl
        pop bc
        ld a,(hl+)
        inc hl
        inc hl
        inc hl
        ld a,(hl-)
        cp #21
        jp c,48607$
        dec hl
        dec hl
        dec hl
48606$:
        ; Scenery only needs to survive the draw radius plus travel.
        ld a,(#0xd8f0)
        ld e,a
        ld a,(hl+)
        sub e
        ld d,a
        ld a,(#0xd8f1)
        ld e,a
        ld a,(hl+)
        sbc e
        cp #4
        jr c,48610$
        jp nz,48608$
        ld a,d
        cp #177
        jr nc,48608$
48610$:
        ld a,(#0xd8f2)
        ld e,a
        ld a,(hl+)
        sub e
        ld d,a
        ld a,(#0xd8f3)
        ld e,a
        ld a,(hl)
        sbc e
        cp #4
        jp c,48607$
        jp nz,48608$
        ld a,d
        cp #177
        jr nc,48608$
48607$:
        ld hl,#0xd8ff
        ld a,(#0xd8f6)
        cp (hl)
        jr z,48615$
        jp c,48608$
        ; The descriptor must fit in the remaining tail (<192 entries).
        ld a,(hl)
        inc (hl)
        ld e,a
        ld d,#0
        ld hl,#0xd8f4
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        add hl,de
        add hl,de
        jr 48616$
48615$:
        ld (hl),#255
        jr 48608$
48616$:
        ld a,c
        ld (hl+),a
        ld (hl),b
48608$:
        pop hl
        jp 48600$
    __endasm;
}

void refresh_active(void) BANKED {
    SVBK_REG = 4;
    *(uint16_t *)0xd8f0 = G.x - 959;
    *(uint16_t *)0xd8f2 = G.y - 959;
    *(uint16_t *)0xd8f4 = G.level.objects;
    G.active_count = nearby_objects();
    /* Stable source order is needed for equal-distance hits and retaliation.
       Rebuild on travel, teleports and quality changes. An item
       dropped in combat is inserted directly by index_drop. */
    SWITCH_RAM(0);
    INDEXED_ACTIVE = G.active_count;
    uint8_t ai=0, solids=0, bodies=0;
    /* A camera may travel almost 384 units between two list rebuilds.
       Retain every mover, key and barrel, plus nearby static objects.
       Overfull lists keep the unfiltered path. */
    uint8_t keep=CACHED_VIEW(view_mode) && G.active_count<GRID_LIMIT ? 0 : 255;
    if (G.active_count<=GRID_LIMIT) memset(GRID_HEAD,255,64);
    if (CACHED_VIEW(view_mode) && G.active_count<GRID_LIMIT) {
        *(uint16_t *)0xd8f0=G.x-600;
        *(uint16_t *)0xd8f2=G.y-600;
        *(uint16_t *)0xd8f4=(uint16_t)(ACTIVE+G.active_count);
        *(uint8_t *)0xd8f6=GRID_LIMIT-G.active_count;
        compact_indexes();
        invalidate_contacts();
        return;
    }
    for (uint16_t j=0; j<G.active_count; ++j) {
        uint16_t id=ACTIVE[j];
        Thing *o=&THINGS[id];
        if (keep!=255 && (o->kind<6 || (o->kind>=10 && o->kind<=12) || o->kind==20 ||
             ((uint16_t)(o->x-G.x+600)<=1200 && (uint16_t)(o->y-G.y+600)<=1200))) {
            uint16_t slot=G.active_count+keep;
            if (slot<GRID_LIMIT) { ACTIVE[slot]=id; ++keep; }
            else keep=255;
        }
        /* A mover can only enter cells accepted by sector_at. The sealed
           grid stays resident until the next fill. Collision queries also
           need Things just beyond the grid, so only filter the AI list. */
        if (o->kind<6 && ai<=AI_LIMIT && sector_at(o->x,o->y)!=255) {
            if (ai<AI_LIMIT) AI_IDS[ai]=id;
            ++ai;
        }
        if (solids<=SOLID_LIMIT && solid_radius(o)) {
            if (solids<SOLID_LIMIT) {
                SOLID_IDS[solids]=id;
                if (G.active_count<=GRID_LIMIT) {
                    uint8_t cell=grid_cell(o->x,o->y);
                    GRID_LINK[solids]=GRID_HEAD[cell];
                    GRID_HEAD[cell]=solids;
                    if (o->kind<6 || o->kind==20) {
                        if (bodies<96) BODY_CACHE[bodies]=o;
                        ++bodies;
                    }
                }
            }
            ++solids;
        }
    }
    *(uint8_t *)0xd8ffu=keep;
    CACHED_BODIES=bodies;
    AI_COUNT=ai;
    SOLID_COUNT=solids;
    invalidate_contacts();
}
static void seal_cache(void) NAKED {
    __asm
        ld hl,#0xa000
        ld de,#0xafc0
        ld a,#254
        ld b,#64
49580$:
        ld (hl+),a
        ld (de),a
        inc e
        dec b
        jr nz,49580$
        ld hl,#0xa000
        ld bc,#63
        .rept 64
        ld (hl),a
        add hl,bc
        ld (hl+),a
        .endm
        ret
    __endasm;
}
/* The 12-cell travel allowance must end before the sealed outer row.
   Leave four fine-grid cells for body clearance and collision probes,
   including when the player backs out of a forward-biased window. */
static int16_t travel_anchor(int16_t cell, int16_t origin) {
    if (cell < origin + 16) return origin + 16;
    if (cell > origin + 48) return origin + 48;
    return cell;
}
/* DE is an eight-block physical row and BC its eight resident IDs.
   D880 holds the incoming IDs, padded with FFFF outside the map. */
typedef char CacheBlockDirectoryOffset[(offsetof(Game,level.blocks)==0x22)?1:-1];
static void scatter_cache_row(uint8_t *dest,uint16_t *resident) NAKED {
    dest; resident;
    __asm
        ; Horizontal motion to the left needs right-to-left copies.
        ld a,(#0xd8e2)
        or a
        ld hl,#0xd880
        jr z,50170$
        ld l,#0x8e
        ld a,c
        add #14
        ld c,a
        ld e,#56
50170$:
        ld a,(hl+)
        push hl
        ld h,(hl)
        ld l,a
        ld a,(bc)
        inc bc
        cp l
        jr nz,50171$
        ld a,(bc)
        cp h
        jr z,50172$
50171$:
        ld a,h
        ld (bc),a
        dec bc
        ld a,l
        ld (bc),a
        inc bc
        push bc
        push de
        call 50173$
        pop de
        pop bc
50172$:
        pop hl
        ld a,(#0xd8e2)
        or a
        jr z,50176$
        dec c
        dec c
        dec c
        dec l
        dec l
        dec l
        ld a,e
        sub #8
        ld e,a
        jr nc,50170$
        ret
50176$:
        inc bc
        inc l
        ld a,e
        add #8
        ld e,a
        ld a,l
        cp #0x90
        jr nz,50170$
        ret
50173$:
        ; HL is the block ID, DE the destination. The 32 descriptors
        ; contain 128 blocks each. Copy exactly the same 8x8 cell bytes.
        ld a,h
        inc a
        jr nz,50174$
        ld hl,#0xd800
        jp 0xd890
50174$:
        ; Only the old interior contains complete blocks. The sealed
        ; boundary has sentinel cells and must be read from ROM.
        ld a,(#0xd8e1)
        add d
        cp #0xa2
        jp c,50177$
        cp #0xae
        jp nc,50177$
        ld b,a
        ld a,(#0xd8e0)
        add e
        cp #8
        jp c,50177$
        cp #56
        jp nc,50177$
        ld l,a
        ld h,b
        ; Nonoverlapping 8x8 blocks with a 64-byte pitch on both sides.
        ld bc,#56
        .rept 7
            .rept 7
                ld a,(hl+)
                ld (de),a
                inc e
            .endm
            ld a,(hl+)
            ld (de),a
            add hl,bc
            ld a,e
            add #57
            ld e,a
            ld a,d
            adc #0
            ld d,a
        .endm
        .rept 7
            ld a,(hl+)
            ld (de),a
            inc e
        .endm
        ld a,(hl)
        ld (de),a
        ret
50177$:
        push de
        push hl
        add hl,hl
        ld e,h
        ld d,#0
        ld h,d
        ld l,e
        add hl,hl
        add hl,de
        ld de,#0xc122
        add hl,de
        ld d,h
        ld e,l
        pop hl
        .rept 6
        add hl,hl
        .endm
        ld a,h
        and #31
        ld b,a
        ld c,l
        ld h,d
        ld l,e
        ld a,(hl+)
        ld (#0xb1f4),a
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        bit 7,h
        jr nz,50175$
        add hl,bc
        ld d,h
        ld e,l
        pop bc
        jp _copy_cache_block
50175$:
        ; Upper ROM uses the same PCM-safe reader as other level data.
        ld hl,#64
        push hl
        ld hl,#0xd840
        push hl
        call _copy_rom
        ld hl,#0xd840
        pop de
        jp 0xd890
    __endasm;
}
/* The block copy runs from WRAM 7 while source ROM is mapped. Walk
   triggers are rebuilt below. Their last 112 scratch bytes are idle
   during this pass, following the eight block IDs at D880. */
extern const uint8_t cache_rows_end;
static void cache_rows(void) NAKED {
    __asm
        ld b,#8
49460$:
        .rept 7
            ld a,(hl+)
            ld (de),a
            inc e
        .endm
        ld a,(hl+)
        ld (de),a
        inc de
        ld a,e
        add #56
        ld e,a
        jr nc,49461$
        inc d
49461$:
        dec b
        jr nz,49460$
        ret
_cache_rows_end::
    __endasm;
}
/* A rebuild only needs actions within the player's maximum travel
   plus use range. Walk action midpoints and their signed extents in
   parallel, preserving both source order and inclusive endpoints. */
typedef char ActionLayout[(sizeof(Action)==8 && offsetof(Action,y)==2 &&
    offsetof(Game,level.actions)==4 && offsetof(Game,x)==0x82 &&
    offsetof(Game,y)==0x84) ? 1 : -1];
static uint8_t next_near_action(uint8_t i) NAKED {
    i;
    __asm
        ld c,a
        ld a,(#0xc104)
        ld b,a
        ld l,c
        ld h,#0
        add hl,hl
        add hl,hl
        ld e,l
        ld a,h
        add #0xd4
        ld d,a
        add hl,hl
        ld a,h
        add #0xd0
        ld h,a
48700$:
        ld a,c
        cp b
        ret nc
        push bc
        push hl
        push de
        .macro in_reach origin
        ld a,(#origin)
        ld c,a
        ld a,(hl+)
        sub c
        ld c,a
        ld a,(#origin+1)
        ld b,a
        ld a,(hl+)
        sbc b
        ld b,a
        call 48703$
        .endm
        in_reach 0xc182
        jr c,48701$
        in_reach 0xc184
48701$:
        pop de
        pop hl
        pop bc
        ld a,c
        ret nc
        inc c
        ld a,l
        add #8
        ld l,a
        jr nc,48702$
        inc h
48702$:
        ld a,e
        add #4
        ld e,a
        jr nc,48700$
        inc d
        jr 48700$
48703$:
        ; Carry when |distance| > |extent| + 512. Advance DE even
        ; on a near-axis hit so the next check reads the Y extent.
        bit 7,b
        jr z,48704$
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
48704$:
        ld a,b
        sub #2
        jr nc,48705$
        inc de
        inc de
        or a
        ret
48705$:
        ld b,a
        push hl
        ld a,(de)
        inc de
        ld l,a
        ld a,(de)
        inc de
        bit 7,a
        jr z,48706$
        ld h,a
        xor a
        sub l
        ld l,a
        ld a,#0
        sbc h
48706$:
        ld h,a
        ld a,l
        sub c
        ld a,h
        sbc b
        pop hl
        ret
    __endasm;
}


/* WRAM7 free space after the use list. Stop at 112 action
   records so even a map consisting entirely of one type cannot overlap.
   Only prepare immutable directory entries. Doors, contacts and
   moving actors always use live data. */
typedef struct {
    int16_t bx, by;
    uint8_t level, rows, anchor_x, anchor_y;
} WindowPlan;
#define LOOKAHEAD (*(WindowPlan *)0xd770u)
#define FORECAST_ROWS ((uint8_t *)0xd780u)
typedef char PlanSize[(sizeof(WindowPlan)<=16 && offsetof(WindowPlan,level)==4)?1:-1];
void prefetch_window(void) BANKED {
    int16_t dx=(G.x>>4)-G.cache_anchor_x, dy=(G.y>>4)-G.cache_anchor_y;
    if (G.level.actions>112 || ((uint16_t)(dx+7)<14 && (uint16_t)(dy+7)<14)) return;
    /* Fast Play rebuilds at [+12,-13] fine cells. Project to the entry
       block on that side. A different crossing uses the regular path. */
    uint8_t ax=dx>=7 ? (G.cache_anchor_x>>3)+1 : dx< -7 ? (G.cache_anchor_x>>3)-2 : G.x>>7;
    uint8_t ay=dy>=7 ? (G.cache_anchor_y>>3)+1 : dy< -7 ? (G.cache_anchor_y>>3)-2 : G.y>>7;
    uint8_t prev=SVBK_REG;
    SVBK_REG=7;
    if (LOOKAHEAD.level!=G.mission+1 || LOOKAHEAD.anchor_x!=ax || LOOKAHEAD.anchor_y!=ay) {
        uint16_t location=ledge_window(ax,ay);
        LOOKAHEAD.bx=(int16_t)(uint8_t)location-4;
        LOOKAHEAD.by=(int16_t)(location>>8)-4;
        LOOKAHEAD.anchor_x=ax; LOOKAHEAD.anchor_y=ay;
        LOOKAHEAD.level=G.mission+1;
        LOOKAHEAD.rows=0;
    }
    int16_t bx=LOOKAHEAD.bx, by=LOOKAHEAD.by;
    /* Short slices stay away from the VBlank handoff. Validate the
       current row count even if the next simulation tick crosses early. */
    while (LOOKAHEAD.rows<8 && LY_REG<109) {
        uint8_t j=LOOKAHEAD.rows;
        uint8_t *dst=FORECAST_ROWS+16*j;
        int16_t y=by+j,left=bx<0?-bx:0,end=G.level.width-bx;
        if (end>8) end=8;
        if (y<0 || y>=G.level.height) end=0;
        if (left || end!=8) memset(dst,255,16);
        if (left<end) copy_rom(&G.level.index,((uint16_t)y*G.level.width+bx+left)*2,
            dst+2*left,(end-left)*2);
        ++LOOKAHEAD.rows;
    }
    SVBK_REG=prev;
}
void fill_cache(void) BANKED {
    int16_t bx = (G.x >> 7) - 4, by = (G.y >> 7) - 4;
    uint8_t i,j;
    uint8_t *empty=(uint8_t *)0xd800;
    uint16_t *ids=(uint16_t *)0xd880;
    finish_frame();
    /* Give the fine grid another 256 units in front of the camera. A
       narrow door and its two lights would collapse into one 64-unit cell
       if the distant opaque-wall grid took over halfway across the room. */
    uint8_t octant = (uint8_t)(G.yaw + 16) >> 5;
    static const int8_t ahead_x[8] = {2,1,0,-1,-2,-1,0,1};
    static const int8_t ahead_y[8] = {0,1,2,1,0,-1,-2,-1};
    if (CACHED_VIEW(view_mode) && !geometry_only) {
        uint16_t location=ledge_window(G.x>>7,G.y>>7);
        bx=(int16_t)(uint8_t)location-4;
        by=(int16_t)(location>>8)-4;
    }
    G.cache_yaw = G.yaw;
    if (!RAPID_GRID) { bx += ahead_x[octant]; by += ahead_y[octant]; }
    /* The previous origin is valid only while the resident ID table
       belongs to this mission. A reload, large jump or detailed view
       falls back to the original map directory for every changed slot. */
    int16_t dx=bx-(G.cx>>3), dy=by-(G.cy>>3);
    SVBK_REG=7;
    uint8_t slide=RAPID_GRID && *(uint16_t *)0xd900u!=0xfefeu &&
        (uint16_t)(dx+6)<=12 && (uint16_t)(dy+6)<=12 && (dx || dy);
    G.cx = bx * 8;
    G.cy = by * 8;
    G.cache_anchor_x = travel_anchor(G.x >> 4, G.cx);
    G.cache_anchor_y = travel_anchor(G.y >> 4, G.cy);
    if (RAPID_GRID) {
        /* The travel anchor is independent of the coverage shift.
           A 12-cell excursion plus at most two blocks of offset keeps
           the player in cells 4..59 without reloading on a turn. */
        G.cache_anchor_x = (G.x>>7)*8;
        G.cache_anchor_y = (G.y>>7)*8;
    }
    *(uint16_t *)0xb1fc = (uint16_t)G.cx * 64u + 32u;
    *(uint16_t *)0xb1fe = (uint16_t)G.cy * 64u + 32u;
    *(int16_t *)0xb1f0 = G.cx * 16;
    *(int16_t *)0xb1f2 = G.cy * 16;
    SVBK_REG = 7;
    uint16_t *resident = (uint16_t *)0xd900; /* Last block copied into each physical cache slot. */
    memcpy((void *)0xd890, cache_rows, (uint16_t)&cache_rows_end-(uint16_t)cache_rows);
    memset(empty,255,64);
    /* WRAM 7 D8E0..2 follows the copy kernel at D890. WALK_ACTIONS
       reclaims this scratch after the final row. Never overwrite a
       source before its last read. A vertical shift orders whole rows. */
    *(uint8_t *)0xd8e0u=(uint8_t)(dx*8);
    *(uint8_t *)0xd8e1u=slide ? (uint8_t)(dy*2) : 32;
    *(uint8_t *)0xd8e2u=slide && !dy && dx<0;
    /* Only a matching, completely prepared prefix can be consumed.
       A reversal, teleport or mission load falls back to live data. */
    uint8_t predicted=*(uint16_t *)0xd900u!=0xfefeu && LOOKAHEAD.level==G.mission+1 && LOOKAHEAD.bx==bx &&
        LOOKAHEAD.by==by && G.level.actions<=112 && RAPID_GRID;
    uint8_t rows=predicted && LOOKAHEAD.rows<=8 ? LOOKAHEAD.rows : 0;
    LOOKAHEAD.level=0;
    for (uint8_t row=0; row<8; ++row) {
        j=slide && dy<0 ? 7-row : row;
        poll_frame();
        int16_t y = by + j, left = bx < 0 ? -bx : 0;
        int16_t end = G.level.width - bx;
        uint8_t *dst = CACHE + ((uint16_t)j << 9);
        if (end > 8) end = 8;
        if (y < 0 || y >= G.level.height) end = 0;
        if (j<rows) {
            memcpy(ids,FORECAST_ROWS+16*j,16);
            scatter_cache_row(dst,resident+j*8);
            continue;
        }
        memset(ids,255,16);
        if (left < end) {
            uint16_t offset = ((uint16_t)y * G.level.width + bx + left) * 2;
            copy_rom(&G.level.index, offset, ids + left, (end-left)*2);
        }
        scatter_cache_row(dst,resident+j*8);
    }
    SVBK_REG = 7;
    G.near_actions = G.walk_actions = 0;
    for (i=next_near_action(0); i<G.level.actions; i=next_near_action(i+1)) {
        Action *a=&TRIGGERS[i];
        switch (a->type) {
        case 52: case 124: case 97: case 39:
            WALK_ACTIONS[G.walk_actions++] = i;
            break;
        case 2: case 4: case 5: case 8: case 22: case 35: case 36:
        case 16: case 76: case 82: case 86: case 88: case 90: case 91: case 98:
            if (a->tag) WALK_ACTIONS[G.walk_actions++] = i;
            break;
        case 1: case 26: case 27: case 28: case 31: case 32: case 33: case 34:
        case 7: case 9: case 11: case 18: case 20: case 23: case 51:
        case 62: case 63: case 70: case 103:
            NEAR_ACTIONS[G.near_actions++] = i;
            break;
        }
    }
    seal_cache();
    refresh_active();
    cache_sight_portals();
    cache_masked_faces();
}

void read_relief_tile(uint8_t id, uint8_t *pixels) BANKED;
void read_atlas_tile(uint8_t id, uint8_t *pixels) BANKED {
    if (view_mode==VIEW_SHARED && !geometry_only && read_shared_tile(id,pixels)) return;
    if (view_mode==VIEW_PROJECTED && !geometry_only &&
            ((uint8_t)(id-48)<32 || (uint8_t)(id-96)<32)) {
        read_wall_view(id,pixels);
        return;
    }
    if (CACHED_VIEW(view_mode) && !geometry_only && id>=128) {
        read_relief_tile(id,pixels);
        return;
    }
    /* Actors borrow bank-zero tiles. Rebuild their transparent background
       and restore retired slots from the same atlas loaded on the LCD. */
    if (view_mode && (uint8_t)(id - DEPTH_TILE_BASE) < 13)
        write_dither_tile(pixels, id - DEPTH_TILE_BASE);
    else if (view_mode && (uint8_t)(id-21) < 17) flat_sky_tile(id, pixels);
    else if (id < 160) copy_rom(&G.performance_atlas, (uint16_t)id << 4, pixels, 16);
    else copy_rom(&G.wall_edges, (uint16_t)(id - 160) << 4, pixels, 16);
}

void save_checkpoint(void) BANKED {
    /* The cache uses bank zero. Mission-start progress lives in a different bank. */
    volatile uint8_t *p = (uint8_t *)0xa000;
    uint8_t i, sum = 0;
    SWITCH_RAM(1);
    p[0] = 0;
    p[1] = G.mission;
    p[2] = G.hp;
    p[3] = G.armor;
    p[4] = G.owned | (BACKPACK ? 128 : 0);
    p[10] = BULLET_RESERVE;
    p[5] = G.weapon | (BLUE_ARMOR ? 128 : 0);
    for (i = 0; i < 3; ++i)
        p[6 + i] = G.ammo[i];
    for (i = 1; i < 9; ++i)
        sum += p[i];
    if (BACKPACK) sum += p[10];
    p[9] = sum ^ 0xa5;
    p[0] = 0xd6;
    SWITCH_RAM(0);
}
uint8_t load_checkpoint(void) BANKED {
    volatile uint8_t *p = (uint8_t *)0xa000;
    uint8_t i, sum = 0, n;
    SWITCH_RAM(1);
    for (i = 1; i < 9; ++i)
        sum += p[i];
    if (p[4] & 128) sum += p[10];
    if (p[0] != 0xd6 || p[9] != (uint8_t)(sum ^ 0xa5) || p[1] >= 9) {
        SWITCH_RAM(0);
        return 0;
    }
    n = p[1];
    G.hp = p[2];
    G.armor = p[3];
    BACKPACK = p[4] >> 7;
    BULLET_RESERVE = BACKPACK ? p[10] : 0;
    G.owned = p[4] & 63;
    G.weapon = p[5] & 127;
    BLUE_ARMOR = p[5] >> 7;
    for (i = 0; i < 3; ++i)
        G.ammo[i] = p[6 + i];
    SWITCH_RAM(0);
    start_level(n, 0);
    return 1;
}
