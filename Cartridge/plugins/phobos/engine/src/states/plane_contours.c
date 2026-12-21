#pragma bank 255
#include "doom.h"
#include "plane_projected.h"
#include "plane_memory.h"
#include "plane_flat_tiles.h"
#include "plane_palette.h"
#include "plane_floor_guard.h"
#include "ceiling_regions.h"
#include "plane_height_rows.inc"
#define FLAT_FACE_FIELDS
#define FLAT_FACE_LISTS
#include "flat_faces.h"

/* Geometry is shared with the column renderer. A material shader chooses the
   four-ink palette used by a mixed tile; it never selects map geometry. */
typedef struct { uint8_t high,low,solid_high,solid_low,mixed; } PlaneMaterialPair;
static const PlaneMaterialPair material_pairs[]={{1,6,9,14,6},{5,6,13,14,255},{2,5,12,13,255},{5,5,13,13,255}};
typedef struct { int32_t q,step;uint8_t start,end,flip,group; } FineEdge;
typedef PlaneFloorGroup FineGroup;
typedef char FineEdgeSize[(sizeof(FineEdge)==12) ? 1 : -1];
#define FINE_EDGES ((FineEdge *)0xa800u)
#define FINE_GROUPS ((FineGroup *)0xa980u)
#define FINE_COUNT (*(uint8_t *)0xa9c0u)
#define GROUP_COUNT (*(uint8_t *)0xa9c1u)
#define FINE_ACTIVE (*(uint8_t *)PLANE_FINE_ACTIVE_ADDR)
#define CUT_ROWS ((uint8_t *)0xaf00u)
#define CUT_FLAGS ((uint8_t *)0xaf40u)
#define PROJECT_Q (*(int32_t *)0xafd0u)
#define PROJECT_SHIFT (*(uint8_t *)0xafd4u)
#define PROJECT_INCREMENT (*(uint32_t *)0xafd8u)
#define CAMERA_ROLE (*(uint8_t *)0xafdcu)
#define LOW_SCALE (*(uint32_t *)0xafc8u)
#define PROJECT_ROWS ((uint8_t *)0xac00u)
#define RISER_BOTTOM ((uint8_t *)0xab80u)
#define HIGH_ATTR (*(uint8_t *)0xa9c2u)
#define LOW_ATTR (*(uint8_t *)0xa9c3u)
#define MIXED_ATTR (*(uint8_t *)0xa9c4u)
#define DRY_ROWS ((uint8_t *)0xae80u)
#define VALID_ROWS ((uint8_t *)0xaec0u)
#define RISER_ROWS ((uint8_t *)0xae90u)
#define RISER_BITS (*(uint16_t *)0xaf5cu)
#define RED_COMPLETE (*(uint8_t *)0xa9e4u)
#define RED_GROUPS (*(uint8_t *)0xa9e5u)
#define CEILING_HEIGHTS ((uint8_t *)0xa9c6u)
#define CEILING_GROUPS (*(uint8_t *)0xa9ceu)
#define FINE_WALKED (*(uint8_t *)0xa9cfu)
#define COMPLETE_GROUPS (*(uint8_t *)0xa9e6u)
#define HOST_MODE (*(uint8_t *)0xafddu)
#define FEATURE_SOLID (*(uint8_t *)0xafdeu)
/* Compaction-only scratch, before these bytes become pixel masks. */
#define PREPARED_RED_EXPECTED (*(uint8_t *)0xaeb8u)
#define PREPARED_RED_RETAINED (*(uint8_t *)0xaeb9u)
#define PREPARED_CEILING_INVALID (*(uint8_t *)0xaebau)
#define PREPARED_EXPECTED ((uint8_t *)0xaec0u)
#define PREPARED_RETAINED ((uint8_t *)0xaec8u)

void load_plane_tile(uint16_t cell) BANKED;
void publish_plane_tile(uint16_t cell) BANKED;

/* Match the later compacted groups before native columns consume their full
   floor streams. Unknown camera planes cannot seed a binary surface walk. */
