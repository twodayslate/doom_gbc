#pragma bank 255
#include "doom.h"
#include "opaque_memory.h"
#include "plane_projected.h"
#include "sin128.inc"

void prepare_opaque_portal_depths(void) BANKED;
uint8_t opaque_portal_pair_present(uint16_t pair) BANKED;

#undef SWITCH_RAM
#define SWITCH_RAM(n) (*(volatile uint8_t *)0x4000u=(n))
/* These are transient columns, after the native bearing cache was saved.
   PROJECT_ROWS reuses AC00..ADFF only after all columns have finished. */
#define OUTPUT ((uint8_t *)0xad00u)
#define NATIVE ((uint8_t *)0xad90u)
/* Native paving/light crossings also carry ownership when neither floor
   nor ceiling needs a visible wall. The byte marcher intentionally omits
   these from its height stack; keep their explicit front/back connection. */
static __at (0xad99) uint16_t opaque_floor_used;
#define FLOOR_USED opaque_floor_used
#define FLOOR_COUNT (*(uint8_t *)0xad9bu)
#define FLOOR_RECORDS ((uint8_t *)0xc0c0u)
#define SOURCE_USED ((uint8_t *)0xafc0u)
#define GRID_USED (*(uint16_t *)0xafc8u)
#define CURRENT (*(uint8_t *)0xafcau)
#define LENGTH (*(uint8_t *)0xafcbu)
#define GRID_COUNT (*(uint8_t *)0xafccu)
#define COSINE (*(uint8_t *)0xafcdu)
#define LAST (*(uint8_t *)0xafceu)
#define BEST_KIND (*(uint8_t *)0xafcfu)
#define BEST_INDEX (*(uint8_t *)0xafd0u)
#define BEST_DEPTH (*(uint8_t *)0xafd1u)
#define SCAN (*(uint8_t *)0xafd2u)
#define NEAR (*(uint8_t *)0xafd3u)
#define FAR (*(uint8_t *)0xafd4u)
#define DEPTH (*(uint8_t *)0xafd5u)
#define FIRST (*(uint8_t *)0xafd6u)
#define TYPE (*(uint8_t *)0xafd7u)
#define Q_LIMIT (*(uint32_t *)0xafd8u)
static __at (0xafdc) int32_t opaque_portal_q_center;
#define Q_CENTER opaque_portal_q_center
#define DEPTHS ((uint8_t *)0xb390u)
#define BRIDGE (*(uint8_t *)0xd41cu)
/* Native columns finish before prepare_tiles invalidates the compositor's
   HASH/USERS dictionary. Rebuild these lists for every ray: dictionary counts
   are not a safe generation certificate for a later frame. */
#define SOURCE_HEAD ((uint8_t *)0xb900u)
#define SOURCE_NEXT ((uint8_t *)0xba00u)
#define SOURCE_INDEX_THRESHOLD 16u

static void index_sources(void) {
    if (PLANE_COUNT<SOURCE_INDEX_THRESHOLD) return;
    memset(SOURCE_HEAD,255,256);
    SCAN=PLANE_COUNT;
    /* Prepend in reverse order to preserve the original first-index tie. */
    while (SCAN) {
        --SCAN;
        NEAR=PLANES[SCAN].near;
        SOURCE_NEXT[SCAN]=SOURCE_HEAD[NEAR];
        SOURCE_HEAD[NEAR]=SCAN;
    }
}

/* The two traversal policies share their acceptance rules. The small-list
   loop remains linear and pays no per-candidate indexing dispatch. */
#define CANCEL_OPPOSITE(other) \
    if (DEPTHS[other]==DEPTHS[SCAN] && \
        !(SOURCE_USED[other>>3]&(1u<<(other&7))) && \
        PLANES[SCAN].near==PLANES[other].far && \
        PLANES[SCAN].far==PLANES[other].near && source_before_wall(other)) { \
        SOURCE_USED[SCAN>>3]|=1u<<(SCAN&7); \
        SOURCE_USED[other>>3]|=1u<<(other&7); \
        break; \
    }
#define CONSIDER_SOURCE \
    if (SOURCE_USED[SCAN>>3]&(1u<<(SCAN&7))) continue; \
    if (PLANES[SCAN].near!=CURRENT || !source_before_wall(SCAN)) continue; \
    DEPTH=DEPTHS[SCAN]; \
    if (DEPTH<LAST || (BEST_KIND && DEPTH>=BEST_DEPTH)) continue; \
    BEST_KIND=1;BEST_INDEX=SCAN;BEST_DEPTH=DEPTH

static void load_native(uint8_t index) {
    uint8_t deep=index<GRID_COUNT && index>=6;
    const uint8_t *source=index==GRID_COUNT ? (uint8_t *)0xd407u :
        index<6 ? (uint8_t *)0xd420u+16u*index : (uint8_t *)0xbd40u+16u*(index-6);
    for (uint8_t byte=0;byte<9;++byte) {
        if (deep) SWITCH_RAM(1);
        BRIDGE=source[byte];
        if (deep) SWITCH_RAM(3);
        NATIVE[byte]=BRIDGE;
    }
}

