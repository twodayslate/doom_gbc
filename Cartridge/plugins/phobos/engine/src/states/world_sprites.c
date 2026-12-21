#pragma bank 255
#include "billboard.h"
#include "flat_walls.inc"
typedef struct {
    Rom image;
    uint8_t shape;
} NativePose;

typedef struct {
    uint8_t width, height, dx, dy;
} Scale;
#include "world_sprites.inc"

void project_patch(Billboard *p, uint8_t kind, uint16_t depth) BANKED {
    static const uint8_t widths[] = {23, 38, 57}, heights[] = {32, 128, 22}, palettes[] = {2, 0, 3};
    uint8_t family = kind == 20 ? 0 : kind == TECH_PILLAR ? 1 : 2;
    static const uint16_t projected_width[] = {23u * 80, 38u * 80, 57u * 80};
    static const uint16_t projected_height[] = {32u * 107, 128u * 107, 22u * 107};
    static const uint16_t center_offset[] = {120, 0, 360}, foot_offset[] = {428, 535, 428};
    uint16_t z = depth < 9 ? 9 : depth, half = z >> 1;
    p->source_width = widths[family];
    p->source_height = heights[family];
    p->palette = palettes[family];
    if (z < 640) {
        const Scale *s = &distant[family][ACTOR_BIN(z)];
        if (s->width) {
            const NativePose *pose = &native_poses[family][s->width];
            p->x += s->dx;
            p->foot += s->dy;
            p->width = s->width;
            p->height = s->height;
            p->image = pose->image;
            p->cols = pose->shape >> 4;
            p->rows = pose->shape & 15;
            p->key = s->width;
            p->raw = 0;
            return;
        }
    }
    p->width = (projected_width[family] + half) / z;
    p->height = (projected_height[family] + half) / z;
    p->x += (center_offset[family] + half) / z;
    p->foot += (foot_offset[family] + half) / z;
    if (z >= 640 && p->width <= 60) {
        const NativePose *pose = &native_poses[family][p->width];
        if (pose->shape) {
            p->image = pose->image;
            p->cols = pose->shape >> 4;
            p->rows = pose->shape & 15;
            p->key = p->width;
            p->raw = 0;
            return;
        }
    }
    p->image = originals[family];
    p->cols = p->rows = p->key = 0;
    p->raw = 1;
}

/* Only the 20 visible attributes in each map row can claim the slime ramp. */
static uint8_t uses_hazard_palette(void) NAKED {
    __asm
        ld hl,#0xd200
        ld c,#14
47591$:
        ld b,#20
47592$:
        ld a,(hl+)
        and #7
        cp #6
        jr z,47593$
        dec b
        jr nz,47592$
        ld a,l
        add #12
        ld l,a
        jr nc,47594$
        inc h
47594$:
        dec c
        jr nz,47591$
        xor a
        ret
47593$:
        ld a,#1
        ret
    __endasm;
}
/* The HUD uses six of the eight BG palettes. In a room without slime we
   can assign the spare hazard palette the exact three OBJ colors. The next
   page and its colors become visible together, including restoration on exit. */
void choose_billboard_palette(const Billboard *pictures, uint8_t count) BANKED {
    static const uint8_t solid_ids[] = {FLAT_WALL_BLACK, FLAT_WALL_SHADOW, FLAT_WALL_LIGHT, FLAT_WALL_HIGHLIGHT};
    uint8_t shade = 255, back = 255;
    SVBK_REG = G.performance_buffer;
    if (count && G.can_spare_palette) {
        shade = pictures[0].palette;
        for (uint8_t i = 0; i < count; ++i) {
            if (view_mode && (pictures[i].palette == 1 || pictures[i].palette == 6)) {
                shade = pictures[i].palette;
                break;
            }
            if (pictures[i].palette == 2 && shade != 3)
                shade = 2;
            if (pictures[i].palette == 3) {
                shade = 3;
                if (!view_mode) break;
            }
        }
        if (uses_hazard_palette()) shade = 255;
    }
    if (view_mode && (shade == 1 || shade == 6)) {
        for (uint8_t i = 0; i < count; ++i) {
            const Billboard *p = pictures + i;
            int16_t y = p->foot - (int16_t)(p->height / 2);
            if (p->palette != shade || p->x < 0 || p->x >= 160 || y < 0 || y >= 112) continue;
            uint16_t cell = (uint16_t)(y / 8) * 32 + (p->x / 8);
            uint8_t attr = PERF_ATTR[cell], tile = PERF_TILES[cell];
            for (uint8_t value = 0; value < 4; ++value)
                if (!(attr & 8) && tile == solid_ids[value]) back = (attr & 7) * 4 + value;
            if (!(attr & 8) && (uint8_t)(tile - DEPTH_TILE_BASE) <= 12)
                back = (attr & 7) * 4 + ((tile - DEPTH_TILE_BASE + 2) >> 2);
            if ((attr & 8) && tile == 119) back = (attr & 7) * 4 + 1;
            if ((attr & 15) == 11 && (tile == 142 || tile == 143)) back = 3 * 4 + 2;
            if ((attr & 15) == 0 && (uint8_t)(tile - 124) < 8) back = 2;
            if (back != 255) break;
        }
    }
    G.sprite_back_next = back;
    G.palette_next = shade;
    if (shade != G.palette_live || back != G.sprite_back_live) {
        uint16_t offset = shade == 255 ? 128u + (uint16_t)G.light * 64u + 48 : 64u + shade * 8;
        copy_rom(&G.images[3], offset, G.overlay_colors, 8);
        if (back != 255)
            copy_rom(&G.images[3], 128u + ((uint16_t)G.light << 6) + back * 2u, G.overlay_colors, 2);
        else if (shade != 255) {
            G.overlay_colors[0] = 0x63;
            G.overlay_colors[1] = 0x0c;
        }
        if (view_mode == VIEW_DITHERED) grayscale_palette(G.overlay_colors, 4);
    }
}
