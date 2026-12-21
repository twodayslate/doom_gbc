#pragma bank 255
#include "doom.h"
#include "sin128.inc"

/* These four bytes belong to the current render WRAM bank, beside the
   existing riser samples. Ordinary grid and portal depths remain unchanged. */
#define FAR_DEPTH (*(uint16_t *)0xd5f8u)
#define FAR_TOP (*(uint8_t *)0xd5fau)
#define FAR_BOTTOM (*(uint8_t *)0xd5fbu)

void scan_far_wall(void) BANKED {
    uint8_t fine=*(uint8_t *)0xd402u;
    scan_horizon();
    if (*(uint8_t *)0xd406u!=2) return;
    uint16_t radial=(uint16_t)fine+8u*(*(uint8_t *)0xd59bu);
    uint8_t cosine=sin128[(uint8_t)(*(uint8_t *)0xffb5u-G.yaw+64)];
    /* Radial bins contain four original map units. The coarse march adds
      32 world units per step, before scan_horizon's compatibility clamp. */
    FAR_DEPTH=((uint32_t)radial*cosine+8u)>>4;
}

static uint8_t far_row(int8_t plane) {
    int16_t eye=(int16_t)G.view_floor*8+41;
    int32_t numerator=(int32_t)(eye-(int16_t)plane*8)*107;
    int16_t row=56+numerator/FAR_DEPTH+(int8_t)VIEW_PITCH_NEG;
    return row<0 ? 0 : row>112 ? 112 : row;
}

void project_far_wall(void) BANKED {
    uint8_t sector=*(uint8_t *)0xd404u;
    uint8_t local=*(uint8_t *)0xffdcu;
    uint8_t top=far_row(SECT[sector].ceil);
    uint8_t bottom=far_row(SECT[sector].floor);
    *(uint8_t *)0xd214u=top;
    uint8_t local_top=far_row(SECT[local].ceil);
    uint8_t local_bottom=far_row(SECT[local].floor);
    FAR_TOP=local_top<top ? local_top : top;
    FAR_BOTTOM=local_bottom>bottom ? local_bottom : bottom;
    /* Actors must use the same distance as the visible coarse silhouette. */
    uint8_t column=*(uint8_t *)0xffa8u;
    G.depth[2u*column]=G.depth[2u*column+1]=FAR_DEPTH;
}
