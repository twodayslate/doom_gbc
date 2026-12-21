/* Optional archived BSP seed experiment. The live renderer has no callers. */
#ifdef PHOBOS_SEED_EXPERIMENT
#pragma bank 255
#include "doom.h"
#include "source_bsp.h"
#include "source_math.inc"
#define NODE ((SourceBspHotNode *)0xa400u)
#define LEAF ((SourceBspLeaf *)0xa41cu)
#define CS (*(int16_t *)0xa4b2u)
#define SN (*(int16_t *)0xa4b4u)
#define RAY_X (*(int16_t *)0xa4b6u)
#define RAY_Y (*(int16_t *)0xa4b8u)
#define TIED (*(uint8_t *)0xa4bau)
#define OWNER ((uint8_t *)0xa49eu)
#define COUNTS ((uint8_t *)0xa4dfu)
/* Private to the source draw; no geometry-program cache can be live here. */
typedef struct { uint16_t child; uint8_t first,end; } SeedTask;
typedef char SeedTaskSize[(sizeof(SeedTask)==4u)?1:-1];
#define TASKS ((SeedTask *)0xa600u)
#define RAYS_X ((int16_t *)0xa680u)
#define RAYS_Y ((int16_t *)0xa6a8u)
static const Rom source=SOURCE_BSP_ROM;
static uint8_t point_side(uint8_t ray) {
 int16_t x=(int16_t)(G.x-NODE->x),y=(int16_t)(G.y-NODE->y);
 if(!NODE->dx){if(!x){TIED=1;if(ray)x=RAY_X;}return x<=0 ? NODE->dy<0 : NODE->dy>0;}
 if(!NODE->dy){if(!y){TIED=1;if(ray)y=RAY_Y;}return y>=0 ? NODE->dx<0 : NODE->dx>0;}
 int32_t d=source_multiply16(NODE->dx,y)-source_multiply16(NODE->dy,x);
 if(!d){TIED=1;if(ray)d=source_multiply16(NODE->dx,RAY_Y)-source_multiply16(NODE->dy,RAY_X);}
 return d<=0;
}
static uint8_t locate(uint8_t ray){
 uint16_t child=SOURCE_BSP_ROOT;uint8_t guard=0;
 while(!(child&SOURCE_BSP_CHILD_LEAF)){
  if(++guard>32u || child>=SOURCE_BSP_NODE_COUNT)return 0;
  copy_rom(&source,SOURCE_BSP_NODES_OFFSET+child*SOURCE_BSP_NODE_BYTES,NODE,SOURCE_BSP_NODE_BYTES);
  child=NODE->children[point_side(ray)];
 }
 if((child&32767u)>=SOURCE_BSP_LEAF_COUNT)return 0;
 copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(child&32767u)*4u,LEAF,4u);
 return 1;
}
static uint8_t column_side(uint8_t col){
 RAY_X=RAYS_X[col];RAY_Y=RAYS_Y[col];return point_side(1);
}
uint8_t source_seed_owners(void) BANKED {
 TIED=0;
 if(!locate(0))return 0;
 if(!TIED){memset(OWNER,LEAF->sector,20u);COUNTS[LEAF->sector]=20;return 1;}
 RAY_X=(int16_t)(source_multiply16(CS,80)+source_multiply16(SN,76));
 RAY_Y=(int16_t)(source_multiply16(SN,80)-source_multiply16(CS,76));
 int16_t step_x=(int16_t)((uint16_t)SN<<3),step_y=(int16_t)((uint16_t)CS<<3);
 for(uint8_t col=0;col<20u;++col){RAYS_X[col]=RAY_X;RAYS_Y[col]=RAY_Y;RAY_X-=step_x;RAY_Y+=step_y;}
 uint16_t child=SOURCE_BSP_ROOT,visits=0;
 uint8_t first=0,end=20,sp=0;
 for(;;){
  while(!(child&SOURCE_BSP_CHILD_LEAF)){
   /* A BSP is a tree: partitioning disjoint column intervals visits every
      node at most once. Bound malformed input/cycles without recursion. */
   if(++visits>SOURCE_BSP_NODE_COUNT || child>=SOURCE_BSP_NODE_COUNT)return 0;
   copy_rom(&source,SOURCE_BSP_NODES_OFFSET+child*SOURCE_BSP_NODE_BYTES,NODE,SOURCE_BSP_NODE_BYTES);
   TIED=0;uint8_t side=point_side(0);
   if(TIED){
    side=column_side(first);uint8_t far_side=column_side(end-1u);
    if(side!=far_side){
     uint8_t lo=first+1u,hi=end-1u;
     while(lo<hi){uint8_t mid=(lo+hi)>>1;if(column_side(mid)==side)lo=mid+1u;else hi=mid;}
     if(sp>=32u)return 0;
     TASKS[sp].child=NODE->children[far_side];TASKS[sp].first=lo;TASKS[sp].end=end;++sp;end=lo;
    }
   }
   child=NODE->children[side];
  }
  if((child&32767u)>=SOURCE_BSP_LEAF_COUNT)return 0;
  copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(child&32767u)*4u,LEAF,4u);
  memset(OWNER+first,LEAF->sector,end-first);COUNTS[LEAF->sector]+=end-first;
  if(!sp)return 1;
  --sp;child=TASKS[sp].child;first=TASKS[sp].first;end=TASKS[sp].end;
 }
}
#endif