void prepare_plane_floor_guards(void) BANKED {
    SWITCH_RAM(3);
    PLANE_GUARD_COUNT=255;
    memset(PLANE_GUARD_MASKS,0,20);
    memset(PLANE_GUARD_CAPS,0,160);
    uint8_t groups=0;
    if (PLANE_COUNT==64) goto invalid;
    if (geometry_only) goto done;
    for (uint8_t i=0;i<PLANE_COUNT;++i) {
        ProjectedPlane *p=PLANES+i;
        if (!p->floor || !p->priority) continue;
        Sector *near=SECT+p->near,*far=SECT+p->far,*own=SECT+G.zone;
        for (uint8_t material=0;material<3;++material) {
            const PlaneMaterialPair *pair=material_pairs+material;
            uint8_t flip=far->palette==pair->high;
            if (!((near->palette==pair->high && far->palette==pair->low) ||
                  (near->palette==pair->low && far->palette==pair->high))) continue;
            int8_t high=flip ? far->floor : near->floor;
            int8_t low=flip ? near->floor : far->floor;
            int16_t eye=(G.view_floor-high)*8+41;
            if (high<=low || eye<=0 || eye>128 ||
                !((own->palette==pair->high && own->floor==high) ||
                  (own->palette==pair->low && (own->floor==low ||
                   (material==2 && own->floor<low))))) continue;
            uint8_t group=0;
            while (group<groups && (PLANE_GUARD_GROUPS[group].high!=high ||
                   PLANE_GUARD_GROUPS[group].low!=low ||
                   PLANE_GUARD_GROUPS[group].material!=material)) ++group;
            if (group==groups) {
                if (group==8 || (material==2 && group>=7)) goto invalid;
                if (material==2) {
                    /* A distinct raised material has a finite host plane.
                       Insert that same-source region before its high surface. */
                    PLANE_GUARD_GROUPS[group].high=low;
                    PLANE_GUARD_GROUPS[group].low=high;
                    PLANE_GUARD_GROUPS[group].material=3;
                    group=++groups;
                }
                PLANE_GUARD_GROUPS[group].high=high;
                PLANE_GUARD_GROUPS[group].low=low;
                PLANE_GUARD_GROUPS[group].material=material;
                ++groups;
            }
            break;
        }
    }
done:
    PLANE_GUARD_COUNT=groups;
invalid:
    SWITCH_RAM(0);
}

/* Called after the column pass has rewound q to screen X0. Compact before
   actor projection reuses its scratch, and consume this data only once. */
