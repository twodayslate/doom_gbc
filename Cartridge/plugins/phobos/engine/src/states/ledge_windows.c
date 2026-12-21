#pragma bank 255
#include "doom.h"

/* Sorted by 128-unit anchor within each mission. Only the source of the
   fine grid changes. Moving geometry, collision and visibility use the
   same live cells, including the sealed boundary. */
typedef struct { uint16_t key; int8_t dx, dy; } WindowShift;
#include "ledge_windows.inc"

uint16_t ledge_window(uint8_t x, uint8_t y) BANKED {
    uint16_t key=((uint16_t)y<<8)|x;
    uint16_t lo=window_starts[G.mission], hi=window_starts[G.mission+1];
    while (lo<hi) {
        uint16_t mid=(lo+hi)>>1;
        const WindowShift *entry=window_shifts+mid;
        if (entry->key==key)
            return ((uint16_t)(uint8_t)(y+entry->dy)<<8)|(uint8_t)(x+entry->dx);
        if (entry->key<key) lo=mid+1;
        else hi=mid;
    }
    return key;
}
