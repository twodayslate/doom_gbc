#pragma bank 255
#include "doom.h"

typedef struct { int16_t x, y, hx, hy; } DoorFace;
#include "door_probes.inc"
#include "door_shades.inc"

#define PROBE_LANE (*(uint8_t *)0xd5ebu)
#define PROBE_BEARING (*(uint8_t *)0xd5ecu)
#define OLD_DEPTH (*(uint16_t *)0xd5f0u)
#define SAVED_EDGE ((uint8_t *)0xd5f2u)

/* Columns 20 and 21 are off the right edge of both hardware tilemaps. */
static void copy_strip(uint8_t from, uint8_t to) NAKED {
    from; to;
    __asm
        ld h,#0xd0
        ld l,a
        ld d,h
        ld b,#14
49520$:
        ld a,(hl)
        ld (de),a
        inc h
        inc h
        inc d
        inc d
        ld a,(hl)
        ld (de),a
        dec h
        dec h
        dec d
        dec d
        ld a,l
        add #32
        ld l,a
        ; Both addresses are within the same row and always wrap together.
        ld a,e
        add #32
        ld e,a
        jr nc,49521$
        inc d
        inc h
49521$:
        dec b
        jr nz,49520$
        ret
    __endasm;
}

int16_t screen_edge(int16_t dx, int16_t dy) BANKED;
void select_door_probe(void) BANKED {
    PROBE_LANE=255;
    uint8_t m=G.mission;
    uint16_t cell=(G.y>>7)*probe_width[m]+(G.x>>7);
    static const Rom door_map = {253, (const uint8_t *)0xc000};
    uint8_t id;
    copy_rom(&door_map, probe_maps[m]+cell, &id, 1);
    if (!id) return;
    uint8_t bearing=id&224;
    if ((uint8_t)(G.yaw-bearing+72)>144) return;
    id&=31;
    const DoorFace *face=probe_faces+probe_offsets[m]+id-1;
    int16_t dx=face->x-(int16_t)G.x, dy=face->y-(int16_t)G.y;
    uint16_t ax=dx<0 ? -dx : dx, ay=dy<0 ? -dy : dy;
    if ((ax<256 && ay<256) || ax>1220 || ay>1220) return;
    int16_t a=screen_edge(dx-face->hx,dy-face->hy);
    int16_t b=screen_edge(dx+face->hx,dy+face->hy);
    if (a>b) { int16_t swap=a; a=b; b=swap; }
    if (b<=0 || a>=160 || a==b || b-a>20) return;
    /* Select the half-tile sample on the opposite side of the physical
       jamb from its tile center. Try the other jamb if both samples agree. */
    for (uint8_t side=0; side<2; ++side) {
        int16_t edge=side ? b : a;
        if (edge<1 || edge>158) continue;
        uint8_t col=edge>>3, center=col*8+4;
        for (uint8_t half=0; half<2; ++half) {
            uint8_t x=col*8+2+4*half;
            if ((x>=a && x<b)==(center>=a && center<b)) continue;
            uint8_t lane=2*col+half;
            if (probe_angle[lane]==probe_center[col]) continue;
            PROBE_LANE=lane;
            PROBE_BEARING=G.yaw+probe_angle[lane];
            copy_strip(col,21);
            return;
        }
    }
}

void stage_door_probe(void) BANKED {
    uint8_t x=PROBE_LANE>>1;
    OLD_DEPTH=G.depth[x*2];
    SAVED_EDGE[0]=((uint8_t *)0xd5b0)[x];
    SAVED_EDGE[1]=((uint8_t *)0xd5d0)[x];
    SAVED_EDGE[2]=SHORE_HEIGHT[x];
    SAVED_EDGE[3]=SHORE_HEIGHT[32+x];
    copy_strip(x,20);
    copy_strip(21,x);
}

void restore_door_column(void) BANKED {
    uint8_t x=PROBE_LANE>>1;
    G.depth[(PROBE_LANE^1)]=OLD_DEPTH;
    ((uint8_t *)0xd5b0)[x]=SAVED_EDGE[0];
    ((uint8_t *)0xd5d0)[x]=SAVED_EDGE[1];
    SHORE_HEIGHT[x]=SAVED_EDGE[2];
    SHORE_HEIGHT[32+x]=SAVED_EDGE[3];
    copy_strip(x,21);
    copy_strip(20,x);
}