void prepare_plane_contours(void) BANKED {
    FINE_ACTIVE=0;
    PLANE_PALETTE_SLOT=PLANE_PALETTE_NONE;
    SWITCH_RAM(3);
    PLANE_FINE_LEASE_KIND=PLANE_PALETTE_NONE;
    uint8_t source_count=PLANE_COUNT,count=0,groups=PLANE_GUARD_COUNT;
    PREPARED_RED_EXPECTED=PREPARED_RED_RETAINED=PREPARED_CEILING_INVALID=0;
    uint8_t *ceilings=(uint8_t *)0xaeb0u;
    memset(ceilings,255,8);
    memset(PREPARED_EXPECTED,0,16);
    FineGroup *prepared=(FineGroup *)0xae90u;
    if (geometry_only || groups>8 || source_count==64) { groups=0;goto done; }
    memcpy(prepared,PLANE_GUARD_GROUPS,3u*groups);
    for (uint8_t i=0;i<source_count;++i) {
        /* Native crossing scratch has expired; a fixed copy avoids placing
           the14-byte source record on the shared PCM/game stack. */
        ProjectedPlane *p=(ProjectedPlane *)0xae00u;
        *p=PLANES[i];
        Sector *near=SECT+p->near,*far=SECT+p->far;
        if (near->palette==2 || far->palette==2) ++PREPARED_RED_EXPECTED;
        uint8_t membership=0,flips=0,red=0;
        for (uint8_t group=0;group<groups;++group) {
            FineGroup *key=prepared+group;
            uint8_t material=key->material,flip;
            if (material==3) {
                uint8_t own_near=near->palette==5 && near->floor==key->high;
                uint8_t own_far=far->palette==5 && far->floor==key->high;
                if (own_near==own_far) continue;
                ++PREPARED_EXPECTED[group];
                Sector *other=own_near ? far : near;
                if (!((other->palette==5 && other->floor<key->high) ||
                      (other->palette==2 && other->floor==key->low))) continue;
                flip=own_far;
            } else {
                const PlaneMaterialPair *pair=material_pairs+material;
                flip=far->palette==pair->high;
                if (!((near->palette==pair->high && far->palette==pair->low) ||
                      (near->palette==pair->low && far->palette==pair->high))) continue;
                if ((flip ? far->floor : near->floor)!=key->high ||
                    (flip ? near->floor : far->floor)!=key->low) continue;
                ++PREPARED_EXPECTED[group];
            }
            if (!p->floor || !p->priority) continue;
            ++PREPARED_RETAINED[group];
            membership|=1u<<group;
            if (flip) flips|=1u<<group;
            if (material==2) {
                red=1;
                if ((near->light_ramp&SECTOR_CEILING_RED) &&
                    (far->light_ramp&SECTOR_CEILING_RED) && near->ceil==far->ceil &&
                    (near->light_ramp&3)!=(far->light_ramp&3) &&
                    (((far->light_ramp&3)>(near->light_ramp&3))==flip) &&
                    (ceilings[group]==255 || ceilings[group]==(uint8_t)near->ceil))
                    ceilings[group]=near->ceil;
                else PREPARED_CEILING_INVALID|=1u<<group;
            }
        }
        if (!membership) continue;
        if (count==32) goto overflow;
        FineEdge *edge=FINE_EDGES+count++;
        edge->q=p->q+p->step/4;edge->step=p->step/2;
        edge->start=p->start;edge->end=p->end;
        edge->flip=flips;edge->group=membership;
        if (red) ++PREPARED_RED_RETAINED;
        FINE_ACTIVE=1;
    }
    goto done;
overflow:
    FINE_ACTIVE=0;count=groups=0;
done:
    FINE_COUNT=count;GROUP_COUNT=groups;FINE_WALKED=0;HOST_MODE=FEATURE_SOLID=0;
    RED_COMPLETE=PREPARED_RED_EXPECTED && PREPARED_RED_EXPECTED==PREPARED_RED_RETAINED;
    RED_GROUPS=COMPLETE_GROUPS=0;
    CEILING_GROUPS=~PREPARED_CEILING_INVALID;
    memcpy(CEILING_HEIGHTS,ceilings,8);
    memcpy(FINE_GROUPS,prepared,3u*groups);
    if (groups!=PLANE_GUARD_COUNT) goto invalid_guards;
    memcpy(FINE_GUARD_MASKS,PLANE_GUARD_MASKS,20);
    memcpy(FINE_GUARD_CAPS,PLANE_GUARD_CAPS,160);
    FINE_GUARD_ACTIVE=0;
    for (uint8_t col=0;col<20;++col) FINE_GUARD_ACTIVE|=FINE_GUARD_MASKS[col];
    uint8_t red_blocked=0;
    for (uint8_t group=0;group<groups;++group) {
        if (PREPARED_EXPECTED[group] && PREPARED_EXPECTED[group]==PREPARED_RETAINED[group])
            COMPLETE_GROUPS|=1u<<group;
        if (prepared[group].material>=2 || !(FINE_GUARD_ACTIVE&(1u<<group))) continue;
        red_blocked=1;
        if (prepared[group].material==1) PLANE_FINE_LEASE_KIND=PLANE_PALETTE_REQUEST;
    }
    for (uint8_t group=0;group<groups;++group) {
        if (prepared[group].material<2 || !(FINE_GUARD_ACTIVE&(1u<<group))) continue;
        if (red_blocked || !RED_COMPLETE || !(COMPLETE_GROUPS&(1u<<group))) {
            FINE_GUARD_ACTIVE&=~(1u<<group);
            for (uint8_t col=0;col<20;++col) FINE_GUARD_MASKS[col]&=~(1u<<group);
        } else {
            PLANE_FINE_LEASE_KIND=PLANE_PALETTE_REQUEST_RED;
            if (prepared[group].material==2) RED_GROUPS|=1u<<group;
        }
    }
    PLANE_PALETTE_SLOT=PLANE_FINE_LEASE_KIND;
    if (!FINE_GUARD_ACTIVE) FINE_ACTIVE=0;
    SWITCH_RAM(0);
    return;
invalid_guards:
    FINE_ACTIVE=0;FINE_COUNT=GROUP_COUNT=0;
    SWITCH_RAM(0);
}

uint8_t plane_contours_active(void) BANKED { return FINE_ACTIVE; }

/* This only acknowledges an exact old background in this actual cell. A
   foreign saved background keeps its different lineage and is not adopted. */
static void rebase_feature_background(uint16_t cell,uint16_t old,uint16_t replacement) {
    uint8_t col=cell&31,row=cell>>5;
    if (col>=20 || row>=14 || PERF_TILES[cell]!=(uint8_t)old ||
        PERF_ATTR[cell]!=(uint8_t)(old>>8)) return;
    for (uint8_t slot=flat_face_first(col,3);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
        uint8_t record=*flat_face_field(slot,0);
        if ((record&15)!=row || (record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT))) continue;
        if (*flat_face_field(slot,3)==(uint8_t)old && *flat_face_field(slot,4)==(uint8_t)(old>>8)) {
            *flat_face_field(slot,3)=replacement;
            *flat_face_field(slot,4)=replacement>>8;
        }
    }
}

