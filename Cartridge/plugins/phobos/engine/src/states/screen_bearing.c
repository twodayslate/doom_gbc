#pragma bank 255
#include "doom.h"
#include "probe_angles.inc"

uint8_t actor_bearing(int16_t dx, int16_t dy) BANKED {
    uint16_t ax = dx<0 ? -dx : dx, ay = dy<0 ? -dy : dy;
    while ((ax|ay)>63) { ax=(ax+1)>>1; ay=(ay+1)>>1; }
    uint8_t angle=probe_quadrant[(ay<<6)+ax];
    if (dx<0) angle=128-angle;
    if (dy<0) angle=-angle;
    return angle;
}

int16_t screen_edge(int16_t dx, int16_t dy) BANKED {
    int8_t relative=actor_bearing(dx,dy)-G.yaw;
    if (relative<-42) return -64;
    if (relative>42) return 224;
    return probe_screen[relative+42];
}

