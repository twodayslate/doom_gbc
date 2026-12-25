#ifndef PANORAMA_OPTICS_H
#define PANORAMA_OPTICS_H
#include <stdint.h>
#include "bearing_lut.h"

/* The 80-column panorama projects angle linearly. Conventional pinhole
   projectors return 80 + (80 * lateral / forward). Convert that coordinate
   at the drawing boundary, without changing targeting or simulation data.
   The -128 sentinel and the 32-pixel safety margin match the engine ABI. */
static int16_t panorama_x(int16_t screen) {
    if (screen < -32 || screen >= 192) return -128;
    if (screen < 80) return 80 - bearing_px[80 - screen];
    return 80 + bearing_px[screen - 80];
}

/* Apply only to low-priority static scenery. Precompute once per shape.
   Objects already in the close range remain eligible. In the extension
   band we require 8 projected pixels at focal length 80. */
static uint16_t scenery_limit(uint8_t world_width) {
    if (world_width <= 17) return 176;
    if (world_width >= 36) return 352;
    return 10u * world_width;
}

/* Test both the low-cost range estimate and the actual camera depth.
   Keep the normal per-column wall/step tests after this broad phase. */
static uint8_t scenery_in_range(uint16_t axis, uint16_t depth, uint16_t limit) {
    return depth >= 9 && depth <= 900 && axis <= limit && (axis <= 176 || depth <= limit);
}
#endif
