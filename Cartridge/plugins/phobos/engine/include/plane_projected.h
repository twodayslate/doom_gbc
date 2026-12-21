#ifndef PLANE_PROJECTED_H
#define PLANE_PROJECTED_H
#include "doom.h"

/* Source-line camera projection, shared by coarse columns and fine floor
   boundaries. q is Q17 reciprocal depth in four-world-unit bins. priority0
   instead marks an exact on-camera portal: q is its angular side test. */
typedef struct {
    int32_t q,step;
    uint8_t near,far,start,end,floor,priority;
} ProjectedPlane;
typedef char ProjectedPlaneSize[(sizeof(ProjectedPlane)==14) ? 1 : -1];
#define PLANES ((ProjectedPlane *)0xa800u)
#define PLANE_COUNT (*(uint8_t *)0xae7au)
#define LAST_COLUMN (*(uint8_t *)0xae7bu)
/* Source identity follows slot replacement and both zero-distance directions.
   The sidecar is live only through the native columns; fine compaction and
   actor projection can subsequently reuse its SRAM. 65535 has no descriptor. */
#define PLANE_SOURCE_IDS ((uint16_t *)0xab80u)
#define PLANE_SOURCE_NONE 65535u
#define PLANE_SOURCE_PHASE (*(uint8_t *)0xae7cu)

void prepare_plane_contours(void) BANKED;
uint8_t plane_contours_active(void) BANKED;
void paint_plane_contours(void) BANKED;
void paint_feature_ceilings(void) BANKED;
#endif