static void load_floor(uint8_t index) {
    const uint8_t *record=FLOOR_RECORDS+3u*index;
    NATIVE[2]=record[0];
    NATIVE[7]=record[1];
    NATIVE[8]=index+1u<FLOOR_COUNT ? record[4] : *(uint8_t *)0xc0b2u;
}

/* Use the same exact finite source test as floor-event collection. The
   affine64-trig projection can place a near-wall portal on the wrong side
   of a terminal intersected with the emitted1024-bearing vector. */
static uint8_t source_before_wall(uint8_t index) {
    /* The predicate's bitsets belong to this terminal and remain mapped in
       SRAM3 throughout the merge. Keep every validity guard ahead of the
       cached result, including zero depths outside an exact-bearing retry. */
    if (index>=PLANE_COUNT || !PLANE_SOURCE_PHASE ||
        (!OPAQUE_SOURCE_EXACT && !DEPTHS[index])) return 0;
    if (!PLANES[index].priority) return DEPTHS[index]!=0;
    uint8_t mask=1u<<(index&7);
    if (OPAQUE_SOURCE_CHECKED[index>>3]&mask)
        return (OPAQUE_SOURCE_BEFORE[index>>3]&mask)!=0;
    return opaque_source_before_wall(index);
}

static uint8_t visible_face(uint8_t near,uint8_t far) {
    return SECT[near].floor!=SECT[far].floor || SECT[near].ceil!=SECT[far].ceil ||
        ((SECT[near].flags^SECT[far].flags)&2);
}

/* A source-proven terminal may be inside a cell whose coarse wall stopped
   the marcher before a real portal. Rebuild the working height chain only;
   the saved bearing and its original crossing stack are never modified.
   Failure leaves every existing portal and opening byte intact. */
