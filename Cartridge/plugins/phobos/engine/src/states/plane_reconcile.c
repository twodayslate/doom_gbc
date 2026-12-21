#pragma bank 255
#include "doom.h"
#include "plane_memory.h"
#include "flat_faces.h"
#include "plane_floor_guard.h"
#include "opaque_memory.h"
#include "sin128.inc"

uint8_t collect_plane_crossings(void) BANKED;


/* A ray cache remains a grid traversal. Rebuild only its working floor list,
   replacing irregular grid crossings with finite original-map crossings.
   The painter and all its live-height/visibility rules remain shared. */
#define FLOOR_RECORDS ((uint8_t *)0xc0c0u)
#define FLOOR_BYTES (*(uint8_t *)0xc0b0u)
#define FLOOR_TAIL (*(uint8_t *)0xc0b2u)
#define EXACT_DEPTH ((uint8_t *)PLANE_EXACT_DEPTH_ADDR)
#define GRID_DEPTH ((uint8_t *)PLANE_GRID_DEPTH_ADDR)
#define OPAQUE_DEPTH (*(uint8_t *)PLANE_OPAQUE_DEPTH_ADDR)
#define EVENTS ((uint8_t *)0xae00u)
#define ORIGINAL ((uint8_t *)0xae80u)
#define REPLACED ((uint8_t *)0xaeadU)
#define ORIGINAL_COUNT (*(uint8_t *)0xaebcu)
#define ORIGINAL_TAIL (*(uint8_t *)0xaebdu)
#define EVENT_COUNT (*(uint8_t *)0xaf80u)
#define GRID_INDEX (*(uint8_t *)0xaf81u)
#define EVENT_INDEX (*(uint8_t *)0xaf82u)
#define OUTPUT_COUNT (*(uint8_t *)0xaf83u)
#define CURRENT (*(uint8_t *)0xaf84u)

/* The native list contains at most fifteen three-byte records. A bounded
   table avoids the compiler's general integer divider in every column. */
static const uint8_t floor_record_counts[46]={
    0,0,0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,
    6,6,6,7,7,7,8,8,8,9,9,9,10,10,10,11,11,11,
    12,12,12,13,13,13,14,14,14,15
};

/* SRAM3 is already mapped while staging. Read the shared canonical pair
   directory directly, without a ROM-bank call or two extra SRAM switches.
   Directory offsets are16-bit; each sorted adjacency list has <256 entries. */