/* Raw art is read from ROM so a VRAM transfer cannot interrupt a sample.
   In these scratch buffers normalize hardware flips once, then splice rows. */
static void orient(uint8_t *pixels, uint8_t attr) NAKED {
    pixels; attr;
    __asm
        ld h,d
        ld l,e
        bit 6,a
        jr z,49530$
        push af
        push hl
        ld a,l
        add #14
        ld e,a
        ld d,h
        ld b,#4
49531$:
        ld c,(hl)
        ld a,(de)
        ld (hl+),a
        ld a,c
        ld (de),a
        inc e
        ld c,(hl)
        ld a,(de)
        ld (hl+),a
        ld a,c
        ld (de),a
        dec e
        dec e
        dec e
        dec b
        jr nz,49531$
        pop hl
        pop af
49530$:
        bit 5,a
        ret z
        ld de,#_probe_reverse
        ld b,#16
49532$:
        ld a,(hl)
        add e
        ld c,a
        ld a,d
        adc #0
        push hl
        ld h,a
        ld l,c
        ld a,(hl)
        pop hl
        ld (hl+),a
        dec b
        jr nz,49532$
        ret
    __endasm;
}

static void splice(uint8_t *dst, uint8_t mask) NAKED {
    dst; mask;
    __asm
        ld h,#0xd3
        ld l,#0xc0
        ld b,a
        .rept 16
        ld a,(hl)
        set 4,l
        xor (hl)
        and b
        res 4,l
        xor (hl)
        ld (de),a
        inc e
        inc l
        .endm
        ret
    __endasm;
}

static void recolor(uint8_t *pixels, uint8_t source, uint8_t target) {
    uint8_t code=door_shades[((uint16_t)G.light<<6)+(source<<3)+target];
    if (code==0xe4) return;
    /* Each mask selects one of the four original shades in a row. */
    uint8_t lo[4],hi[4];
    for (uint8_t i=0;i<4;++i,code>>=2) {
        lo[i]=-(code&1); hi[i]=-((code>>1)&1);
    }
    for (uint8_t row=0;row<8;++row,pixels+=2) {
        uint8_t a=pixels[0],b=pixels[1];
        uint8_t s0=~(a|b),s1=a&~b,s2=b&~a,s3=a&b;
        pixels[0]=(s0&lo[0])|(s1&lo[1])|(s2&lo[2])|(s3&lo[3]);
        pixels[1]=(s0&hi[0])|(s1&hi[1])|(s2&hi[2])|(s3&hi[3]);
    }
}

void blend_door_probe(void) BANKED {
    uint8_t lane=PROBE_LANE, col=lane>>1;
    uint8_t mask=(lane&1) ? 0x0f : 0xf0;
    for (uint8_t row=4; row<10; ++row) {
        uint8_t *cell=PERF_TILES+32u*row+col, *sample=cell-col+21;
        uint8_t a=cell[512], b=sample[512];
        if ((a|b)&8 || (a&16) || (b&16)) continue;
        if (*cell==*sample && a==b) continue;
        /* Ordinary texture variation inside one wall needs no extra tile. */
        int16_t delta=(int16_t)G.depth[lane]-OLD_DEPTH;
        if ((a&7)==(b&7) && delta<32 && delta>-32) continue;
        uint8_t slot=DETAIL_COUNT;
        uint8_t *primary=(uint8_t *)0xd3c0, *secondary=(uint8_t *)0xd3d0;
        read_atlas_tile(*cell, primary);
        read_atlas_tile(*sample, secondary);
        orient(primary,a);
        orient(secondary,b);
        uint8_t palette=a&7, sample_palette=b&7;
        if (palette!=sample_palette) {
            /* Keep the bronze door leaf distinct from a gray or olive jamb. */
            if (sample_palette==1) {
                recolor(primary,palette,1);
                palette=1;
            } else recolor(secondary,sample_palette,palette);
        }
        splice(DETAIL_TILES+16u*slot,mask);
        *cell=(G.performance_buffer==2 ? 152 : 192)+slot+(slot>=4 ? 16 : 0);
        cell[512]=palette|8;
        DETAIL_COUNT=slot+1;
    }
}
