#ifndef COMBAT_INDEX_H
#define COMBAT_INDEX_H
#include "doom.h"

/* WRAM4. The sixth primary shot ends at DE10. The command FIFO is in
   WRAM5, so these indexes survive the frame and all banked calls. */
#define AI_IDS ((uint16_t *)0xde10u)
#define SOLID_IDS ((uint16_t *)0xdf00u)
#define AI_COUNT (*(uint8_t *)0xd8f8u)
#define SOLID_COUNT (*(uint8_t *)0xd8f9u)
#define INDEXED_ACTIVE (*(uint16_t *)0xd8fau)
#define AI_LIMIT 120u
#define SOLID_LIMIT 128u
typedef char AIIndexSpace[(0xdde0u+6*sizeof(Shot)==0xde10u &&
    0xde10u+2*AI_LIMIT==0xdf00u && 0xdf00u+2*SOLID_LIMIT==0xe000u)?1:-1];

/* Use the full source list if a larger map exceeds either allocation.
   Death and barrel animation can invalidate candidates, never create a
   newly solid Thing. All consumers still check current kind and state. */
#define HAS_AI_INDEX (AI_COUNT<=AI_LIMIT && INDEXED_ACTIVE==G.active_count)
#define HAS_SOLID_INDEX (SOLID_COUNT<=SOLID_LIMIT && INDEXED_ACTIVE==G.active_count)

/* When ACTIVE fits in 384 bytes, its otherwise unused tail holds 64
   wrapped 128-unit cells, one link per solid, and the live target cache.
   Modulo aliases add candidates only. Every test checks exact positions. */
#define GRID_HEAD ((uint8_t *)0xda80u)
#define GRID_LINK ((uint8_t *)0xdac0u)
#define BODY_CACHE ((Thing **)0xdb40u)
#define CACHED_BODIES (*(uint8_t *)0xd8fdu)
#define GRID_LIMIT 192u
#define HAS_GRID (HAS_SOLID_INDEX && INDEXED_ACTIVE<=GRID_LIMIT)
typedef char SpatialIndexSpace[(0xd900u+2u*GRID_LIMIT==0xda80u &&
    0xda80u+64u==0xdac0u && 0xdac0u+SOLID_LIMIT==0xdb40u &&
    0xdb40u+96u*sizeof(Thing*)==0xdc00u)?1:-1];
static inline uint8_t grid_cell(uint16_t x,uint16_t y) {
    return ((x>>7)&7) | (uint8_t)(((y>>7)&7)<<3);
}
#endif
