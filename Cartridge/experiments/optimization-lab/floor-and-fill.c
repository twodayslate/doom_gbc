#pragma bank 255
#include "doom.h"
#include "source_bsp.h"
#include "source_render.h"
#include "source_trig.inc"
#include "shore_math.inc"
#include "shore_divide.inc"

/* This path owns the old geometry-only plane workspace for one draw. The
   normal renderer, gameplay line cache, and persisted room fan never run
   while it is live. Original BSP ordering supplies the visibility order;
   there is no grid marcher or post-render source-geometry repair here. */
typedef struct {
    uint16_t x,y;
    int32_t z,l;
    int16_t screen;
} ProjectedVertex;
typedef struct {
    SourceBspNode node;
    SourceBspLeaf leaf;
    SourceBspSeg seg;
    uint16_t stack[32];
    uint16_t child,seg_id,leaf_end;
    uint8_t stack_count,closed,col,side;
    uint8_t top[20],bottom[20],owner[20];
    int16_t cs,sn;
    int16_t dx,dy,nx,ny,start,end;
    uint16_t depth;
    int32_t plane,along,across,numerator,denominator;
    uint8_t nc,nf,fc,ff,lo,hi,shade;
    uint8_t owner_count[256];
    uint8_t opaque,sky,same_planes;
} SourceState;
#define S ((SourceState *)0xa400u)
#define NODE ((SourceBspNode *)0xa400u)
#define LEAF ((SourceBspLeaf *)0xa41cu)
#define SEG ((SourceBspSeg *)0xa420u)
#define CANVAS ((uint8_t *)SOURCE_BSP_CANVAS_ADDR)
/* SRAM banks cannot be copied directly to one another. These two records
   use otherwise idle geometry-only back-buffer scratch below its transfer
   code at D2C0; source plane projection touches D269, not this bridge. */
#define A ((ProjectedVertex *)0xd270u)
#define B ((ProjectedVertex *)0xd27eu)
#define VALID ((uint8_t *)0xa100u)
#define VERTICES ((ProjectedVertex *)0xa2d4u)
typedef char SourceStateFit[(sizeof(SourceState)<=1024u)?1:-1];
typedef char SourceVertexSize[(sizeof(ProjectedVertex)==14u)?1:-1];
typedef char SourceVertexPoolFit[(0xa2d4u+14u*SOURCE_BSP_VERTEX_COUNT<=0xbe00u)?1:-1];
static const Rom source=SOURCE_BSP_ROM;

/* SDCC's fixed-struct reload peephole can retain the high-byte address
   after storing depth. A native load establishes both bytes independently;
   volatile alone does not disable that peephole at the release settings. */
typedef char SourceDepthOffset[(offsetof(SourceState,depth)==0xbeu)?1:-1];
static uint16_t source_depth(void) NAKED {
    __asm
        ld hl,#0xa4be
        ld c,(hl)
        inc hl
        ld b,(hl)
        ret
    __endasm;
}

