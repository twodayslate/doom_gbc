/* Isolated visible-cell traversal prototype. SRAM3 A600..A61F and
   AA30..AA6B are transient after source_seed_owners has returned. */
#define PORTAL_CELL_OF ((uint8_t *)0xa600u)
#define PORTAL_FIRST (*(uint8_t *)0xa614u)
#define PORTAL_END (*(uint8_t *)0xa615u)
#define PORTAL_CURRENT (*(uint8_t *)0xa616u)
#define PORTAL_SP (*(uint8_t *)0xa617u)
typedef struct {uint8_t cell,first,end;} PortalTask;
typedef struct {uint16_t first;uint8_t count,sector;} PortalCell;
typedef char PortalTaskSize[(sizeof(PortalTask)==3u)?1:-1];
typedef char PortalCellSize[(sizeof(PortalCell)==4u)?1:-1];
#define PORTAL_TASKS ((PortalTask *)0xaa30u)
static const Rom portal_rom={242u,(const uint8_t *)0xc000u};

static void portal_normal(void) {
    if(SEG->normal<4u){
        S->nx=SEG->normal==0u ? -1 : SEG->normal==3u ? 1 : 0;
        S->ny=SEG->normal==1u ? 1 : SEG->normal==2u ? -1 : 0;
    }else{
        copy_rom(&portal_rom,PORTAL_NORMALS_OFFSET+(uint16_t)SEG->normal*4u,NODE,4u);
        S->nx=NODE->x;S->ny=NODE->y;
    }
}
static uint8_t portal_contains(uint8_t cell,uint8_t ray) {
    PortalCell rec;
    copy_rom(&portal_rom,(uint16_t)cell*4u,&rec,4u);
    uint16_t edge=rec.first,end=edge+rec.count;
    for(;edge<end;++edge){
        copy_rom(&portal_rom,PORTAL_SEGS_OFFSET+edge*12u,SEG,12u);
        portal_normal();
        int32_t d=read_compiled_plane()-source_multiply16(S->nx,(int16_t)G.x)-source_multiply16(S->ny,(int16_t)G.y);
        if(d<0 || (!ray && !d))return 0;
        if(!d){
            d=source_multiply16(S->nx,S->dx)+source_multiply16(S->ny,S->dy);
            if(d>0)return 0;
            if(!d && source_multiply16(S->nx,S->sn)-source_multiply16(S->ny,S->cs)<0)return 0;
        }
    }
    return 1;
}
static uint8_t portal_find(uint8_t sector,uint8_t ray) {
    uint8_t directory[2],cell;
    copy_rom(&portal_rom,PORTAL_SECTOR_DIRECTORY+(uint16_t)sector*2u,directory,2u);
    uint8_t first=directory[0],end=first+directory[1];
    for(;first<end;++first){
        copy_rom(&portal_rom,PORTAL_SECTOR_CELLS+first,&cell,1u);
        if(portal_contains(cell,ray))return cell;
    }
    return 255;
}
static uint8_t portal_common_owner(void) NAKED {
 __asm
  ld hl,#0xa49e
  ld a,(hl+)
  ld c,a
  ld b,#19
59300$:
  ld a,(hl+)
  cp c
  jr nz,59301$
  dec b
  jr nz,59300$
  ld a,c
  ret
59301$:
  ld a,#255
  ret
 __endasm;
}
static uint8_t portal_seed(void) {
    uint8_t sector=portal_common_owner();
    if(sector!=255u){
        uint8_t strict_cell=portal_find(sector,0);
        if(strict_cell!=255u){source_fill(PORTAL_CELL_OF,20u|((uint16_t)strict_cell<<8));return 1;}
    }
    S->dx=(int16_t)(source_multiply16(S->cs,80)+source_multiply16(S->sn,76));
    S->dy=(int16_t)(source_multiply16(S->sn,80)-source_multiply16(S->cs,76));
    int16_t step_x=(int16_t)((uint16_t)S->sn<<3),step_y=(int16_t)((uint16_t)S->cs<<3);
    for(uint8_t col=0;col<20u;++col){
        uint8_t ray_cell=portal_find(S->owner[col],1);
        if(ray_cell==255)return 0;
        PORTAL_CELL_OF[col]=ray_cell;
        S->dx-=step_x;S->dy+=step_y;
    }
    return 1;
}
static uint8_t portal_push(uint8_t cell,uint8_t first,uint8_t end) {
    if(PORTAL_SP>=20u || cell>=PORTAL_CELL_COUNT)return 0;
    PORTAL_TASKS[PORTAL_SP].cell=cell;
    PORTAL_TASKS[PORTAL_SP].first=first;
    PORTAL_TASKS[PORTAL_SP].end=end;
    ++PORTAL_SP;return 1;
}
static void portal_columns(void) {
    S->start=S->start<=4 ? 0 : (S->start+3)/8;
    S->end=S->end>=157 ? 20 : (S->end+3)/8;
    if(S->start<PORTAL_FIRST)S->start=PORTAL_FIRST;
    if(S->end>PORTAL_END)S->end=PORTAL_END;
}
static uint8_t portal_route(uint8_t neighbor) {
    uint8_t first=20,end=0;
    for(uint8_t col=(uint8_t)S->start;col<(uint8_t)S->end;++col){
        if(PORTAL_CELL_OF[col]!=PORTAL_CURRENT || S->top[col]>=S->bottom[col])continue;
        if(neighbor==255u)return 0;
        PORTAL_CELL_OF[col]=neighbor;
        if(first==20u)first=col;
        end=col+1u;
    }
    if(first==20u)return 1;
    return portal_push(neighbor,first,end);
}
