#pragma bank 255
#include "doom.h"
#include "sin128.inc"
#include "shore_math.inc"
#include "shore_divide.inc"
#define SHORE_NUMERATOR (*(int32_t *)0xaf20u)
#define SHORE_DENOMINATOR (*(int32_t *)0xaf24u)
#define SHORE_SCALE_INPUT (*(int32_t *)0xaf38u)
#define SHORE_SCALE_FACTOR (*(int8_t *)0xaf3cu)
static int32_t scale_shore(int32_t value,int8_t factor) {
    SHORE_SCALE_INPUT=value;SHORE_SCALE_FACTOR=factor;
    return shore_scale();
}
static int32_t divide_shore(int32_t numerator,int32_t denominator) {
    SHORE_NUMERATOR=numerator;SHORE_DENOMINATOR=denominator;
    return shore_divide();
}
typedef struct { int16_t ax, ay, bx, by; int16_t nx, ny; uint8_t sector; } Shore;
#include "shore_geometry.inc"
#include "shore_clip.inc"

/* Horizontal projection uses an 80-pixel focal length. Retain the camera
   dot products' six fractional bits through the division, so two edges
   sharing a vertex also share its exact rounded LCD boundary. */
static int16_t shore_endpoint(int32_t depth,int32_t lateral) {
    if (lateral<=-depth) return -64;
    if (lateral>=depth) return 224;
    int32_t scaled=scale_shore(lateral,80);
    return scaled<0 ? 80-(int16_t)divide_shore(-scaled+depth/2,depth)
                    : 80+(int16_t)divide_shore(scaled+depth/2,depth);
}

/* This pass runs inside the shared BG tile allocator, after aiming and before
   actors. Its row scratch is dead before XS/YS are used for sprite sampling. */
#define DRY_ROWS ((uint8_t *)0xae80u)
#define VALID_ROWS ((uint8_t *)0xaec0u)
#define RISER_ROWS ((uint8_t *)0xae90u)
#define RISER_BITS (*(uint16_t *)0xaf5cu)
#define DMA_TILE ((uint8_t *)0xbf80u)
void load_shore_tile(uint16_t cell) BANKED;
void publish_shore_tile(uint16_t cell) BANKED;
#include "shore_packed.inc"
#include "shore_static.h"
/* Coplanar hazard floors can have two dry intervals in one tile. Compose the
   final coverage once, using the same safe tile leases as sprite overflow. */
static void paint_shore_tile(uint16_t cell,uint16_t dry,uint16_t valid) {
    if (!valid) return;
    uint16_t riser=RISER_BITS;
    if (dry==65535u || (!dry && valid==65535u && !riser)) {
        PERF_TILES[cell]=1;PERF_ATTR[cell]=dry ? 9 : 14;
        return;
    }
    if (valid==65535u && !riser && try_static_shore(cell,dry)) return;
    if (valid!=65535u) {
        uint8_t attr=PERF_ATTR[cell];
        /* Retained dry floor still belongs to the brown ink after this tile
           switches palettes. Only retained walls collapse to neutral shades. */
        *(uint8_t *)0xaf56=(attr&15)==9 ? 2 : (attr&7)!=6;
        load_shore_tile(cell);
    }
    write_packed_shore(dry,valid);
    publish_shore_tile(cell);
}
#include "shore_dispatch.inc"


typedef struct { uint8_t start,end; int32_t step,y; } ShoreRaster;
#include "shore_raster.inc"
#define SHORE_PIXELS ((uint8_t *)0xa800u)
#define SHORE_RECORD ((ShoreRaster *)0xaf00u)
#define SHORE_CUTS ((uint8_t *)0xaf90u)
#define SHORE_FLIPS ((uint8_t *)0xafa0u)
#define EDGE_FLIPS ((uint8_t *)0xaf80u)
#include "shore_sort.inc"
#include "shore_half.inc"
#include "shore_column.inc"