static int32_t divide(int32_t numerator,int32_t denominator) {
    *(int32_t *)0xaf20u=numerator;
    *(int32_t *)0xaf24u=denominator;
    return shore_divide();
}
static int32_t scale32(int32_t value,int8_t factor) {
    *(int32_t *)0xaf38u=value;
    *(int8_t *)0xaf3cu=factor;
    return shore_scale();
}
static uint8_t source_side(void) {
    int16_t x=(int16_t)(G.x-NODE->x);
    int16_t y=(int16_t)(G.y-NODE->y);
    if (!NODE->dx) return x<=0 ? NODE->dy<0 : NODE->dy>0;
    if (!NODE->dy) return y>=0 ? NODE->dx<0 : NODE->dx>0;
    return shore_multiply16(NODE->dx,y)-shore_multiply16(NODE->dy,x)<=0;
}
static void read_vertex(uint16_t id,ProjectedVertex *out) {
    SWITCH_RAM(1);
    if (VALID[id]) {
        memcpy(out,VERTICES+id,sizeof(ProjectedVertex));
        SWITCH_RAM(3);
        return;
    }
    SWITCH_RAM(3);
    copy_rom(&source,SOURCE_BSP_VERTICES_OFFSET+id*SOURCE_BSP_VERTEX_BYTES,out,4u);
    out->z=shore_multiply16((int16_t)(out->x-G.x),S->cs)+
           shore_multiply16((int16_t)(out->y-G.y),S->sn);
    out->l=shore_multiply16((int16_t)(out->y-G.y),S->cs)-
           shore_multiply16((int16_t)(out->x-G.x),S->sn);
    if (out->z>0) {
        int32_t n=scale32(out->l,80);
        int32_t q=divide(n,out->z);
        if (n>0 && *(int32_t *)0xaf28u) ++q;
        q+=80;
        out->screen=q< -64 ? -64 : q>224 ? 224 : (int16_t)q;
    } else out->screen=0;
    SWITCH_RAM(1);
    memcpy(VERTICES+id,out,sizeof(ProjectedVertex));
    VALID[id]=1;
    SWITCH_RAM(3);
}
static uint8_t band_row(uint8_t sector,uint16_t depth) {
    return geometry_source_band(sector,depth);
}
static void source_fill(uint8_t *dst,uint16_t count_ink) NAKED {
 dst;count_ink;
 __asm
  ld h,d
  ld l,e
  ld a,b
  ld b,c
  or a
  jr 60010$
60009$:
  ld (hl+),a
60010$:
  dec b
  jr nz,60009$
  ld (hl),a
  ret
 __endasm;
}
static void solid(uint8_t first,uint8_t end,uint8_t ink) {
 if(first<end) source_fill(CANVAS+(uint16_t)S->col*28u+first,((uint16_t)ink<<8)|(end-first));
}
/* Exact plane-distance thresholds at each four-pixel band center, derived
   from focal 320/3 and eye 41. This is the same four-tone floor ramp as the
   native geometry shader, without a per-pixel divide or extra RAM table. */
