#ifndef DOOM_BILLBOARD_H
#define DOOM_BILLBOARD_H
#include "doom.h"

/* World position is the IWAD patch origin. Width and height are LCD pixels. */
typedef struct {
    Rom image;
    int16_t x, foot;
    uint16_t width, height, depth;
    uint8_t cols, rows, palette, raw, clipped, support;
    union {
        struct { uint8_t source_width, source_height, key; };
        uint8_t hardware[3]; /* Native poses keep one bit per strip already in OAM. */
    };
} Billboard;
/* Each eight-pixel world strip keeps its nearer floor silhouettes in WRAM 7.
   The actor pass reads the last completed ray frame, also on stationary ticks. */
#define CLIP_SUPPORT (*(uint8_t *)0xce07u)
#define FLOOR_CLIP_ACTIVE (*(uint8_t *)0xce04u)
uint16_t floor_clip_span(uint16_t span, uint16_t depth) BANKED;
uint8_t floor_clip_row(uint8_t col, uint16_t depth) BANKED;
uint8_t patch_above_crest(const Seen *actor, int16_t eye, uint8_t row) BANKED;
void project_patch(Billboard *pic, uint8_t kind, uint16_t depth) BANKED;
void project_flat_actor(Billboard *p, uint8_t kind, uint8_t pose) BANKED;
void choose_billboard_palette(const Billboard *pictures,uint8_t count) BANKED;
void paint_billboards(Billboard *pictures, uint8_t count) BANKED;
void retire_billboard_tiles(void) BANKED;
void reset_billboard_tiles(void) BANKED;
#endif