void paint_shore_planes(void) BANKED {
    uint8_t count=shoreCount[G.mission], n=0;
    if (!count || geometry_only || (SECT[G.zone].flags&192)!=128) return;
    int8_t cs=sin128[(uint8_t)(G.yaw+64)], sn=sin128[G.yaw];
    int16_t height=(G.view_floor-SECT[shoreLines[shoreOffset[G.mission]].sector].floor)*8+41;
    if (height<=0 || height>128) return;
    uint16_t floor_scale=((uint16_t)height*320u)/3u;
    const Shore *s=shoreLines+shoreOffset[G.mission];
    for (uint8_t i=0;i<count;++i,++s) {
        int16_t ax=s->ax-(int16_t)G.x, ay=s->ay-(int16_t)G.y;
        int16_t bx=s->bx-(int16_t)G.x, by=s->by-(int16_t)G.y;
        int32_t az=shore_multiply(ax,cs)+shore_multiply(ay,sn);
        int32_t bz=shore_multiply(bx,cs)+shore_multiply(by,sn);
        if (az<=0 && bz<=0) continue;
        int16_t sx=0,ex=0;
        if (az>0) sx=shore_endpoint(az,shore_multiply(ay,cs)-shore_multiply(ax,sn));
        if (bz>0) ex=shore_endpoint(bz,shore_multiply(by,cs)-shore_multiply(bx,sn));
        if (az<=0 || bz<=0) {
            /* Clip a crossing to the forward half-plane. Its projection
               tends to the side selected by the lateral value at Z=0.
               Rotation preserves this determinant's sign; computing it in
               world units avoids overflowing two 32-bit camera products. */
            int32_t side=shore_multiply16(ay,bx)-shore_multiply16(ax,by);
            if (!side) continue;
            if (az<=0) sx=side<0 ? -64 : 224;
            else ex=side>0 ? -64 : 224;
        }
        if (sx>ex) { int16_t t=sx;sx=ex;ex=t; }
        if (sx==ex || ex<0 || sx>159) continue;
        int32_t distance=shore_multiply(ax,s->nx)+shore_multiply(ay,s->ny);
        if (!distance) continue;
        int16_t along=s->nx*cs+s->ny*sn, across=s->ny*cs-s->nx*sn;
        int32_t step=divide_shore(shore_multiply16(floor_scale,across)*4,scale_shore(distance,80));
        if (step < -4194304 || step > 4194304) continue;
        ShoreRaster *edge=SHORE_RECORD;
        edge->start=((sx<0 ? 0 : sx)+1u & 252u)+2u;
        edge->end=ex>160 ? 160 : ex;
        if (edge->start>=edge->end) continue;
        edge->step=step*4;
        edge->y=56L*256+divide_shore(shore_multiply16(floor_scale,along)*4,distance)+scale_shore(step,edge->start-80)+step/2+128;
        EDGE_FLIPS[n]=distance>0;
        edge_raster(SHORE_PIXELS+(uint16_t)n*160,edge);
        ++n;
    }
    if (!n) return;
    if (height==41) {
        /* Physical bank 510, immediately after the 8192-byte slope atlas. */
        static const Rom risers={254,(const uint8_t *)0xe000};
        copy_rom(&risers,56u*G.mission,(void *)0xaf10,56);
    }
    else for (uint8_t y=0;y<56;++y) {
        uint16_t extent=(uint16_t)y*(height+shoreDrop[G.mission])/height;
        ((uint8_t *)0xaf10)[y]=extent>56 ? 112 : 56+extent;
    }
    for (uint8_t col=0;col<20;++col) {
        clear_shore_masks();
        uint16_t clipping=0;
        if (height==41) clipping=shore_column_clips(col);
        else for (uint8_t half=0;half<2;++half) {
            uint16_t depth=G.depth[col*2+half];
            uint8_t minimum;
            uint16_t first=depth ? 55+floor_scale/depth : 112;
            minimum=first<56 ? 56 : first>112 ? 112 : first;
            clipping|=half ? (uint16_t)minimum<<8 : minimum;
        }
        fill_shore_column(((uint16_t)n<<8)|col*8,clipping);
        dispatch_shore_column(col);
        if (!(col&3)) poll_controls();
    }
}