static const int8_t far_floor[14]={3,1,-1,-4,-6,-9,-11,-13,-16,-18,-21,-23,-25,-28};
static const int8_t dark_floor[14]={4,3,2,0,-1,-2,-3,-4,-6,-7,-8,-9,-10,-12};
static const int8_t mid_floor[14]={4,4,3,3,2,1,1,0,0,-1,-2,-2,-3,-3};
static const uint8_t source_floor_rows[2048]={7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,1,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,1,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,1,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,1,0,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,0,0,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,0,0,0,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,0,0,0,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,1,0,0,0,0,0,0,0,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,1,0,0,0,0,0,0,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,0,0,0,0,0,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,0,0,0,0,0,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,0,0,0,0,2,2,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,1,0,0,2,2,2,2,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,0,0,2,2,2,2,2,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,1,0,2,2,2,2,2,2,2,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,2,2,2,2,2,2,2,2,2,2,2,2,2,2,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7};
static void floor_span(uint8_t first,uint8_t end,uint8_t sector) {
    int16_t relative=(int16_t)SECT[sector].floor-G.view_floor;
    if (relative< -32) relative=-32;
    if (relative>31) relative=31;
    if(first<end) memcpy(CANVAS+(uint16_t)S->col*28u+first,
       source_floor_rows+(uint16_t)(relative+32)*32u+first,end-first);
}
static uint8_t minimum(uint8_t a,uint8_t b) { return a<b?a:b; }
static uint8_t maximum(uint8_t a,uint8_t b) { return a>b?a:b; }
static uint8_t project_segment(void) {
    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
    S->dx=(int16_t)(B->x-A->x);
    S->dy=(int16_t)(B->y-A->y);
    if (!S->dx && !S->dy) return 0;
    if (!S->dx) { S->nx=S->dy<0?-1:1;S->ny=0; }
    else if (!S->dy) { S->nx=0;S->ny=S->dx<0?1:-1; }
    else {
        uint16_t a=S->dx<0?-S->dx:S->dx;
        uint16_t b=S->dy<0?-S->dy:S->dy;
        while (b) { uint16_t remainder=a%b;a=b;b=remainder; }
        S->nx=S->dy/(int16_t)a;
        S->ny=-S->dx/(int16_t)a;
    }
    S->plane=shore_multiply16(S->nx,(int16_t)(A->x-G.x))+
             shore_multiply16(S->ny,(int16_t)(A->y-G.y));
    if (S->plane<=0) return 0;
    S->start=A->z>0?A->screen:-64;
    S->end=B->z>0?B->screen:224;
    if (S->start>=S->end || S->end<=4 || S->start>156) return 0;
    S->along=shore_multiply16(S->nx,S->cs)+shore_multiply16(S->ny,S->sn);
    S->across=shore_multiply16(S->ny,S->cs)-shore_multiply16(S->nx,S->sn);
    return 1;
}
static uint8_t paint_segment(void) {
    if (!project_segment()) return 1;
    /* A source plane's ray denominator is affine in screen X. Keep its
       unrounded running value separate from the temporary normalized one:
       dividing a pre-rounded step would accumulate a different quotient. */
    S->start=S->start<=4 ? 0 : (S->start+3)/8;
    S->end=S->end>=157 ? 20 : (S->end+3)/8;
    S->denominator=scale32(S->along,80)+
        scale32(S->across,(int8_t)(S->start*8-76));
    S->along=scale32(S->across,8);
    S->across=S->denominator;
    S->numerator=S->plane;
    S->side=0;
    while (S->numerator>104857L) {
        S->numerator/=2;
        ++S->side;
    }
    S->numerator=scale32(S->numerator,5)<<12;
    S->opaque=(SEG->flags&SOURCE_BSP_OPAQUE) || SEG->far==SOURCE_BSP_NO_SECTOR ||
        SECT[SEG->far].ceil<=SECT[SEG->far].floor ||
        SECT[SEG->far].ceil<=SECT[SEG->near].floor ||
        SECT[SEG->far].floor>=SECT[SEG->near].ceil;
    S->sky=!S->opaque && (SECT[SEG->near].flags&2u) && (SECT[SEG->far].flags&2u);
    S->same_planes=S->opaque ? 0 :
        (SECT[SEG->near].ceil==SECT[SEG->far].ceil ? 1u : 0u) |
        (SECT[SEG->near].floor==SECT[SEG->far].floor ? 2u : 0u);
    for (S->col=(uint8_t)S->start;S->col<(uint8_t)S->end;++S->col) {
        S->denominator=S->across;
        S->across+=S->along;
        if (S->top[S->col]>=S->bottom[S->col] || S->owner[S->col]!=SEG->near) continue;
        if (S->denominator<=0) return 0;
        for (uint8_t shift=0;shift<S->side;++shift) {
            S->denominator/=2;
        }
        if (!S->denominator) return 0;
        int32_t depth=divide(S->numerator,S->denominator);
        if (depth<1) depth=1;
        if (depth>32767) return 0;
        S->depth=(uint16_t)depth;
        S->nc=band_row(S->sky ? SEG->far : SEG->near,source_depth()|32768u);
        S->nf=band_row(SEG->near,S->depth);
        if (!S->opaque) {
            /* Doom joins two sky ceilings at the far ceiling height,
               regardless of either sector's nominal sky plane height. */
            S->fc=S->sky || (S->same_planes&1u) ? S->nc :
                band_row(SEG->far,S->depth|32768u);
            S->ff=(S->same_planes&2u) ? S->nf : band_row(SEG->far,S->depth);
        }
        S->lo=S->top[S->col];S->hi=S->bottom[S->col];
        solid(S->lo,minimum(S->hi,S->nc),0);
        floor_span(maximum(S->lo,S->nf),S->hi,SEG->near);
        if (S->opaque) {
            S->shade=5u-SEG->axis;
            if (S->depth>=288u) --S->shade;
            solid(maximum(S->lo,S->nc),minimum(S->hi,S->nf),S->shade);
            S->top[S->col]=S->hi;
        } else {
            if (!S->sky && (SEG->flags&SOURCE_BSP_HAS_UPPER) && S->fc>S->nc)
                solid(maximum(S->lo,S->nc),minimum(S->hi,minimum(S->nf,S->fc)),7);
            if (S->ff<S->nf) solid(maximum(S->lo,maximum(S->nc,S->ff)),minimum(S->hi,S->nf),6);
            /* An absent upper texture exposes the farther sector; it
               cannot contribute an opaque upper-face clipping boundary. */
            S->top[S->col]=maximum(S->lo,S->nc);
            if (SEG->flags&SOURCE_BSP_HAS_UPPER)
                S->top[S->col]=maximum(S->top[S->col],S->fc);
            S->bottom[S->col]=minimum(S->hi,minimum(S->nf,S->ff));
            S->owner[S->col]=SEG->far;
        }
        /* Each touched ray leaves its previous source owner exactly once.
           Closed rays never become candidates for another source seg. */
        --S->owner_count[SEG->near];
        if (S->top[S->col]>=S->bottom[S->col]) {
            ++S->closed;
            G.depth[S->col*2u]=S->depth;
            G.depth[S->col*2u+1u]=S->depth;
        } else ++S->owner_count[SEG->far];
    }
    return 1;
}
static void release_workspace(void) {
    /* The shared S1 vertex pool replaced all old heading cache entries.
       Invalidate their epochs even on a conservative mid-frame fallback. */
    SWITCH_RAM(1);
    memset(VALID,0,256u);
    G.footing_block=65535u;
    SWITCH_RAM(0);
}
uint8_t render_source_bsp(void) BANKED {
    if (G.mission) { SWITCH_RAM(0);return 0; }
    SWITCH_RAM(1);
    memset(VALID,0,SOURCE_BSP_VERTEX_COUNT);
    SWITCH_RAM(3);
    memset(S,0,sizeof(SourceState));
    memset(CANVAS,0,560u);
    memset(S->bottom,28u,20u);
    S->cs=source_sin[(uint8_t)(G.yaw+64u)];S->sn=source_sin[G.yaw];
    /* Locate the original leaf independently of the importer's canonical
       grid-sector aliases; source seg ownership uses original live IDs. */
    S->child=SOURCE_BSP_ROOT;
    uint8_t guard=0;
    while (!(S->child&SOURCE_BSP_CHILD_LEAF)) {
        if (++guard>32u || S->child>=SOURCE_BSP_NODE_COUNT) { release_workspace();return 0; }
        copy_rom(&source,SOURCE_BSP_NODES_OFFSET+S->child*28u,NODE,28u);
        S->child=NODE->children[source_side()];
    }
    copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(S->child&32767u)*4u,LEAF,4u);
    memset(S->owner,LEAF->sector,20u);
    S->owner_count[LEAF->sector]=20u;
    S->child=SOURCE_BSP_ROOT;
    for (;;) {
        while (!(S->child&SOURCE_BSP_CHILD_LEAF)) {
            if (S->child>=SOURCE_BSP_NODE_COUNT || S->stack_count>=32u) { release_workspace();return 0; }
            copy_rom(&source,SOURCE_BSP_NODES_OFFSET+S->child*28u,NODE,28u);
            S->side=source_side();
            S->stack[S->stack_count++]=NODE->children[S->side^1u];
            S->child=NODE->children[S->side];
        }
        if ((S->child&32767u)>=SOURCE_BSP_LEAF_COUNT) { release_workspace();return 0; }
        copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(S->child&32767u)*4u,LEAF,4u);
        /* All directed segs in a source leaf have its original sector.
           With no open ray owning that sector none can alter this canvas. */
        if (!S->owner_count[LEAF->sector]) goto next_leaf;
        S->leaf_end=LEAF->first+LEAF->count;
        for (S->seg_id=LEAF->first;S->seg_id<S->leaf_end;++S->seg_id) {
            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);
            if (SEG->near==SEG->far || !S->owner_count[SEG->near]) continue;
            if (SEG->a>=SOURCE_BSP_VERTEX_COUNT || SEG->b>=SOURCE_BSP_VERTEX_COUNT || !paint_segment()) {
                release_workspace();return 0;
            }
            if (S->closed==20u) { release_workspace();return 1; }
        }
next_leaf:
        if (!S->stack_count) break;
        S->child=S->stack[--S->stack_count];
    }
    release_workspace();return 0;
}
