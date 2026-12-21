#pragma bank 255
#include "doom.h"

/* Camera geometry does not depend on the material or a selected stairwell.
   Doom keeps the horizon level while eye height follows the live floor. */
uint8_t terrain_pitch(void) BANKED {
    int16_t x = G.x - *(int16_t *)0xb1f0;
    int16_t y = G.y - *(int16_t *)0xb1f2;
    /* A cached ray stores its crossed grid line separately from its range.
       Face-on floors can therefore use an exact perpendicular distance. */
    uint8_t axis = G.yaw & 64 ? 0 : 128;
    *(uint8_t *)0xc0bc = (G.yaw & 63) ? 1 : axis;
    *(uint8_t *)0xc0bd = ((axis ? x : y)+2)>>2;
    *(uint8_t *)0xc0be = G.yaw & 128;

    VIEW_TILTING=0;
    return 0;
}
