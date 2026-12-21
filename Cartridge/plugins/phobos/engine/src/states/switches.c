#pragma bank 255
#include "doom.h"
#include "sin128.inc"

typedef struct {
    int16_t x, y, height;
    int8_t half_x, half_y;
    uint8_t half_height, action, image;
} Panel;
#include "switch_geometry.inc"
#include "switch_layout.inc"

typedef struct { int16_t x, top, bottom, z; } Edge;

/* Both projection constants are divided by camera depth only once. The
   fractional reciprocal table also covers the near-plane clip. */
static Edge project(int16_t lateral, int16_t depth, int16_t height, uint8_t half_height) {
    uint16_t scale = panel_scale[depth];
    Edge e;
    e.z = depth;
    e.x = 80 + ((int32_t)lateral * scale >> 8);
    scale += (scale + 1) / 3;
    e.top = HORIZON_Y - ((int32_t)(height + half_height) * scale >> 8);
    e.bottom = HORIZON_Y - ((int32_t)(height - half_height) * scale >> 8);
    return e;
}

static void paint(const Panel *p, Edge left, Edge right) {
    int16_t width = right.x - left.x;
    int16_t first = (left.x + 4) >> 3, end = (right.x + 4) >> 3;
    int16_t x = first < 0 ? 0 : first;
    if (end <= first) end = first+1;
    int16_t w = end-first;
    if (x >= end || x >= 20) return;
    uint8_t image = p->image;
    if (p->action != 255) image ^= !!(G.used_switches[p->action >> 3] & (1u << (p->action & 7)));
    /* The edges of a projected rectangle are straight. Advance them in
       fixed point across the screen, even if the left edge is off-screen. */
    int16_t top_step = (int32_t)(right.top-left.top)*64/width;
    int16_t bottom_step = (int32_t)(right.bottom-left.bottom)*64/width;
    int16_t offset = x*8+4-left.x;
    int32_t top8 = (int32_t)left.top*8+((int32_t)top_step*offset >> 3)+32;
    int32_t bottom8 = (int32_t)left.bottom*8+((int32_t)bottom_step*offset >> 3)+32;
    int16_t near_z = left.z < right.z ? left.z : right.z;
    uint8_t x_shift=0;
    while (w>32) { w=(w+1)>>1; ++x_shift; }
    const uint8_t *columns=panel_u + panel_offsets_1d[w];
    int8_t dx = ((left.x+right.x)>>1) - (first+end)*4;
    const Rom *patch = G.panel_images + image;
    /* The wall-ray scratch is free after all columns have been drawn. */
    *(const uint8_t **)0xd400 = patch->ptr;
    *(uint8_t *)0xd403 = patch->bank;
    uint8_t cells[28];  /* Fourteen native rows fit on the LCD. */
    for (; x<end && x<20; ++x,top8+=top_step,bottom8+=bottom_step) {
        if (near_z>(int16_t)G.depth[2*x]+16) continue;
        int16_t top=top8>>6, bottom=bottom8>>6;
        if (bottom<=top) bottom=top+1;
        if (top>=14 || bottom<=0) continue;
        int16_t h=bottom-top;
        uint8_t shift=0;
        while (h>32) { h=(h+1)>>1; ++shift; }
        const uint8_t *rows=panel_v + panel_offsets_1d[h];
        uint8_t column=columns[(x-first)>>x_shift];
        uint16_t addr = (uint16_t)column*PANEL_COLUMN_BYTES;
        if (w<=3 && h<=5 && !x_shift && !shift) {
            int8_t dy=((top8+bottom8-64)>>4) - (top+bottom)*4;
            uint8_t phase=0;
            uint8_t ax=dx<0 ? -dx : dx, ay=dy<0 ? -dy : dy;
            if (ax>=2 && ax>=ay) phase=dx<0 ? 1 : 2;
            else if (ay>=2) phase=dy<0 ? 3 : 4;
            if (phase) addr=PANEL_FINE_OFFSET+(phase-1)*PANEL_FINE_BYTES+column*PANEL_FINE_COLUMN;
        }
        *(uint8_t *)0xd402 = panel_v_count[h];
        read_panel_column(patch->ptr+512u+addr+panel_v_start[h], cells);
        uint8_t y=top<0 ? 0 : top, stop=bottom>14 ? 14 : bottom;
        uint8_t row=y-top;
        uint8_t *dst=PERF_TILES+(uint16_t)y*32+x;
        for (; y<stop; ++y,++row,dst+=32) {
            if (dst[512]&16) {
                const uint8_t *cell=cells+2u*rows[row>>shift];
                *dst=*cell++;
                dst[512]=*cell;
            }
        }
    }
}

void draw_switches(void) BANKED {
    int8_t cs = sin128[(uint8_t)(G.yaw+64)], sn = sin128[G.yaw];
    for (uint8_t i=panel_offsets[G.mission]; i<panel_offsets[G.mission+1]; ++i) {
        const Panel *p=&panels[i];
        int16_t dx=p->x-G.x, dy=p->y-G.y;
        if (dx < -520 || dx > 520 || dy < -520 || dy > 520) continue;
        int16_t z=((int32_t)dx*cs+(int32_t)dy*sn)>>6;
        int16_t lat=((int32_t)dy*cs-(int32_t)dx*sn)>>6;
        int16_t dz=(p->half_x*cs+p->half_y*sn)>>6;
        int16_t dl=(p->half_y*cs-p->half_x*sn)>>6;
        int16_t za=z-dz, zb=z+dz, la=lat-dl, lb=lat+dl;
        if ((za<4 && zb<4) || lat < -z-32 || lat > z+32) continue;
        if (za < 4) { la += (int32_t)(lb-la)*(4-za)/(zb-za); za=4; }
        if (zb < 4) { lb += (int32_t)(la-lb)*(4-zb)/(za-zb); zb=4; }
        int16_t height=p->height-G.view_floor*8-41;
        Edge a=project(la,za,height,p->half_height), b=project(lb,zb,height,p->half_height);
        if (a.x < b.x) paint(p,a,b);
    }
}
