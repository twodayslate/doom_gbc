#pragma bank 255
#include "doom.h"
#include "plane_pool.h"
static uint8_t *tile_addr(uint8_t id) {
    return (uint8_t *)(0x9000+(int16_t)(int8_t)id*16);
}
#include "plane_pool.inc"

uint8_t publish_plane_pool(uint16_t cell) BANKED {
    uint8_t claim=claim_plane_pattern();
    if (claim==255) return 0;
    uint8_t slot=PLANE_POOL_RESERVED+(claim&15);
    uint8_t id=plane_pool_ids[(G.performance_buffer==3 ? 16 : 0)+slot];
    if (claim&128) write_plane_pattern(id);
    PERF_TILES[cell]=id;PERF_ATTR[cell]=8u|*(uint8_t *)0xa9c4u;
    return 1;
}
