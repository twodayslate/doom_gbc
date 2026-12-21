#pragma bank 255
#include "doom.h"
#include "source_bsp.h"
#include "source_render.h"
#include "source_trig.inc"
#include "source_math.inc"
#include "shore_divide.inc"

/* This path owns the old geometry-only plane workspace for one draw. The
   normal renderer, gameplay line cache, and persisted room fan never run
   while it is live. Original BSP ordering supplies the visibility order;
   there is no grid marcher or post-render source-geometry repair here. */
typedef char SourceBspCompiledSegSize[(sizeof(SourceBspCompiledSeg)==12u)?1:-1];
typedef struct {
    uint16_t x,y;
    int32_t z,l;
    int16_t screen;
} ProjectedVertex;
typedef struct {
    SourceBspNode node;
    SourceBspLeaf leaf;
    SourceBspCompiledSeg seg;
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
#define NODE ((SourceBspHotNode *)0xa400u)
#define LEAF ((SourceBspLeaf *)0xa41cu)
#define SEG ((SourceBspCompiledSeg *)0xa420u)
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
typedef char SourceDepthOffset[(offsetof(SourceState,depth)==0xc2u)?1:-1];
static uint16_t source_depth(void) NAKED {
    __asm
        ld hl,#0xa4c2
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
    return source_multiply16(NODE->dx,y)-source_multiply16(NODE->dy,x)<=0;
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
    out->z=source_multiply16((int16_t)(out->x-G.x),S->cs)+
           source_multiply16((int16_t)(out->y-G.y),S->sn);
    out->l=source_multiply16((int16_t)(out->y-G.y),S->cs)-
           source_multiply16((int16_t)(out->x-G.x),S->sn);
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
  push bc
  ld a,#28
  sub c
  ld l,a
  ld h,#0
  ld bc,#60020$
  add hl,bc
  pop bc
  push hl
  ld h,d
  ld l,e
  ld a,b
  ret
60020$:
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ld (hl+),a
  ret
 __endasm;
}
static void solid(uint8_t first,uint8_t end,uint8_t ink) {
 if(first<end) source_fill(CANVAS+(uint16_t)S->col*28u+first,((uint16_t)ink<<8)|(end-first));
}
/* Live floor-height rows preserve the original four-tone distance ramp. */
#include "source_floor_rows.inc"
static void floor_span(uint8_t first,uint8_t end,uint8_t sector) {
    int16_t relative=(int16_t)SECT[sector].floor-G.view_floor;
    if (relative< -32) relative=-32;
    if (relative>31) relative=31;
    if(first<end) memcpy(CANVAS+(uint16_t)S->col*28u+first,
       source_floor_rows+(uint16_t)(relative+32)*32u+first,end-first);
}
static uint8_t minimum(uint8_t a,uint8_t b) { return a<b?a:b; }
static uint8_t maximum(uint8_t a,uint8_t b) { return a>b?a:b; }
typedef char SourceCompiledPlaneOffset[(offsetof(SourceState,seg)+offsetof(SourceBspCompiledSeg,plane)==0x29u)?1:-1];
static int32_t read_compiled_plane(void) NAKED {
    __asm
        ld hl,#0xa429
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld e,(hl)
        ld a,e
        add a,a
        sbc a,a
        ld d,a
        ret
    __endasm;
}
/* Both projected endpoints at z==0 need a finite-segment test. A line
   through the camera crosses the screen only if its lateral coordinates
   straddle zero (endpoints included). SRAM/WRAM addresses are A/B ABI above. */
static uint8_t near_edge_visible(void) NAKED {
 __asm
  ld hl,#0xd274
  ld a,(hl+)
  or (hl)
  inc hl
  or (hl)
  ld c,a
  inc hl
  ld a,(hl)
  bit 7,a
  jr nz,60103$
  or c
  jr nz,60101$
60103$:
  ld hl,#0xd282
  ld a,(hl+)
  or (hl)
  inc hl
  or (hl)
  ld c,a
  inc hl
  ld a,(hl)
  bit 7,a
  jr nz,60104$
  or c
  jr nz,60101$
60104$:
  ld a,(#0xd277)
  ld hl,#0xd285
  or (hl)
  bit 7,a
  jr nz,60102$
  ld a,(#0xd27b)
  ld hl,#0xd289
  xor (hl)
  bit 7,a
  jr nz,60101$
  ld hl,#0xd278
  ld a,(hl+)
  or (hl)
  inc hl
  or (hl)
  inc hl
  or (hl)
  jr z,60101$
  ld hl,#0xd286
  ld a,(hl+)
  or (hl)
  inc hl
  or (hl)
  inc hl
  or (hl)
  jr z,60101$
60102$:
  xor a
  ret
60101$:
  ld a,#1
  ret
 __endasm;
}
static uint8_t project_segment(void) {
    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (!near_edge_visible()) return 0;
    if (SEG->normal<4u) {
        S->nx=SEG->normal==0u ? -1 : SEG->normal==3u ? 1 : 0;
        S->ny=SEG->normal==1u ? 1 : SEG->normal==2u ? -1 : 0;
    } else {
        copy_rom(&source,SOURCE_BSP_NORMALS_OFFSET+(uint16_t)SEG->normal*4u,NODE,4u);
        S->nx=NODE->x;S->ny=NODE->y;
    }
    S->plane=read_compiled_plane()-source_multiply16(S->nx,(int16_t)G.x)-source_multiply16(S->ny,(int16_t)G.y);
    if (S->plane<0) return 0;
    S->start=A->z>0?A->screen:-64;
    S->end=B->z>0?B->screen:224;
    if (S->start>=S->end || S->end<=4 || S->start>156) return 0;
    S->along=source_multiply16(S->nx,S->cs)+source_multiply16(S->ny,S->sn);
    S->across=source_multiply16(S->ny,S->cs)-source_multiply16(S->nx,S->sn);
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
        if (*(int8_t *)((uint8_t *)&S->denominator+3)<0 || !S->denominator) {
            if (!S->plane) continue;
            return 0;
        }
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
        copy_rom(&source,SOURCE_BSP_NODES_OFFSET+S->child*SOURCE_BSP_NODE_BYTES,NODE,SOURCE_BSP_NODE_BYTES);
        S->child=NODE->children[source_side()];
    }
    copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(S->child&32767u)*4u,LEAF,4u);
    memset(S->owner,LEAF->sector,20u);
    S->owner_count[LEAF->sector]=20u;
    S->child=SOURCE_BSP_ROOT;
    for (;;) {
        while (!(S->child&SOURCE_BSP_CHILD_LEAF)) {
            if (S->child>=SOURCE_BSP_NODE_COUNT || S->stack_count>=32u) { release_workspace();return 0; }
            copy_rom(&source,SOURCE_BSP_NODES_OFFSET+S->child*SOURCE_BSP_NODE_BYTES,NODE,SOURCE_BSP_NODE_BYTES);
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
            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*SOURCE_BSP_SEG_BYTES,SEG,SOURCE_BSP_SEG_BYTES);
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
