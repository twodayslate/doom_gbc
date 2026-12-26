#ifndef SHARED_TILES_H
#define SHARED_TILES_H
void load_shared_tiles(void) BANKED;
uint8_t read_shared_tile(uint8_t id, uint8_t *pixels) BANKED;
void draw_shared_tiles(void) BANKED;
#endif
