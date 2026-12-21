#ifndef PLANE_FLOOR_GUARD_H
#define PLANE_FLOOR_GUARD_H
#include "doom.h"

/* Source projection owns A800..AB7F until compaction. These group keys and
   per-column certificates survive that pass in SRAM3; the fine painter then
   copies the masks and depth bounds before its projection table reuses
   AC00..ADFF. Each bound is indexed column*8+group: zero refuses the
   column, 255 permits the complete native range, and 1..254 bounds the
   proven surface prefix in four-world-unit perpendicular depth bins. */
typedef struct { int8_t high,low;uint8_t material; } PlaneFloorGroup;
#define PLANE_GUARD_GROUPS ((PlaneFloorGroup *)0xac00u)
#define PLANE_GUARD_COUNT (*(uint8_t *)0xac18u)
#define PLANE_GUARD_AMBIGUOUS (*(uint8_t *)0xac19u)
#define PLANE_GUARD_MASKS ((uint8_t *)0xac20u)
#define PLANE_GUARD_CAPS ((uint8_t *)0xac40u)
#define FINE_GUARD_MASKS ((uint8_t *)0xaa00u)
#define FINE_GUARD_ACTIVE (*(uint8_t *)0xaa14u)
#define FINE_GUARD_CAPS ((uint8_t *)0xaa20u)
void prepare_plane_floor_guards(void) BANKED;
#endif