/* Remove a coarse red floor's whole-tile rounding only when every red
   contribution has a complete source contour and the entire column prefix
   is certified. This cosmetic gray underpaint grants no floor occlusion:
   VALID_ROWS remains the exact four-pixel high-plane mask. */
static void restore_feature_floor(void) {
    if (!RED_COMPLETE || !RED_GROUPS || PLANE_PALETTE_SLOT>=8 ||
        PLANE_FINE_LEASE_KIND!=PLANE_PALETTE_REQUEST_RED) return;
    flush_flat_face_writer(3);
    for (uint8_t col=0;col<20;++col) {
        if ((FINE_GUARD_MASKS[col]&RED_GROUPS)!=RED_GROUPS) continue;
        uint8_t complete=1;
        for (uint8_t group=0;group<GROUP_COUNT;++group)
            if ((RED_GROUPS&(1u<<group)) && FINE_GUARD_CAPS[col*8+group]!=255) complete=0;
        if (!complete) continue;
        for (uint8_t row=7;row<14;++row) {
            uint16_t cell=(uint16_t)row*32u+col;
            if (PERF_TILES[cell]!=1 || PERF_ATTR[cell]!=12) continue;
            rebase_feature_background(cell,0x0c01u,0x0d00u);
            PERF_TILES[cell]=0;PERF_ATTR[cell]=13;
        }
    }
}

/* A512-entry per-height table turns Q17 reciprocal depth into rounded LCD Y.
   The selected shift keeps the table's row quantization below one quarter of
   a pixel. Values nearer than the table saturate below the LCD. */
