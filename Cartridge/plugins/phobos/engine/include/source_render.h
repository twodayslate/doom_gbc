#ifndef SOURCE_RENDER_H
#define SOURCE_RENDER_H
#include "doom.h"

/* The live canvas belongs to SRAM3. Fast Play can instead publish a
   pointer to the 28 bands in an SRAM1 slot at B404 + 32*n. The pointer
   and material tables temporarily use the detailed ray kernels in the
   current WRAM render page. A quality change reinstalls the kernels. */
#define SOURCE_BSP_CANVAS_ADDR 0xa700u
#define SOURCE_BSP_POINTER_ADDR 0xd480u
#define SOURCE_BSP_MATERIAL_ADDR 0xd4a8u
#define SOURCE_BSP_COLUMNS 20u
#define SOURCE_BSP_BANDS 28u
uint8_t render_source_bsp(void) BANKED;
uint8_t geometry_source_band(uint8_t sector,uint16_t depth_plane) BANKED;
void geometry_source_pack(void) BANKED;
#endif
