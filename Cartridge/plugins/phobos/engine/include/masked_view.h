#ifndef MASKED_VIEW_H
#define MASKED_VIEW_H
#include "doom.h"
#define MASK_ACTIVE (*(uint8_t *)0xce02u)
/* WRAM six, DD00..DFCF. Retain the two nearest grille planes per lane. */
typedef struct { uint16_t z; uint8_t rows[7]; } MaskLayer;
typedef struct { MaskLayer layers[2]; } MaskLane;
#define MASK_LANES ((MaskLane *)0xdd00u)
#define mask_lane(lane) (MASK_LANES + (lane))
static inline uint8_t mask_ink(const MaskLayer *layer, uint8_t row) {
    return (layer->rows[row>>2] >> ((row&3)*2)) & 3;
}
void cache_masked_faces(void) BANKED;
void project_masked_faces(void) BANKED;
uint8_t behind_mask(int16_t left, int16_t right, int16_t top, int16_t foot, uint16_t depth) BANKED;
#endif