uint8_t rebuild_opaque_portals(void) BANKED {
    prepare_opaque_portal_depths(); /* returns with SRAM3 selected */
    GRID_COUNT=*(uint8_t *)0xd410u ? *(uint8_t *)0xd411u : 255;
    FLOOR_COUNT=*(uint8_t *)0xc0b0u;
    if (PLANE_COUNT>=64 || (GRID_COUNT!=255 && GRID_COUNT>=14) ||
        FLOOR_COUNT>45 || FLOOR_COUNT%3 || !OPAQUE_HIT_DEPTH ||
        OPAQUE_HIT_OWNER>=G.level.sectors) goto fail;
    FLOOR_COUNT/=3;
    index_sources();
    Q_LIMIT=OPAQUE_HIT_RECIPROCAL;
scan_again:
    memset(SOURCE_USED,0,8);
    GRID_USED=0;
    FLOOR_USED=0;
    CURRENT=*(uint8_t *)0xff9au;
    LENGTH=LAST=0;FIRST=255;TYPE=0;
    COSINE=sin128[(uint8_t)(*(uint8_t *)0xffb5u-G.yaw+64)];
    if (!COSINE || CURRENT>=G.level.sectors) goto fail;
    /* Match the floor reconciler's representable-depth rule. Opposite
       crossings in one bin enclose no depth interval in this renderer. */
    for (SCAN=0;SCAN<PLANE_COUNT;++SCAN) {
        if (!source_before_wall(SCAN) ||
            (SOURCE_USED[SCAN>>3]&(1u<<(SCAN&7)))) continue;
        if (PLANE_COUNT<SOURCE_INDEX_THRESHOLD) {
            for (uint8_t other=SCAN+1;other<PLANE_COUNT;++other) {
                CANCEL_OPPOSITE(other);
            }
        } else {
            for (uint8_t other=SOURCE_HEAD[PLANES[SCAN].far];
                 other<PLANE_COUNT;other=SOURCE_NEXT[other]) {
                if (other<=SCAN) continue;
                CANCEL_OPPOSITE(other);
            }
        }
    }
    /* Replace every native pair owned by finite source geometry. Retain
       aligned, unowned native crossings and their authored grid U phase. */
    if (GRID_COUNT!=255) for (SCAN=0;SCAN<=GRID_COUNT;++SCAN) {
        load_native(SCAN);
        if (NATIVE[7]>=G.level.sectors || NATIVE[8]>=G.level.sectors) goto fail;
        if (opaque_portal_pair_present(NATIVE[7]|((uint16_t)NATIVE[8]<<8)))
            GRID_USED|=(uint16_t)1u<<SCAN;
    }
    for (SCAN=0;SCAN<FLOOR_COUNT;++SCAN) {
        load_floor(SCAN);
        if (NATIVE[7]>=G.level.sectors || NATIVE[8]>=G.level.sectors) goto fail;
        if (visible_face(NATIVE[7],NATIVE[8]) ||
            opaque_portal_pair_present(NATIVE[7]|((uint16_t)NATIVE[8]<<8)))
            FLOOR_USED|=(uint16_t)1u<<SCAN;
    }
    while (1) {
        BEST_KIND=0;BEST_DEPTH=255;
        if (PLANE_COUNT<SOURCE_INDEX_THRESHOLD) {
            for (SCAN=0;SCAN<PLANE_COUNT;++SCAN) {
                CONSIDER_SOURCE;
            }
        } else {
            for (SCAN=SOURCE_HEAD[CURRENT];SCAN<PLANE_COUNT;SCAN=SOURCE_NEXT[SCAN]) {
                CONSIDER_SOURCE;
            }
        }
        if (GRID_COUNT!=255) for (SCAN=0;SCAN<=GRID_COUNT;++SCAN) {
            if (GRID_USED&((uint16_t)1u<<SCAN)) continue;
            load_native(SCAN);
            if (NATIVE[7]!=CURRENT) continue;
            DEPTH=((uint16_t)NATIVE[2]*COSINE+32u)>>6;
            if (!DEPTH || DEPTH<LAST || (uint16_t)DEPTH*4u>OPAQUE_HIT_DEPTH ||
                (BEST_KIND && DEPTH>=BEST_DEPTH)) continue;
            BEST_KIND=2;BEST_INDEX=SCAN;BEST_DEPTH=DEPTH;
        }
        for (SCAN=0;SCAN<FLOOR_COUNT;++SCAN) {
            if (FLOOR_USED&((uint16_t)1u<<SCAN)) continue;
            load_floor(SCAN);
            if (NATIVE[7]!=CURRENT) continue;
            DEPTH=((uint16_t)NATIVE[2]*COSINE+32u)>>6;
            if (!DEPTH || DEPTH<LAST || (uint16_t)DEPTH*4u>OPAQUE_HIT_DEPTH ||
                (BEST_KIND && DEPTH>=BEST_DEPTH)) continue;
            BEST_KIND=3;BEST_INDEX=SCAN;BEST_DEPTH=DEPTH;
        }
        if (!BEST_KIND) break;
        NEAR=CURRENT;
        if (BEST_KIND==1) {
            SOURCE_USED[BEST_INDEX>>3]|=1u<<(BEST_INDEX&7);
            FAR=PLANES[BEST_INDEX].far;
            if (FAR>=G.level.sectors) goto fail;
        } else if (BEST_KIND==2) {
            GRID_USED|=(uint16_t)1u<<BEST_INDEX;
            load_native(BEST_INDEX);
            FAR=NATIVE[8];
        } else {
            FLOOR_USED|=(uint16_t)1u<<BEST_INDEX;
            load_floor(BEST_INDEX);
            FAR=NATIVE[8];
        }
        /* A closed door/raised floor still terminates the ray before the
           farther one-sided surface. Keep the original native result. */
        if (SECT[NEAR].floor>=SECT[FAR].ceil || SECT[FAR].floor>=SECT[NEAR].ceil)
            goto fail;
        if (visible_face(NEAR,FAR)) {
            if (LENGTH==15) goto fail;
            uint8_t *record=OUTPUT+9u*LENGTH;
            if (BEST_KIND==2) memcpy(record,NATIVE,9);
            else {
                memset(record,0,9);
                *(uint16_t *)record=OPAQUE_HIT_CELL;
                uint16_t radial=((uint16_t)BEST_DEPTH*64u+COSINE/2u)/COSINE;
                record[2]=radial>255 ? 255 : radial;
                record[4]=FAR;
                record[7]=NEAR;record[8]=FAR;
            }
            if (FIRST==255) {
                FIRST=record[2];
                BRIDGE=FAR;
                SWITCH_RAM(0);
                BRIDGE=(((uint8_t *)0xb400u)[BRIDGE]>>3)&14;
                SWITCH_RAM(3);
                TYPE=BRIDGE;
            }
            ++LENGTH;
        }
        CURRENT=FAR;LAST=BEST_DEPTH;
    }
    if (CURRENT!=OPAQUE_HIT_OWNER) {
        if (!OPAQUE_SOURCE_EXACT) {
            retry_opaque_portal_depths(1);
            goto scan_again;
        }
        goto fail;
    }
    /* Commit in the same oldest-to-newest layout used by the ray kernel;
       the current working portal is drawn first, then saved hits in reverse. */
    for (SCAN=0;SCAN<LENGTH;++SCAN) {
        uint8_t *destination=SCAN+1==LENGTH ? (uint8_t *)0xd407u :
            SCAN<6 ? (uint8_t *)0xd420u+16u*SCAN : (uint8_t *)0xbd40u+16u*(SCAN-6);
        for (uint8_t byte=0;byte<9;++byte) {
            BRIDGE=OUTPUT[9u*SCAN+byte];
            if (SCAN>=6 && SCAN+1<LENGTH) SWITCH_RAM(1);
            destination[byte]=BRIDGE;
            SWITCH_RAM(3);
        }
    }
    *(uint8_t *)0xd410u=LENGTH!=0;
    *(uint8_t *)0xd411u=LENGTH ? LENGTH-1 : 0;
    *(uint8_t *)0xd412u=FIRST;
    *(uint8_t *)0xd413u=TYPE;
    __asm .globl _opaque_portals_rebuilt
        _opaque_portals_rebuilt = .
    __endasm;
    SWITCH_RAM(0);return 1;
fail:
    if (OPAQUE_SOURCE_EXACT) retry_opaque_portal_depths(0);
    SWITCH_RAM(0);return 0;
}
