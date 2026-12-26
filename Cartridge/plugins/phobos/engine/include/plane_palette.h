#ifndef PLANE_PALETTE_H
#define PLANE_PALETTE_H
#include "billboard.h"
/* Hidden columns of attribute row zero belong to their render page. The
   ceiling cache ends at D216; visible fills skip D214..D21F. */
#define PLANE_PALETTE_SLOT (*(uint8_t *)0xd217u)
#define PLANE_PALETTE_COLORS ((uint8_t *)0xd218u)
/* Shared Tiles never leases a plane palette. Keep its neutral ramp index
   on the render page, even if the next game tick crosses a sector. */
#define SHARED_PAGE_LIGHT (PLANE_PALETTE_COLORS[0])
#define PLANE_PALETTE_NONE 255
#define PLANE_PALETTE_REQUEST 254
#define PLANE_PALETTE_REQUEST_RED 253
/* SRAM3: adjacent to the fine shader's three attribute bytes. */
#define PLANE_FINE_LEASE_KIND (*(uint8_t *)0xa9c5u)
/* Compositor-only SRAM3 scratch after the installed remap kernel
   (reserved BFB0..BFCF). Tile dictionary IDs/flags occupy B840..B87F; the
   spill permutation B880..B8FF remains independent. */
#define PLANE_BG_TO_SLOT ((uint8_t *)0xbfd0u)
#define PLANE_SLOT_TO_BG ((uint8_t *)0xbfd8u)
#define PLANE_OBJ_TO_SLOT ((uint8_t *)0xbfe0u)
/* Allocation scratch becomes these eight contrast certificates after
   the final palette read; they remain live through fine composition. */
#define PLANE_RETAINED_SAFE ((uint8_t *)0xbfe8u)
void reset_plane_palettes(void) BANKED;
void prepare_plane_palette(const Billboard *pictures,uint8_t count) BANKED;
void present_shared_light(uint8_t buffer) BANKED;
void present_plane_palette(uint8_t buffer) BANKED;
void preserve_front_plane_palette(uint8_t *colors) BANKED;
uint8_t plane_palette_code(uint16_t pair) BANKED;
void remap_plane_background(uint8_t source) BANKED;
uint8_t plane_background_compatible(uint16_t valid,uint8_t source) BANKED;
#endif
