#pragma bank 255
#include "doom.h"
#include "sin128.inc"
#include <stdlib.h>

/* The original directed segment determines the usable side, distance and
   endpoints, including oblique switches and both sides of keyed doors. */
static int32_t cross(int16_t x, int16_t y, int16_t hx, int16_t hy) {
  return (int32_t)x * hy - (int32_t)y * hx;
}

uint8_t aimed_action(uint8_t shooting, uint16_t reach) BANKED {
  const uint8_t *list = shooting ? SHOT_ACTIONS : NEAR_ACTIONS;
  uint8_t count = shooting ? G.shot_actions : G.near_actions;
  int8_t dx = sin128[(uint8_t)(G.yaw + 64)], dy = sin128[G.yaw];
  uint8_t found = 255;
  SVBK_REG = 7;
  for (uint8_t j = 0; j < count; ++j) {
    uint8_t i = list[j];
    Action *a = &TRIGGERS[i];
    int16_t x = a->x - G.x, y = a->y - G.y;
    int16_t hx = LINE_EXTENT[2 * i], hy = LINE_EXTENT[2 * i + 1];
    if (abs(x) > reach + abs(hx) || abs(y) > reach + abs(hy))
      continue;
    int32_t denom = cross(dx, dy, hx, hy);
    if (denom <= 0)
      continue;
    int32_t along = cross(x, y, dx, dy);
    if (along < -denom || along > denom)
      continue;
    int32_t distance = cross(x, y, hx, hy) * 64;
    if (distance < 0 || distance > denom * reach)
      continue;
    uint16_t z = distance / denom;
    /* Stop just before the target to allow for its own 16-unit cell. */
    if (z > 16 && !clear_to_action(G.x + ((int32_t)(z - 12) * dx / 64),
                                   G.y + ((int32_t)(z - 12) * dy / 64)))
      continue;
    if (found == 255 || z < reach) {
      found = i;
      reach = z;
    }
  }
  return found;
}

uint8_t crossed_action(uint8_t i, int16_t old_x, int16_t old_y) BANKED {
  Action *a = &TRIGGERS[i];
  int16_t x = old_x - a->x, y = old_y - a->y;
  int16_t dx = (int16_t)G.x - old_x, dy = (int16_t)G.y - old_y;
  int16_t hx = LINE_EXTENT[2 * i], hy = LINE_EXTENT[2 * i + 1];
  if (abs(x) > abs(hx) + abs(dx) || abs(y) > abs(hy) + abs(dy))
    return 0;
  int32_t old = cross(hx, hy, x, y), step = cross(hx, hy, dx, dy);
  if ((old >= 0) == (old + step >= 0))
    return 0;
  if ((a->type == 97 || a->type == 39) && old < 0)
    return 0;
  int32_t along = cross(x, y, dx, dy);
  if (step < 0)
    step = -step;
  return along >= -step && along <= step;
}

typedef struct { uint8_t line, remaining; } Button;
#define BUTTONS ((Button *)0xd980u) /* WRAM 7, after the collision block IDs. */
void press_switch(uint8_t line, uint8_t type) BANKED {
    uint8_t bit=1u<<(line&7);
    if (G.used_switches[line>>3]&bit) return;
    if (type==46 || type==62 || type==63 || type==70) {
        SVBK_REG=7;
        if (G.button_count>=16) return;
        BUTTONS[G.button_count].line=line;
        BUTTONS[G.button_count++].remaining=35;
    }
    G.used_switches[line>>3]|=bit;
}
void release_buttons(uint8_t elapsed) BANKED {
    SVBK_REG=7;
    for (uint8_t i=0; i<G.button_count;) {
        Button *b=&BUTTONS[i];
        if (b->remaining>elapsed) {
            b->remaining-=elapsed;
            ++i;
        } else {
            G.used_switches[b->line>>3]&=~(1u<<(b->line&7));
            if (line_has_switch(b->line)) world_sound(SFX_SWTCHN);
            *b=BUTTONS[--G.button_count];
            if (!G.redraw) G.redraw=2;
        }
    }
}

/* A use trace stops at the first closed opening within Doom's USERANGE. */
uint8_t blocked_use(void) BANKED {
    for (uint8_t distance = 8; distance <= 64; distance += 8) {
        int16_t x = G.x + (int16_t)sin128[(uint8_t)(G.yaw+64)] * distance / 64;
        int16_t y = G.y + (int16_t)sin128[G.yaw] * distance / 64;
        if (!clear_to_action(x,y)) return 1;
    }
    return 0;
}
