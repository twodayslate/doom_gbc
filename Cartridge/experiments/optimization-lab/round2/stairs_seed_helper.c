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
uint8_t lab_seed_owners(void) BANKED {
 TIED=0;
 if(!locate(0))return 0;
 if(!TIED){memset(OWNER,LEAF->sector,20u);COUNTS[LEAF->sector]=20;return 1;}
 RAY_X=(int16_t)(source_multiply16(CS,80)+source_multiply16(SN,76));
 RAY_Y=(int16_t)(source_multiply16(SN,80)-source_multiply16(CS,76));
 int16_t step_x=(int16_t)((uint16_t)SN<<3),step_y=(int16_t)((uint16_t)CS<<3);
 for(uint8_t col=0;col<20u;++col){
  if(!locate(1))return 0;
  OWNER[col]=LEAF->sector;++COUNTS[LEAF->sector];
  RAY_X-=step_x;RAY_Y+=step_y;
 }
 return 1;
}
