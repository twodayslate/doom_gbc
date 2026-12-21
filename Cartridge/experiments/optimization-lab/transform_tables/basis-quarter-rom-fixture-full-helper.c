#pragma bank 255
#include "doom.h"
#include "source_bsp.h"
#include "source_render.h"
#include "shore_math.inc"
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
typedef struct{int32_t camz,caml,xc,xs,yc,ys,temp;uint8_t si,ci,ss,csign,phase,q;} Lab;
#define LAB ((Lab *)0xa600u)
typedef char LabStateSeparation[(sizeof(SourceState)<=512u)?1:-1];
static const Rom basis_rom[]={{241u,(const uint8_t *)0xc000u},{241u,(const uint8_t *)0xce98u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{241u,(const uint8_t *)0xdd30u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u},{241u,(const uint8_t *)0xebc8u},{0u,(const uint8_t *)0u},{0u,(const uint8_t *)0u}};
void lab_prepare(void) BANKED{
 LAB->camz=shore_multiply16(G.x,S->cs)+shore_multiply16(G.y,S->sn);
 LAB->caml=shore_multiply16(G.y,S->cs)-shore_multiply16(G.x,S->sn);
 LAB->phase=G.yaw&63u;LAB->q=G.yaw>>6;
}
void lab_transform(uint16_t id,ProjectedVertex*out) BANKED{
 if(!basis_rom[LAB->phase].bank){
  out->z=shore_multiply16((int16_t)(out->x-G.x),S->cs)+shore_multiply16((int16_t)(out->y-G.y),S->sn);
  out->l=shore_multiply16((int16_t)(out->y-G.y),S->cs)-shore_multiply16((int16_t)(out->x-G.x),S->sn);
 }else{
  copy_rom(basis_rom+LAB->phase,id*8u,&out->z,8u);
  if(LAB->q==1u){LAB->temp=out->z;out->z=out->l;out->l=-LAB->temp;}
  else if(LAB->q==2u){out->z=-out->z;out->l=-out->l;}
  else if(LAB->q==3u){LAB->temp=out->z;out->z=-out->l;out->l=LAB->temp;}
  out->z-=LAB->camz;out->l-=LAB->caml;
 }
}