static uint8_t floor_pair_present(uint16_t sectors) NAKED {
    sectors;
    __asm
        ld a,(#0xae78)
        cp e
        jp z,51501$
        jp c,51501$
        ld b,d
        ld c,e
        ld a,e
        srl a
        srl a
        srl a
        srl a
        srl a
        add a
        ld l,a
        ld h,#0xb0
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        ld a,c
        inc a
        srl a
        srl a
        srl a
        srl a
        srl a
        add a
        ld l,a
        ld h,#0xb0
        ld e,(hl)
        inc hl
        ld d,(hl)
        push de
        ld a,(#0xae78)
        srl a
        srl a
        srl a
        srl a
        srl a
        inc a
        add a
        add c
        ld l,a
        ld h,#0xb0
        jr nc,51503$
        inc h
51503$:
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ld a,d
        add l
        ld l,a
        jr nc,51504$
        inc h
51504$:
        ld a,l
        ld (#0xaf6e),a
        pop hl
        ld a,e
        add l
        ld l,a
        jr nc,51505$
        inc h
51505$:
        ld e,l
        ld d,h
        ld a,(#0xaf6e)
        sub e
        ld c,a
        ld hl,#0xae72
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ld a,h
        add #0xb0
        ld h,a
        add hl,de
51500$:
        ld a,c
        or a
        jr z,51501$
        ld a,(hl+)
        cp b
        jr z,51502$
        jr nc,51501$
        dec c
        jr 51500$
51501$:
        xor a
        ret
51502$:
        ld a,#1
        ret
    __endasm;
}

/* Sector row pointers address the column renderer's ROM bank. A banked
   crest helper must copy that byte explicitly rather than dereference the
   pointer while its own code bank is mapped. */
static uint8_t projection_table_bank(void) NAKED {
    __asm
        .globl b_draw_native_columns
        ld a,#b_draw_native_columns
        ret
    __endasm;
}

/* Floor contours and actors share the same crest list. A wall behind a
   downward-facing edge must obey that foreground silhouette as well. */
void record_plane_crest(void) BANKED {
    uint8_t row=*(uint8_t *)0xc0b4u,z=*(uint8_t *)PLANE_CURRENT_DEPTH_ADDR;
    if (row>=112 || !z) return;
    uint8_t index=*(uint8_t *)PLANE_RECORD_CURSOR_ADDR-PLANE_RECORD_CURSOR_BASE;
    if (index>=15 || 3u*index>=FLOOR_BYTES) return;
    uint8_t near=FLOOR_RECORDS[3u*index+1];
    uint8_t far=3u*(index+1)<FLOOR_BYTES ? FLOOR_RECORDS[3u*index+4] : FLOOR_TAIL;
    uint8_t support=((uint8_t *)0xd800u)[near];
    uint8_t other=((uint8_t *)0xd800u)[far];
    if (support<other && EXACT_DEPTH[index]) {
        /* Source edges provide the same raised-face cap as native portals.
           Their plane may lie just past the raster cell's entry point. */
        uint16_t table=((uint8_t *)0xda00u)[far] |
            ((uint16_t)((uint8_t *)0xdb00u)[far]<<8);
        Rom source={projection_table_bank(),(const uint8_t *)table};
        copy_rom(&source,*(uint8_t *)0xffb4u,&row,1);
        row=((uint8_t *)0xb200u)[row];
        support=other;
        if (row<=*(uint8_t *)0xc0bau) {
            if (row) --row;
            support=255;
        }
        if (row>=112) return;
    } else if (support<=other ||
        ((int16_t)support-128)*8>=(int16_t)G.view_floor*8+41) return;
    uint8_t col=*(uint8_t *)0xffa8u,previous=SVBK_REG;
    SVBK_REG=7;
    uint8_t count=((uint8_t *)0xd3c0u)[col];
    uint8_t *cuts=(uint8_t *)0xd280u+16u*col;
    uint8_t *floors=(uint8_t *)0xd540u+8u*col;
    for (uint8_t i=0;i<count;++i)
        if (cuts[2u*i]==z && cuts[2u*i+1]==row && floors[i]==support) goto done;
    if (count<8) {
        cuts[2u*count]=z;cuts[2u*count+1]=row;floors[count]=support;
        ((uint8_t *)0xd3c0u)[col]=count+1;
        *(uint8_t *)0xce04u=1;
    }
done:
    SVBK_REG=previous;
}

uint8_t plane_wall_bottom(RayHit *hit,uint16_t span) BANKED {
    *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
    if (hit==(RayHit *)0xd407u) {
        *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=1;
    } else if (hit==(RayHit *)0xd400u && (OPAQUE_WORK_FLAGS&OPAQUE_PENDING)) {
        /* Portal queries reuse the staged bytes. Restore the separately
           retained finite solid descriptor for this actual opaque offer. */
        SWITCH_RAM(3);
        if (OPAQUE_HIT_STATE==2 && OPAQUE_HIT_BEARING==*(uint8_t *)0xffb5u) {
            *(uint8_t *)PLANE_SOURCE_LOWER_MATERIAL_ADDR=OPAQUE_HIT_MATERIAL;
            *(uint8_t *)PLANE_SOURCE_LOWER_ANCHOR_ADDR=OPAQUE_HIT_ANCHOR;
            *(uint8_t *)PLANE_SOURCE_AXIS_ADDR=OPAQUE_HIT_AXIS;
            *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=2;
        }
        SWITCH_RAM(0);
    } else {
        *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR&=15;
        *(uint16_t *)PLANE_SOURCE_ID_ADDR=65535u;
    }
    uint8_t col=*(uint8_t *)0xffa8u,support,self=0;
    uint16_t depth;
    if (hit==(RayHit *)0xd407u) {
        uint8_t near=*(uint8_t *)0xd40eu,far=*(uint8_t *)0xd40fu;
        support=((uint8_t *)0xd800u)[near];
        if (((uint8_t *)0xd800u)[far]<support) support=((uint8_t *)0xd800u)[far];
        depth=(uint16_t)*(uint8_t *)0xce03u*4u;
    } else {
        /* Solid and coarse faces have their own sector and full projected
           depth. CE03 still describes the last portal on these paths. */
        uint8_t sector=hit ? hit->sector : *(uint8_t *)0xd404u;
        support=((uint8_t *)0xd800u)[sector];
        depth=G.depth[2u*col];
        *(uint8_t *)0xce03u=depth>1020u ? 255 : depth>>2;
        /* A closed source sector supplies both a crest and its opaque face.
           The native cell entry can project that same face slightly farther
           away. Do not let its own cap erase it inside the cell-diagonal
           uncertainty already allowed by source reconstruction. Ownership
           and live closure distinguish this from a real foreground floor. */
        if (*(uint8_t *)0xce04u && depth<=1044u) {
            uint8_t count=floor_record_counts[FLOOR_BYTES];
            for (uint8_t i=0;i<count;++i) {
                uint8_t z=EXACT_DEPTH[i];
                if (!z) continue;
                uint8_t near=FLOOR_RECORDS[3u*i+1];
                /* Reconstruction joins adjacent equal floor planes. Walls
                   run with SRAM0 mapped, so compare that same paving/light
                   key without changing the caller's SRAM selection. */
                if (near!=sector &&
                    (((uint8_t *)0xd800u)[near]!=support ||
                     ((uint8_t *)0xb600u)[near]!=((uint8_t *)0xb600u)[sector])) continue;
                uint16_t source_depth=(uint16_t)z*4u;
                if (source_depth>=depth || depth-source_depth>24u) continue;
                uint8_t far=i+1<count ? FLOOR_RECORDS[3u*i+4] : FLOOR_TAIL;
                if (((uint8_t *)0xd800u)[far]>=((uint8_t *)0xd900u)[far]) {
                    self=z;
                    break;
                }
            }
        }
    }
    uint8_t row=112;
    if (*(uint8_t *)0xce04u) {
        uint8_t previous=SVBK_REG;
        SVBK_REG=7;
        uint8_t count=((uint8_t *)0xd3c0u)[col];
        uint8_t *cuts=(uint8_t *)0xd280u+16u*col;
        uint8_t *floors=(uint8_t *)0xd540u+8u*col;
        for (uint8_t i=0;i<count;++i)
            if (!(floors[i]==255 && cuts[2u*i]==self) &&
                (uint16_t)cuts[2u*i]*4u<depth && cuts[2u*i+1]<row && support<floors[i])
                row=cuts[2u*i+1];
        SVBK_REG=previous;
    }
    /* Queued sub-tile faces must see every nearer wall, including spans
       whose native tile count subsequently rounds to zero. */
    uint8_t top=span,bottom=span>>8;
    if (top<*(uint8_t *)0xff9du) top=*(uint8_t *)0xff9du;
    if (bottom>*(uint8_t *)0xff9eu) bottom=*(uint8_t *)0xff9eu;
    if (bottom>row) bottom=row;
    clip_flat_face_span(top|((uint16_t)bottom<<8));
    return row;
}

/* The marcher intentionally omits sector changes with an identical floor.
   Join those aliases by their live floor and paving/light, not sector ID. */
static uint8_t same_floor(uint8_t near, uint8_t far) {
    if (near==far) return 1;
    if (((uint8_t *)0xd800u)[near]!=((uint8_t *)0xd800u)[far]) return 0;
    SWITCH_RAM(0);
    uint8_t same=((uint8_t *)0xb600u)[near]==((uint8_t *)0xb600u)[far];
    SWITCH_RAM(3);
    return same;
}

/* The fine shader owns only the initial two-plane prefix. Inspect both
   endpoints of every retained native and finite-source candidate, including
   disconnected candidates, so a third live plane cannot be extrapolated
   across. Binary-only order ambiguities remain with the fine cut normalizer. */
static uint8_t guard_owns_sector(uint8_t id,const PlaneFloorGroup *key) {
    if (id>=G.level.sectors) return 0;
    Sector *sector=SECT+id;
    /* A closed terminal has no horizontal surface behind its opaque wall. */
    if (sector->floor>=sector->ceil) return 1;
    /* A one-sided material mask does not repaint any lower gray plane.
       Higher or unrelated planes still cap the certified visible prefix. */
    if (key->material==3)
        return (sector->floor==key->low && sector->palette==2) ||
               (sector->floor<=key->high && sector->palette==5);
    if (key->material==2)
        return (sector->floor==key->high && sector->palette==2) ||
               (sector->floor<=key->low && sector->palette==5);
    return (sector->floor==key->high && sector->palette==(key->material ? 5 : 1)) ||
           (sector->floor==key->low && sector->palette==6);
}
static void record_floor_guard(void) {
    uint8_t mask=0,col=*(uint8_t *)0xffa8u;
    uint8_t probe=*(uint8_t *)0xce05u;
    uint8_t end=col+(probe ? 1 : POST_WIDTH);
    if (end<=col) end=col+1;
    if (end>20) end=20;
    if (PLANE_GUARD_COUNT>8 || ORIGINAL_COUNT>=15 ||
        OUTPUT_COUNT>=15 || EVENT_COUNT>=32) {
        for (uint8_t lane=col;lane<end;++lane) {
            PLANE_GUARD_MASKS[lane]=0;
            memset(PLANE_GUARD_CAPS+8u*lane,0,8);
        }
        goto done;
    }
    for (uint8_t group=0;group<PLANE_GUARD_COUNT;++group) {
        PlaneFloorGroup *key=PLANE_GUARD_GROUPS+group;
        uint8_t cap=255;
        if (!guard_owns_sector(*(uint8_t *)0xff9au,key) ||
            (ORIGINAL_COUNT && !guard_owns_sector(ORIGINAL[1],key))) cap=0;
        for (uint8_t i=0;i<ORIGINAL_COUNT && cap;++i) {
            uint8_t z=GRID_DEPTH[i];
            if (z>OPAQUE_DEPTH) continue;
            uint8_t near=ORIGINAL[3u*i+1];
            uint8_t far=i+1<ORIGINAL_COUNT ? ORIGINAL[3u*i+4] : ORIGINAL_TAIL;
            if (!guard_owns_sector(near,key) || !guard_owns_sector(far,key)) {
                uint8_t before=z ? z-1 : 0;
                if (before<cap) cap=before;
            }
        }
        for (uint8_t i=0;i<EVENT_COUNT && cap;++i) {
            uint8_t z=EVENTS[3u*i+2];
            /* Zero-depth pairs were explicitly canceled by the merge. */
            if (!z || (z>OPAQUE_DEPTH && z-OPAQUE_DEPTH>6)) continue;
            if (!guard_owns_sector(EVENTS[3u*i],key) ||
                !guard_owns_sector(EVENTS[3u*i+1],key)) {
                /* Source depths use floor(8192 / (q >> 4)). Account for
                   that reciprocal-index truncation before certifying a
                   foreground prefix; z-1 alone can lie beyond the edge. */
                uint8_t margin=1+(((uint16_t)z*z)>>13);
                uint8_t before=z>margin ? z-margin : 0;
                if (before<cap) cap=before;
            }
        }
        for (uint8_t lane=col;lane<end;++lane) {
            uint8_t *dest=PLANE_GUARD_CAPS+8u*lane+group;
            if (!probe || cap<*dest) *dest=cap;
        }
        if (cap) mask|=1u<<group;
    }
    for (;col<end;++col) {
        if (probe) PLANE_GUARD_MASKS[col]&=mask;
        else PLANE_GUARD_MASKS[col]=mask;
    }
done:
    __asm .globl _plane_floor_guard_recorded
        _plane_floor_guard_recorded::
    __endasm;
}

void reconcile_plane_crossings(void) BANKED {
    /* Close-wall projection can adjust the coarse terminal after its first
       source commit. Restore the same exact hit before floor clipping. */
    finalize_opaque_hit();
    uint8_t count=floor_record_counts[FLOOR_BYTES];
    /* These estimates order retained grid events only. Their visible depth
       still comes from the original axial/perf_z projection in the painter. */
    uint8_t cosine=sin128[(uint8_t)(*(uint8_t *)0xffb5u-G.yaw+64)];
    for (uint8_t i=0;i<count;++i) {
        uint8_t axis=FLOOR_RECORDS[3*i+2],z;
        if ((axis&128)==*(uint8_t *)0xc0bcu) {
            z=*(uint8_t *)0xc0bdu-(uint8_t)(axis<<2);
            if (!*(uint8_t *)0xc0beu) z=-z;
        } else z=((uint16_t)FLOOR_RECORDS[3*i]*cosine+32)>>6;
        GRID_DEPTH[i]=z;
    }
    OPAQUE_DEPTH=*(uint8_t *)0xd406u ? 255 :
        ((uint16_t)*(uint8_t *)0xd402u*cosine+32)>>6;
    SWITCH_RAM(3);
    if ((OPAQUE_WORK_FLAGS&OPAQUE_PENDING) && OPAQUE_HIT_STATE==2)
        OPAQUE_DEPTH=*(uint8_t *)0xffd6u;
    PLANE_GUARD_AMBIGUOUS=0;
    ORIGINAL_COUNT=count;
    ORIGINAL_TAIL=FLOOR_TAIL;
    memcpy(ORIGINAL,FLOOR_RECORDS,FLOOR_BYTES);
    for (uint8_t i=0;i<count;++i) {
        uint8_t near=ORIGINAL[3*i+1];
        uint8_t far=i+1<count ? ORIGINAL[3*i+4] : ORIGINAL_TAIL;
        REPLACED[i]=floor_pair_present(near|((uint16_t)far<<8));
    }
    SWITCH_RAM(0);
    count=collect_plane_crossings();
    SWITCH_RAM(3);
    EVENT_COUNT=count;
    /* At most 32 finite intersections. Insertion sorting also keeps the
       two sides of a thin wedge in their actual front-to-back order. */
    for (uint8_t i=1;i<count;++i) {
        uint8_t near=EVENTS[3*i],far=EVENTS[3*i+1],z=EVENTS[3*i+2];
        uint8_t j=i;
        while (j && EVENTS[3*j-1]>z) {
            EVENTS[3*j]=EVENTS[3*j-3];
            EVENTS[3*j+1]=EVENTS[3*j-2];
            EVENTS[3*j+2]=EVENTS[3*j-1];
            --j;
        }
        EVENTS[3*j]=near;EVENTS[3*j+1]=far;EVENTS[3*j+2]=z;
    }
    /* Two opposite crossings at the same projected depth enclose no
       representable span. Remove both before deciding which sector follows
       the ray; their source order must not create a phantom thin wedge. */
    for (uint8_t i=0;i<count;++i) {
        uint8_t z=EVENTS[3*i+2];
        if (!z) continue;
        for (uint8_t j=i+1;j<count;++j) {
            uint8_t next=EVENTS[3*j+2];
            if (next>z) break;
            if (next==z && EVENTS[3*i]==EVENTS[3*j+1] &&
                EVENTS[3*i+1]==EVENTS[3*j]) {
                EVENTS[3*i+2]=EVENTS[3*j+2]=0;
                break;
            }
        }
    }
    GRID_INDEX=EVENT_INDEX=OUTPUT_COUNT=0;
    CURRENT=*(uint8_t *)0xff9au;
    memset(EXACT_DEPTH,0,15);
    while (GRID_INDEX<ORIGINAL_COUNT || EVENT_INDEX<EVENT_COUNT) {
        while (GRID_INDEX<ORIGINAL_COUNT && REPLACED[GRID_INDEX]) ++GRID_INDEX;
        uint8_t grid=GRID_INDEX;
        uint8_t event=EVENT_INDEX;
        uint8_t exact=event<EVENT_COUNT &&
            (grid>=ORIGINAL_COUNT || EVENTS[3*event+2]<=GRID_DEPTH[grid]);
        if (!exact && grid>=ORIGINAL_COUNT) break;
        uint8_t near,far,z,raw,axis;
        if (exact) {
            near=EVENTS[3*event];far=EVENTS[3*event+1];z=EVENTS[3*event+2];
            raw=z;axis=0;
            ++EVENT_INDEX;
        } else {
            near=ORIGINAL[3*grid+1];
            far=grid+1<ORIGINAL_COUNT ? ORIGINAL[3*grid+4] : ORIGINAL_TAIL;
            z=GRID_DEPTH[grid];raw=ORIGINAL[3*grid];axis=ORIGINAL[3*grid+2];
            ++GRID_INDEX;
        }
        /* A cell-entry hit can precede its finite boundary by up to the
           sixteen-unit cell diagonal. Keep this bounded source-only margin;
           the wall pass still paints the opaque face in front of the floor. */
        if (!z || (z>OPAQUE_DEPTH && (!exact ||
            (!((OPAQUE_WORK_FLAGS&OPAQUE_PENDING) && OPAQUE_HIT_STATE==2) &&
             z-OPAQUE_DEPTH>6)))) continue;
        if (!same_floor(CURRENT,near)) { PLANE_GUARD_AMBIGUOUS=1;continue; }
        if (same_floor(near,far)) { CURRENT=far; continue; }
        uint8_t output=OUTPUT_COUNT;
        if (output==15) break;
        FLOOR_RECORDS[3*output]=raw;
        FLOOR_RECORDS[3*output+1]=CURRENT;
        FLOOR_RECORDS[3*output+2]=axis;
        EXACT_DEPTH[output]=exact ? z : 0;
        ++OUTPUT_COUNT;
        CURRENT=far;
    }
    FLOOR_BYTES=3*OUTPUT_COUNT;
    FLOOR_TAIL=CURRENT;
    record_floor_guard();
    SWITCH_RAM(0);
}