static uint8_t projected_row(void) NAKED {
    __asm
        ld hl,#0xafd0
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld b,(hl)
        inc l
        ld a,(hl)
        bit 7,a
        jr nz,51603$
        or a
        jr nz,51602$
        ld a,(#0xafd4)
        ld c,a
51600$:
        srl b
        rr d
        rr e
        dec c
        jr nz,51600$
        ld a,b
        or a
        jr nz,51602$
        ld a,d
        cp #2
        jr nc,51602$
        add #0xac
        ld h,a
        ld l,e
        ld a,(hl)
        ret
51602$:
        ld a,#255
        ret
51603$:
        xor a
        ret
    __endasm;
}

/* Keep the nineteen fractional bits in registers. The normalized increment
   advances less than one LCD row per table entry, so only one carry matters. */
static void build_projected_rows(void) NAKED {
    __asm
        ld hl,#0xac00
        ld de,#0
        ld b,#4
        ld c,#56
51610$:
        ld a,c
        ld (hl+),a
        push hl
        ld hl,#0xafd8
        ld a,(hl+)
        add e
        ld e,a
        ld a,(hl+)
        adc d
        ld d,a
        ld a,(hl)
        adc b
        ld b,a
        cp #8
        jr c,51611$
        sub #8
        ld b,a
        inc c
51611$:
        pop hl
        ld a,h
        cp #0xae
        jr nz,51610$
        ret
    __endasm;
}

static void prepare_height(uint16_t scale,uint8_t height,uint16_t drop) {
    /* Native floors/ceilings have eight-unit heights and a fixed41-unit
       eye. All32 reachable positive height residues have an exact ROM
       table. Other scales/heights retain the original arithmetic builder. */
    if (height<128 && ((height&7)==1 || (height&7)==7) &&
        scale==((uint16_t)height*320u)/3u) {
        uint8_t index=(height>>3)*2u+((height&7)==7);
        PROJECT_SHIFT=plane_height_row_shifts[index];
        /* Upper-bank reads mask PCM interrupts. Bound each window to64B. */
        uint16_t offset=(uint16_t)index<<9;
        uint8_t *dst=PROJECT_ROWS;
        do {
            copy_rom(&plane_height_rows_rom,offset,dst,64);
            offset+=64;dst+=64;
        } while (dst!=PROJECT_ROWS+512);
    } else {
        uint8_t shift=3;
        uint16_t normalized=scale;
        while (normalized<8192) { normalized<<=1;++shift; }
        PROJECT_SHIFT=shift;
        PROJECT_INCREMENT=(uint32_t)scale<<shift;
        build_projected_rows();
    }
    uint16_t increment=height+drop;
    LOW_SCALE=((uint32_t)increment*320u)/3u;
    uint16_t whole=increment/height,rest=increment%height;
    uint16_t y=0,error=0;
    for (uint8_t i=0;i<56;++i) {
        RISER_BOTTOM[i]=y>56 ? 112 : 56+y;
        y+=whole;error+=rest;
        if (error>=height) { error-=height;++y; }
    }
}

static uint8_t normalize_plane_cuts(uint8_t count) {
    /* Finite edges meeting at one vertex can exchange their order after
       reciprocal-depth quantization. Fold only an impossible reversed pair;
       a correctly ordered one-pixel floor interval must remain visible. */
    if (CAMERA_ROLE!=255) {
        uint8_t kept=0,state=CAMERA_ROLE;
        for (uint8_t i=0;i<count;++i) {
            uint8_t flag=CUT_FLAGS[i],row=CUT_ROWS[i];
            if (flag==state && i+1<count && flag!=CUT_FLAGS[i+1] &&
                row-CUT_ROWS[i+1]<=1) { ++i;continue; }
            CUT_ROWS[kept]=row;CUT_FLAGS[kept++]=flag;state=flag;
        }
        count=kept;
    }
    return count;
}

#include "plane_collect.inc"

static void clear_plane_masks(void) NAKED {
    __asm
        xor a
        ld hl,#0xae80
        .rept 32
            ld (hl+),a
        .endm
        ld hl,#0xaec0
        .rept 16
            ld (hl+),a
        .endm
        ret
    __endasm;
}

#include "plane_packed.inc"
static void paint_plane_tile(uint16_t cell,uint16_t dry,uint16_t valid) {
    if (!valid) return;
    /* A certified host surface already has its native horizontal atlas.
       Retain its depth shade and texture; repair only overwritten cells. */
    if (HOST_MODE && (PERF_ATTR[cell]&15)==13) return;
    uint16_t riser=RISER_BITS;
    uint8_t old=PERF_ATTR[cell];
    if (!riser && PERF_TILES[cell]==1 &&
        PLANE_FINE_LEASE_KIND!=PLANE_PALETTE_REQUEST_RED) {
        /* A pure floor has no retained wall detail. Include its unchanged
           outside pixels so a resident whole-tile pattern can represent it. */
        if (old==HIGH_ATTR) { dry|=~valid;valid=65535u; }
        else if (old==LOW_ATTR) { dry&=valid;valid=65535u; }
    }
    if (FEATURE_SOLID && dry==65535u) {
        /* Monochrome source-light contrast uses the leased ink3. The
           ordinary red resident tile belongs to the original world ramp. */
        write_packed_plane(65535u,65535u);
        publish_plane_tile(cell);
        return;
    }
    if (dry==65535u || (!dry && valid==65535u && !riser)) {
        if (PERF_TILES[cell]==(HOST_MODE ? 0 : 1) && old==(dry ? HIGH_ATTR : LOW_ATTR)) return;
        PERF_TILES[cell]=HOST_MODE ? 0 : 1;PERF_ATTR[cell]=dry ? HIGH_ATTR : LOW_ATTR;
        return;
    }
    if (valid==65535u && !riser && try_static_plane(cell,dry)) return;
    if (valid!=65535u) {
        uint8_t attr=PERF_ATTR[cell];
        *(uint8_t *)0xaf56=(attr&15)==HIGH_ATTR ? 2 : (attr&7)!=MIXED_ATTR;
        load_plane_tile(cell);
        if (!plane_background_compatible(valid,(attr&15)|(MIXED_ATTR==6 ? 128 : 0))) {
            /* This tile retains a wall/ceiling whose retained colors would merge into
               the new horizontal planes. Keep the native tile and do
               not let an unpublished floor hide its queued partial faces. */
            uint8_t band=*(uint8_t *)0xaf62u;
            VALID_ROWS[band]=VALID_ROWS[band+8]=0;
            return;
        }
        remap_plane_background((attr&15)|(MIXED_ATTR==6 ? 128 : 0));
        *(uint8_t *)0xaf56=0;
    }
    write_packed_plane(HOST_MODE ? 0 : dry,valid);
    publish_plane_tile(cell);
}
#include "plane_dispatch.inc"
#include "plane_half.inc"


/* Exact saturated quotient: six greedy bits cover min(scale/depth,63).
   Only values0..56 remain unsaturated. AFC8..CB=scale, AFCC..CE=shifted
   divisor, AFCF=quotient, AFD5=bit count. DE=depth, returnA=LCDrow. */
static uint8_t low_plane_minimum(uint16_t depth) NAKED {
 depth;
 __asm
    ld a,d
    or e
    jp z,55309$
    ld b,#0
    .rept 5
        sla e
        rl d
        rl b
    .endm
    ld hl,#0xafcc
    ld a,e
    ld (hl+),a
    ld a,d
    ld (hl+),a
    ld a,b
    ld (hl+),a
    xor a
    ld (hl),a
    ld a,#6
    ld (#0xafd5),a
    ld hl,#0xafc8
    ld a,(hl+)
    ld c,a
    ld a,(hl+)
    ld b,a
    ld a,(hl+)
    ld e,a
    ld d,(hl)
55300$:
    ld a,d
    or a
    jr nz,55303$
    ld hl,#0xafce
    ld a,e
    cp (hl)
    jr c,55304$
    jr nz,55303$
    dec l
    ld a,b
    cp (hl)
    jr c,55304$
    jr nz,55303$
    dec l
    ld a,c
    cp (hl)
    jr c,55304$
55303$:
    ld hl,#0xafcc
    ld a,c
    sub (hl)
    ld c,a
    inc l
    ld a,b
    sbc (hl)
    ld b,a
    inc l
    ld a,e
    sbc (hl)
    ld e,a
    ld a,d
    sbc #0
    ld d,a
    scf
    jr 55305$
55304$:
    or a
55305$:
    ld hl,#0xafcf
    rl (hl)
    dec l
    srl (hl)
    dec l
    rr (hl)
    dec l
    rr (hl)
    ld hl,#0xafd5
    dec (hl)
    jr nz,55300$
    ld a,(#0xafcf)
    cp #57
    jr nc,55309$
    or a
    jr z,55308$
    add #55
    ret
55308$:
    ld a,#56
    ret
55309$:
    ld a,#112
    ret
 __endasm;
}


/* A successful fine publication may change a dynamic tile ID. The caller
   captured old from this same cell before painting; only that exact saved
   lineage follows the new published cell. No visibility flag is acquired. */
static void rebase_published_feature(uint16_t cell,uint16_t old,uint16_t replacement) {
    if (old==replacement || PERF_TILES[cell]!=(uint8_t)replacement ||
        PERF_ATTR[cell]!=(uint8_t)(replacement>>8)) return;
    uint8_t col=cell&31,row=cell>>5;
    for (uint8_t slot=flat_face_first(col,3);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
        uint8_t record=*flat_face_field(slot,0);
        if ((record&15)!=row || (record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT))) continue;
        if (*flat_face_field(slot,3)==(uint8_t)old && *flat_face_field(slot,4)==(uint8_t)(old>>8)) {
            *flat_face_field(slot,3)=replacement;
            *flat_face_field(slot,4)=replacement>>8;
        }
    }
}

/* A queued wall may still consume this background later. Only matching
   saved lineage allows a ceiling refinement to become its new background. */
static uint8_t feature_ceiling_background(uint16_t cell,uint16_t old) {
    uint8_t col=cell&31,row=cell>>5;
    for (uint8_t slot=flat_face_first(col,3);slot<FLAT_FACE_SLOTS;slot=flat_face_next(slot,3)) {
        uint8_t record=*flat_face_field(slot,0);
        if ((record&15)!=row) continue;
        if ((record&(FLAT_FACE_CONSUMED|FLAT_FACE_CONFLICT)) ||
            *flat_face_field(slot,3)!=(uint8_t)old ||
            *flat_face_field(slot,4)!=(uint8_t)(old>>8)) return 0;
    }
    return 1;
}

static uint8_t reverse_rows(uint8_t value) {
    value=((value&85u)<<1)|((value>>1)&85u);
    value=((value&51u)<<2)|((value>>2)&51u);
    return (value<<4)|(value>>4);
}

/* Each completed walk leaves q advanced by forty half-columns. An edge
   shared by a host and feature region is rewound once before its next walk. */
static void prepare_fine_walk(uint8_t group) NAKED {
    group;
    __asm
        ld b,a
        ld a,#1
        inc b
55700$:
        dec b
        jr z,55701$
        add a,a
        jr 55700$
55701$:
        ld (#0xafc0),a
        ld a,(#0xa9cf)
        or a
        ret z
        ld (#0xafc1),a
        ld a,(#0xa9c0)
        or a
        ret z
        ld (#0xafc2),a
        ld hl,#0xa800
55702$:
        push hl
        ld de,#11
        add hl,de
        ld b,(hl)
        ld a,(#0xafc0)
        and b
        jr z,55709$
        ld a,(#0xafc1)
        and b
55709$:
        pop hl
        jp z,55708$
        push hl
        ld de,#4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        .rept 3
            sla e
            rl d
            rl c
            rl b
        .endm
        ld hl,#0xafd0
        ld a,e
        ld (hl+),a
        ld a,d
        ld (hl+),a
        ld a,c
        ld (hl+),a
        ld (hl),b
        .rept 2
            sla e
            rl d
            rl c
            rl b
        .endm
        ld hl,#0xafd0
        ld a,e
        add (hl)
        ld e,a
        inc hl
        ld a,d
        adc (hl)
        ld d,a
        inc hl
        ld a,c
        adc (hl)
        ld c,a
        inc hl
        ld a,b
        adc (hl)
        ld b,a
        pop hl
        ld a,(hl)
        sub e
        ld (hl+),a
        ld a,(hl)
        sbc d
        ld (hl+),a
        ld a,(hl)
        sbc c
        ld (hl+),a
        ld a,(hl)
        sbc b
        ld (hl+),a
        ld de,#8
        add hl,de
        jr 55710$
55708$:
        ld de,#12
        add hl,de
55710$:
        ld a,(#0xafc2)
        dec a
        ld (#0xafc2),a
        jp nz,55702$
        ret
    __endasm;
}

/* Same finite source region, viewed on a same-height lit ceiling. Its Y
   projection mirrors the horizontal-plane projection around the horizon.
   Actual ceiling writer intervals certify ownership; a full floor-prefix
   guard additionally excludes raised floors with coincident gray pixels. */
void paint_feature_ceilings(void) BANKED {
    if (!RED_GROUPS || PLANE_FINE_LEASE_KIND!=PLANE_PALETTE_REQUEST_RED ||
        PLANE_PALETTE_SLOT>=8) return;
    HIGH_ATTR=12;LOW_ATTR=13;MIXED_ATTR=PLANE_PALETTE_SLOT;
    FEATURE_SOLID=view_mode==VIEW_DITHERED;
    for (uint8_t group=0;group<GROUP_COUNT;++group) {
    if (!(FINE_WALKED&(1u<<group)) || !(RED_GROUPS&(1u<<group)) || !(CEILING_GROUPS&(1u<<group)) || CEILING_HEIGHTS[group]==255 ||
        CEILING_HEIGHTS[group]!=feature_ceiling_height()) continue;
    int16_t delta=(int16_t)(int8_t)CEILING_HEIGHTS[group]*8-(G.view_floor*8+41);
    if (delta<=0 || delta>128) continue;
    prepare_fine_walk(group);
    HOST_MODE=0;
    Sector *own=SECT+G.zone;
    CAMERA_ROLE=own->palette==2 && own->floor==FINE_GROUPS[group].high ? 1 : 0;
    uint8_t height=delta;
    prepare_height(((uint16_t)height*320u)/3u,height,0);
    for (uint8_t col=0;col<20;++col) {
        clear_plane_masks();
        for (uint8_t half=0;half<2;++half) {
            uint8_t count=collect_cuts(group,col*8+2+half*4);
            fill_plane_half(((uint16_t)count<<8)|half*8,56);
        }
        if ((FINE_GUARD_MASKS[col]&RED_GROUPS)!=RED_GROUPS) continue;
        uint8_t complete=1;
        for (uint8_t g=0;g<GROUP_COUNT;++g)
            if ((RED_GROUPS&(1u<<g)) && FINE_GUARD_CAPS[col*8+g]!=255) complete=0;
        if (!complete) continue;
        uint16_t bounds=read_feature_ceiling_bounds(col);
        if (bounds==65535u) continue;
        uint8_t lo=bounds,hi=bounds>>8;
        for (uint8_t row=0;row<7;++row) {
            uint8_t top=row*8,bottom=top+8;
            if (lo>=bottom || hi<=top) continue;
            uint8_t first=lo>top ? lo-top : 0,last=hi<bottom ? hi-top : 8;
            uint8_t clip=(uint8_t)((255u<<first)&(255u>>(8-last)));
            uint16_t dry=(uint16_t)(reverse_rows(DRY_ROWS[6-row])&clip)|
                ((uint16_t)(reverse_rows(DRY_ROWS[14-row])&clip)<<8);
            if (!dry) continue;
            uint16_t cell=(uint16_t)row*32u+col;
            /* Queued walls will compose later. A resident neutral shade
               and the writer certificate cannot grant ownership to a wall. */
            if ((PERF_ATTR[cell]&15)!=13 || PERF_TILES[cell]>31) continue;
            uint16_t old=PERF_TILES[cell]|((uint16_t)PERF_ATTR[cell]<<8);
            if (!feature_ceiling_background(cell,old)) continue;
            RISER_BITS=0;
            *(uint8_t *)0xaf62u=row;
            paint_plane_tile(cell,dry,dry);
            uint16_t published=PERF_TILES[cell]|((uint16_t)PERF_ATTR[cell]<<8);
            rebase_published_feature(cell,old,published);
        }
        if (!(col&3)) poll_controls();
    }
    }
    FEATURE_SOLID=0;
}

/* The caller owns SRAM3 and the view's WRAM bank throughout composition. */
void paint_plane_contours(void) BANKED {
    memset(FLAT_FACE_FLOOR_MASKS,0,80);
    if (!FINE_ACTIVE) return;
    FINE_ACTIVE=0;
    restore_feature_floor();
    for (uint8_t group=0;group<GROUP_COUNT;++group) {
        if (!(FINE_GUARD_ACTIVE&(1u<<group))) continue;
        FineGroup *surface=FINE_GROUPS+group;
        const PlaneMaterialPair *pair=material_pairs+surface->material;
        if (pair->mixed==255 && PLANE_PALETTE_SLOT>=8) continue;
        HIGH_ATTR=pair->solid_high;LOW_ATTR=pair->solid_low;
        MIXED_ATTR=pair->mixed==255 ? PLANE_PALETTE_SLOT : pair->mixed;
        HOST_MODE=surface->material==3;
        FEATURE_SOLID=surface->material==2 && view_mode==VIEW_DITHERED;
        Sector *own=SECT+G.zone;
        CAMERA_ROLE=HOST_MODE ? (own->palette==5 && own->floor==surface->high ? 1 : 0) :
            own->palette==pair->high && own->floor==surface->high ? 1 :
            own->palette==pair->low && (own->floor==surface->low ||
            (surface->material==2 && own->floor<surface->low)) ? 0 : 255;
        if (CAMERA_ROLE==255) continue;
        uint8_t height=(G.view_floor-surface->high)*8+41;
        uint16_t scale=((uint16_t)height*320u)/3u;
        prepare_fine_walk(group);
        prepare_height(scale,height,HOST_MODE ? 0 : (uint16_t)(surface->high-surface->low)*8);
        for (uint8_t col=0;col<20;++col) {
            clear_plane_masks();
            for (uint8_t half=0;half<2;++half) {
                uint8_t count=collect_cuts(group,col*8+2+half*4);
                if (!(FINE_GUARD_MASKS[col]&(1u<<group))) continue;
                uint16_t depth=G.depth[col*2+half];
                uint8_t cap=FINE_GUARD_CAPS[col*8+group];
                /* A later unrelated floor cannot invalidate the proven
                   near shoreline. Project each plane against its prefix
                   bound, while retaining any nearer opaque wall stop. */
                if (cap!=255 && depth>((uint16_t)cap<<2))
                    depth=(uint16_t)cap<<2;
                uint16_t row=depth ? 55+scale/depth : 112;
                uint8_t minimum=row<56 ? 56 : row>112 ? 112 : row;
                fill_plane_half(((uint16_t)count<<8)|half*8,minimum);
                if (surface->material<2)
                    clip_wet_plane_half(((uint16_t)low_plane_minimum(depth)<<8)|half*8);
            }
            if (pair->mixed==255) {
                /* Retain the original vertical-wall shader. This material
                   pass owns only the actual high/low horizontal surfaces. */
                for (uint8_t i=0;i<16;++i) {
                    VALID_ROWS[i]&=~RISER_ROWS[i];
                    if (surface->material>=2) VALID_ROWS[i]&=DRY_ROWS[i];
                    DRY_ROWS[i]&=VALID_ROWS[i];
                    RISER_ROWS[i]=0;
                }
            }
            dispatch_plane_column(col);
            clip_flat_faces_to_planes(col,scale);
            if (!(col&3)) poll_controls();
        }
        FINE_WALKED|=1u<<group;
    }
    HOST_MODE=FEATURE_SOLID=0;
}
