#pragma bank 255
#include "doom.h"
#include "room_spans.h"
#include "plane_projected.h"
#include "plane_memory.h"
#include "plane_floor_guard.h"
#include "opaque_memory.h"
#include "sin128.inc"
#include "plane_geometry.inc"
#include "shore_math.inc"
#include "shore_divide.inc"

typedef char ProjectedPlaneLayout[(sizeof(ProjectedPlane)==14 &&
    offsetof(ProjectedPlane,near)==8 && offsetof(ProjectedPlane,start)==10 &&
    offsetof(ProjectedPlane,floor)==12) ? 1 : -1];
#define PLANE_MAP ((PlaneMap *)0xae70u)
#define DIRECTORY ((uint16_t *)0xb000u)
typedef char PlaneDirectoryDoesNotOverlapFaceCompat[(PLANE_GEOMETRY_INDEX_CACHE_BYTES<=0x280u) ? 1 : -1];
#define REFERENCES ((uint8_t *)(0xb000u+PLANE_MAP->references))
#define FACE_COMPAT ((uint8_t *)0xb280u)
#define CEIL_COMPAT ((uint8_t *)0xb2a0u)
#define DEPTHS ((uint8_t *)0xb390u)
#define EVENTS ((uint8_t *)0xae00u)
#define HEIGHT_DRAWN ((uint8_t *)0xae60u)
#define AZ (*(int32_t *)0xaf00u)
#define BZ (*(int32_t *)0xaf04u)
#define DISTANCE (*(int32_t *)0xaf08u)
#define QBASE (*(int32_t *)0xaf0cu)
#define QSTEP (*(int32_t *)0xaf10u)
#define CS (*(int8_t *)0xaf16u)
#define SN (*(int8_t *)0xaf17u)
#define SX (*(int16_t *)0xaf18u)
#define EX (*(int16_t *)0xaf1au)
#define NUMERATOR (*(int32_t *)0xaf20u)
#define DENOMINATOR (*(int32_t *)0xaf24u)
#define SCALE_INPUT (*(int32_t *)0xaf38u)
#define SCALE_FACTOR (*(int8_t *)0xaf3cu)
#define ALONG (*(int16_t *)0xaf48u)
#define ACROSS (*(int16_t *)0xaf4au)
#define AX (*(int16_t *)0xaf50u)
#define AY (*(int16_t *)0xaf52u)
#define BX (*(int16_t *)0xaf54u)
#define BY (*(int16_t *)0xaf56u)
#define EDGE ((PlaneBoundary *)0xaf60u)
static __at (0xaf6c) uint16_t projected_source_id;
#define SOURCE_ID projected_source_id

/* The untextured stationary backdrop occupies these bytes only after the
   caller has invalidated the pose cache. Small complete sets retain their
   Q16 coefficients. Overflow sets cache original IDs and exact signed24
   distances for every original range candidate instead. */
typedef struct {
    int16_t ax,ay,bx,by;
    uint8_t near,far,u[3],v[3];
    uint16_t source_id;
} CachedPlane;
typedef char CachedPlaneSize[(sizeof(CachedPlane)==18 && 31u*sizeof(CachedPlane)<=560u) ? 1 : -1];
#define CACHED_PLANES ((CachedPlane *)0xb600u)
typedef struct { uint16_t source_id;uint8_t distance[3]; } RawCachedPlane;
typedef char RawCachedPlaneSize[(sizeof(RawCachedPlane)==5 && 112u*sizeof(RawCachedPlane)==560u) ? 1 : -1];
#define RAW_CACHED_PLANES ((RawCachedPlane *)0xb600u)
#define CACHE_VALID (*(uint8_t *)PLANE_CACHE_VALID_ADDR)
#define CACHE_X (*(uint16_t *)PLANE_CACHE_X_ADDR)
#define CACHE_Y (*(uint16_t *)PLANE_CACHE_Y_ADDR)
#define CACHE_MISSION (*(uint8_t *)PLANE_CACHE_MISSION_ADDR)
#define CACHE_COUNT (*(uint8_t *)PLANE_CACHE_COUNT_ADDR)
#define CACHED_U (*(int32_t *)0xaf28u)
#define CACHED_V (*(int32_t *)0xaf2cu)

void reconcile_plane_crossings(void) BANKED;
void stage_source_plane_surface(uint16_t source_id,uint8_t near,uint8_t far) BANKED;

/* The plane numerator is a signed sixteen-bit dot product times 8192.
   Assemble its four result bytes directly instead of multiplying twice. */
static int32_t plane_numerator(int16_t value) NAKED {
    value;
    __asm
        ld a,e
        and #7
        rrca
        rrca
        rrca
        ld b,a
        ld c,#0
        ld a,e
        srl a
        srl a
        srl a
        ld e,a
        ld a,d
        and #7
        rrca
        rrca
        rrca
        or e
        ld e,a
        sra d
        sra d
        sra d
        ret
    __endasm;
}

/* DEBC is the signed input and output. Save its double, then add that to
   its octuple; the setup bounds keep every result within signed32. */
static int32_t plane_times_ten(int32_t value) NAKED {
    value;
    __asm
        sla c
        rl b
        rl e
        rl d
        push de
        push bc
        .rept 2
            sla c
            rl b
            rl e
            rl d
        .endm
        pop hl
        add hl,bc
        ld c,l
        ld b,h
        pop hl
        ld a,e
        adc a,l
        ld e,a
        ld a,d
        adc a,h
        ld d,a
        ret
    __endasm;
}

static int32_t scale_plane(int32_t value,int8_t factor) {
    SCALE_INPUT=value;SCALE_FACTOR=factor;return shore_scale();
}
static int32_t divide_plane(int32_t numerator,int32_t denominator) {
    NUMERATOR=numerator;DENOMINATOR=denominator;return shore_divide();
}
static int16_t endpoint(int32_t depth,int32_t lateral) {
    if (lateral<=-depth) return -64;
    if (lateral>=depth) return 224;
    int32_t scaled=scale_plane(lateral,80);
    /* Samples are integer LCD centers and coverage is start<=x<end.
       Ceil both projected endpoints; nearest rounding admits exterior rays. */
    return scaled<0 ? 80-(int16_t)divide_plane(-scaled,depth)
                    : 80+(int16_t)divide_plane(scaled+depth-1,depth);
}
static const Rom plane_inverse_source={250,(const uint8_t *)0xc000};
/* DEBC=q. Only seventeen positive reciprocal bits reach the lookup. */
static uint8_t inverse_depth(int32_t q) NAKED {
    q;
    __asm
        bit 7,d
        jr nz,54102$
        ld a,d
        or a
        jr nz,54103$
        ld a,e
        cp #2
        jr nc,54103$
        or a
        jr nz,54100$
        ld a,b
        cp #2
        jr c,54102$
54100$:
        ld a,c
        swap a
        and #15
        ld l,a
        ld a,b
        swap a
        and #240
        or l
        ld c,a
        ld a,b
        swap a
        and #15
        ld l,a
        ld a,e
        swap a
        and #16
        or l
        ld b,a
        ld de,#1
        push de
        ld de,#0xaf70
        push de
        ld de,#_plane_inverse_source
        call _copy_rom
        ld a,(#0xaf70)
        ret
54102$:
        xor a
        ret
54103$:
        ld a,#1
        ret
    __endasm;
}

/* Exact signed division by eight and eighty for the cached dot products.
   Divide80 first removes four binary bits, then performs four base256
   division-by-five steps with a260-byte quotient table. */
static int32_t plane_eighth(int32_t value) NAKED {
    value;
    __asm
        bit 7,d
        jr z,54400$
        ld a,c
        add #7
        ld c,a
        ld a,b
        adc #0
        ld b,a
        ld a,e
        adc #0
        ld e,a
        ld a,d
        adc #0
        ld d,a
54400$:
        .rept 3
            sra d
            rr e
            rr b
            rr c
        .endm
        ret
    __endasm;
}
static const uint8_t plane_divide_five[260]={
0,0,0,0,0,1,1,1,1,1,2,2,2,2,2,3,3,3,3,3,4,4,4,4,4,5,5,5,5,5,6,6,6,6,6,7,7,7,7,7,8,8,8,8,8,9,9,9,9,9,10,10,10,10,10,11,11,11,11,11,12,12,12,12,12,13,13,13,13,13,14,14,14,14,14,15,15,15,15,15,16,16,16,16,16,17,17,17,17,17,18,18,18,18,18,19,19,19,19,19,20,20,20,20,20,21,21,21,21,21,22,22,22,22,22,23,23,23,23,23,24,24,24,24,24,25,25,25,25,25,26,26,26,26,26,27,27,27,27,27,28,28,28,28,28,29,29,29,29,29,30,30,30,30,30,31,31,31,31,31,32,32,32,32,32,33,33,33,33,33,34,34,34,34,34,35,35,35,35,35,36,36,36,36,36,37,37,37,37,37,38,38,38,38,38,39,39,39,39,39,40,40,40,40,40,41,41,41,41,41,42,42,42,42,42,43,43,43,43,43,44,44,44,44,44,45,45,45,45,45,46,46,46,46,46,47,47,47,47,47,48,48,48,48,48,49,49,49,49,49,50,50,50,50,50,51,51,51,51,51
};
static int32_t plane_eightieth(int32_t value) NAKED {
    value;
    __asm
        xor a
        ld (#0xaf70),a
        bit 7,d
        jr z,54410$
        inc a
        ld (#0xaf70),a
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
        ld a,#0
        sbc e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
54410$:
        .rept 4
            srl d
            rr e
            rr b
            rr c
        .endm
        ld hl,#0xaf71
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld de,#0xaf7b
        xor a
        ld (#0xaf75),a
        ld a,#4
        ld (#0xaf7d),a
54411$:
        ld a,(#0xaf75)
        ld (#0xaf76),a
        add (hl)
        push hl
        ld (#0xaf77),a
        ld c,a
        ld b,#0
        rl b
        ld hl,#_plane_divide_five
        add hl,bc
        ld a,(hl)
        ld (#0xaf7c),a
        ld b,a
        add a,a
        add a,a
        add b
        ld b,a
        ld a,(#0xaf77)
        sub b
        ld (#0xaf75),a
        ld a,(#0xaf76)
        ld b,a
        swap a
        add b
        ld b,a
        add a,a
        add b
        ld b,a
        ld a,(#0xaf7c)
        add b
        ld (de),a
        dec de
        pop hl
        dec hl
        ld a,(#0xaf7d)
        dec a
        ld (#0xaf7d),a
        jr nz,54411$
        ld hl,#0xaf78
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ld a,(#0xaf70)
        or a
        ret z
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
        ld a,#0
        sbc e
        ld e,a
        ld a,#0
        sbc d
        ld d,a
        ret
    __endasm;
}
static int32_t cached_coefficient(const uint8_t *p) {
    return (int32_t)(int8_t)p[2]*65536L+*(const uint16_t *)p;
}
static uint8_t prepare_plane_cache(void) {
    if (CACHE_VALID && CACHE_X==G.x && CACHE_Y==G.y &&
        CACHE_MISSION==G.mission)
        return CACHE_VALID==1 ? 1 : CACHE_VALID==3 ? 2 : 0;
    const Rom *data=plane_geometry_maps+G.mission;
    CACHE_VALID=0;CACHE_COUNT=0;
    CACHE_X=G.x;CACHE_Y=G.y;CACHE_MISSION=G.mission;
    for (uint16_t index=0;index<PLANE_MAP->count;++index) {
        copy_rom(data,PLANE_MAP->boundaries+12u*index,EDGE,sizeof(PlaneBoundary));
        AX=EDGE->ax-(int16_t)G.x;AY=EDGE->ay-(int16_t)G.y;
        BX=EDGE->bx-(int16_t)G.x;BY=EDGE->by-(int16_t)G.y;
        if ((AX>1020 && BX>1020) || (AX< -1020 && BX< -1020) ||
            (AY>1020 && BY>1020) || (AY< -1020 && BY< -1020)) continue;
        DISTANCE=shore_multiply(AX,EDGE->nx)+shore_multiply(AY,EDGE->ny);
        if (!DISTANCE && !((AX<0 && BX>0) || (AX>0 && BX<0) ||
                           (AY<0 && BY>0) || (AY>0 && BY<0))) continue;
        if (!CACHE_VALID && CACHE_COUNT==31) {
            /* Compact forward: every five-byte destination ends before the
               next unread eighteen-byte source. The current EDGE and its
               exact DISTANCE remain intact while the prefix is converted. */
            uint8_t count=0;
            for (uint8_t prior=0;prior<31;++prior) {
                CachedPlane *c=CACHED_PLANES+prior;
                if (c->v[2]!=(c->v[1]&128 ? 255 : 0)) { CACHE_VALID=2;return 0; }
                RawCachedPlane *raw=RAW_CACHED_PLANES+count++;
                raw->source_id=c->source_id;
                memcpy(raw->distance,c->u+2,3);
            }
            CACHE_COUNT=count;CACHE_VALID=3;
        }
        if (CACHE_VALID==3) {
            if (CACHE_COUNT==112 || DISTANCE< -8388608L || DISTANCE>8388607L) {
                CACHE_VALID=2;return 0;
            }
            RawCachedPlane *raw=RAW_CACHED_PLANES+CACHE_COUNT++;
            raw->source_id=index;
            memcpy(raw->distance,(const void *)0xaf08u,3);
            continue;
        }
        CachedPlane *c=CACHED_PLANES+CACHE_COUNT++;
        c->source_id=index;
        c->ax=AX;c->ay=AY;c->bx=BX;c->by=BY;
        c->near=DISTANCE<=0 ? EDGE->front : EDGE->back;
        c->far=DISTANCE<=0 ? EDGE->back : EDGE->front;
        c->u[0]=EDGE->nx;c->u[1]=EDGE->ny;
        memcpy(c->u+2,(const void *)0xaf08u,4);
    }
    if (CACHE_VALID==3) return 2;
    /* Only a complete fitting set earns cached Q16 coefficients. */
    for (uint8_t index=0;index<CACHE_COUNT;++index) {
        CachedPlane *c=CACHED_PLANES+index;
        int8_t nx=c->u[0],ny=c->u[1];
        DISTANCE=*(int32_t *)(c->u+2);
        if (!DISTANCE) {
            c->u[0]=nx;c->v[0]=ny;
            c->u[1]=c->v[1]=0;c->u[2]=c->v[2]=128;
            continue;
        }
        int32_t u=divide_plane((int32_t)nx*65536L,DISTANCE);
        int32_t v=divide_plane((int32_t)ny*65536L,DISTANCE);
        memcpy(c->u,&u,3);memcpy(c->v,&v,3);
    }
    CACHE_VALID=1;return 1;
}

/* A camera strictly inside a finite portal crosses it immediately in one
   angular half-plane. Store both orientations with a sign-only numerator;
   priority0 distinguishes them from ordinary reciprocal-depth planes. */
static void append_zero_plane(void) {
    if (!((AX<0 && BX>0) || (AX>0 && BX<0) ||
          (AY<0 && BY>0) || (AY>0 && BY<0))) return;
    ALONG=EDGE->nx*(int16_t)CS+EDGE->ny*(int16_t)SN;
    ACROSS=EDGE->ny*(int16_t)CS-EDGE->nx*(int16_t)SN;
    QBASE=scale_plane((int32_t)ALONG-ACROSS,80);
    QSTEP=scale_plane(ACROSS,8);
    for (uint8_t direction=0;direction<2;++direction) {
        uint8_t slot=PLANE_COUNT;
        if (slot==64) {
            slot=0;
            for (uint8_t i=1;i<64;++i)
                if (PLANES[i].priority>PLANES[slot].priority) slot=i;
            if (!PLANES[slot].priority) continue;
        } else ++PLANE_COUNT;
        ProjectedPlane *p=PLANES+slot;
        PLANE_SOURCE_IDS[slot]=SOURCE_ID;
        if (direction) { QBASE=-QBASE;QSTEP=-QSTEP; }
        p->q=QBASE;p->step=QSTEP;
        p->start=0;p->end=160;p->priority=0;
        p->near=direction ? EDGE->front : EDGE->back;
        p->far=direction ? EDGE->back : EDGE->front;
        Sector *a=SECT+p->near,*b=SECT+p->far;
        p->floor=a->floor!=b->floor || a->palette!=b->palette ||
            (a->palette==5 && (a->light_ramp&3)!=(b->light_ramp&3));
    }
}

/* Project each finite source line once. Reciprocal perpendicular depth is
   affine in screen X, so columns need only addition and an inverse lookup. */
static void prepare_plane_edges(void) {
    const Rom *data=plane_geometry_maps+G.mission;
    SWITCH_RAM(3);
    PLANE_SOURCE_PHASE=0;
    copy_rom(data,0,PLANE_MAP,sizeof(PlaneMap));
    copy_rom(data,PLANE_MAP->sector_index,DIRECTORY,PLANE_MAP->boundaries-PLANE_MAP->sector_index);
    PLANE_MAP->references-=PLANE_MAP->sector_index;
    copy_rom(data,PLANE_MAP->boundaries+12u*PLANE_MAP->count,
        FACE_COMPAT,PLANE_GEOMETRY_FACE_COMPAT_BYTES);
    copy_rom(data,PLANE_MAP->boundaries+12u*PLANE_MAP->count+PLANE_GEOMETRY_FACE_COMPAT_BYTES,
        CEIL_COMPAT,PLANE_GEOMETRY_CEIL_COMPAT_BYTES);
    uint8_t cached=prepare_plane_cache();
    CS=sin128[(uint8_t)(G.yaw+64)];SN=sin128[G.yaw];
    uint8_t facing=(uint8_t)(G.yaw+32)>>6;
    PLANE_COUNT=0;LAST_COLUMN=255;
    *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR=0;
    *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
    *(uint16_t *)PLANE_SOURCE_ID_ADDR=PLANE_SOURCE_NONE;
    *(uint8_t *)PLANE_GEOMETRY_COLUMN_ADDR=255;
    uint16_t source_count=cached ? CACHE_COUNT : PLANE_MAP->count;
    for (uint16_t index=0;index<source_count;++index) {
        CachedPlane *source=CACHED_PLANES+index;
        SOURCE_ID=cached==2 ? RAW_CACHED_PLANES[index].source_id : cached ? source->source_id : index;
        if (cached==1) {
            AX=source->ax;AY=source->ay;BX=source->bx;BY=source->by;
        } else {
            copy_rom(data,PLANE_MAP->boundaries+12u*SOURCE_ID,EDGE,sizeof(PlaneBoundary));
            AX=EDGE->ax-(int16_t)G.x;AY=EDGE->ay-(int16_t)G.y;
            BX=EDGE->bx-(int16_t)G.x;BY=EDGE->by-(int16_t)G.y;
        }
        /* Match the marcher's range before paying for camera projection. */
        if ((AX>1020 && BX>1020) || (AX< -1020 && BX< -1020) ||
            (AY>1020 && BY>1020) || (AY< -1020 && BY< -1020)) continue;
        /* The entire ninety-degree view lies in this cardinal half-plane.
           Reject segments behind that half-plane before rotating endpoints. */
        if ((!facing && AX<0 && BX<0) ||
            (facing==1 && AY<0 && BY<0) ||
            (facing==2 && AX>0 && BX>0) ||
            (facing==3 && AY>0 && BY>0)) continue;
        if (cached!=1) {
            DISTANCE=cached==2 ? cached_coefficient(RAW_CACHED_PLANES[index].distance)
                : shore_multiply(AX,EDGE->nx)+shore_multiply(AY,EDGE->ny);
            if (!DISTANCE) { append_zero_plane();continue; }
        } else if (source->u[2]==128 && source->v[2]==128) {
            EDGE->nx=(int8_t)source->u[0];EDGE->ny=(int8_t)source->v[0];
            EDGE->front=source->near;EDGE->back=source->far;
            append_zero_plane();continue;
        }
        AZ=shore_multiply(AX,CS)+shore_multiply(AY,SN);
        BZ=shore_multiply(BX,CS)+shore_multiply(BY,SN);
        if (AZ<=0 && BZ<=0) continue;
        SX=EX=0;
        if (AZ>0) SX=endpoint(AZ,shore_multiply(AY,CS)-shore_multiply(AX,SN));
        if (BZ>0) EX=endpoint(BZ,shore_multiply(BY,CS)-shore_multiply(BX,SN));
        if (AZ<=0 || BZ<=0) {
            int32_t side=shore_multiply16(AY,BX)-shore_multiply16(AX,BY);
            if (!side) continue;
            if (AZ<=0) SX=side<0 ? -64 : 224;
            else EX=side>0 ? -64 : 224;
        }
        if (SX>EX) { int16_t t=SX;SX=EX;EX=t; }
        if (SX==EX || EX<0 || SX>160) continue;
        if (SX<0) SX=0;
        if (EX>160) EX=160;
        if (cached==1) {
            CACHED_U=cached_coefficient(source->u);CACHED_V=cached_coefficient(source->v);
            QBASE=plane_eighth(scale_plane(CACHED_U,CS)+scale_plane(CACHED_V,SN));
            QSTEP=plane_eightieth(scale_plane(CACHED_V,CS)-scale_plane(CACHED_U,SN));
        } else {
            ALONG=EDGE->nx*(int16_t)CS+EDGE->ny*(int16_t)SN;
            ACROSS=EDGE->ny*(int16_t)CS-EDGE->nx*(int16_t)SN;
            QBASE=divide_plane(plane_numerator(ALONG),DISTANCE);
            QSTEP=divide_plane(plane_numerator(ACROSS),plane_times_ten(DISTANCE));
        }
        QBASE-=plane_times_ten(QSTEP);
        int32_t left=QBASE+scale_plane(QSTEP,(int8_t)(SX/8));
        int32_t right=QBASE+scale_plane(QSTEP,(int8_t)((EX+7)/8));
        uint8_t priority=inverse_depth(left>right ? left : right);
        if (!priority) continue;
        uint8_t slot=PLANE_COUNT;
        if (slot==64) {
            slot=0;
            for (uint8_t i=1;i<64;++i)
                if (PLANES[i].priority>PLANES[slot].priority) slot=i;
            if (priority>=PLANES[slot].priority) continue;
        } else ++PLANE_COUNT;
        ProjectedPlane *p=PLANES+slot;
        PLANE_SOURCE_IDS[slot]=SOURCE_ID;
        p->q=QBASE;p->step=QSTEP;p->start=SX;p->end=EX;p->priority=priority;
        p->near=cached==1 ? source->near : DISTANCE<0 ? EDGE->front : EDGE->back;
        p->far=cached==1 ? source->far : DISTANCE<0 ? EDGE->back : EDGE->front;
        Sector *a=SECT+p->near,*b=SECT+p->far;
        p->floor=a->floor!=b->floor || a->palette!=b->palette ||
            (a->palette==5 && (a->light_ramp&3)!=(b->light_ramp&3));
    }
    PLANE_SOURCE_PHASE=1;
    SWITCH_RAM(0);
}
static void finish_plane_edges(uint8_t defer_contours) {
    SWITCH_RAM(3);
    if (LAST_COLUMN!=255) {
        for (uint8_t i=0;i<PLANE_COUNT;++i)
            PLANES[i].q-=scale_plane(PLANES[i].step,(int8_t)LAST_COLUMN);
    }
    LAST_COLUMN=255;
    *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR=0;
    *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
    *(uint16_t *)PLANE_SOURCE_ID_ADDR=PLANE_SOURCE_NONE;
    *(uint8_t *)PLANE_GEOMETRY_COLUMN_ADDR=255;
    /* A narrow retry or door half-column consumes this exact camera again.
       Keep the rewound source records: fine compaction overwrites PLANES
       and its source-ID sidecar. A new/recentered main pass always prepares
       a fresh projection, so this lifetime never spans cameras. */
    if (defer_contours) { SWITCH_RAM(0);return; }
    /* Compact once before actor projection reuses the source scratch. */
    PLANE_SOURCE_PHASE=0;
    prepare_plane_contours();
    G.footing_block=65535;
    SWITCH_RAM(0);
}

static uint8_t pair_present(uint8_t near,uint8_t far) {
    if (near>=PLANE_MAP->sectors) return 0;
    const uint8_t *relative=(const uint8_t *)DIRECTORY+2u*((PLANE_MAP->sectors>>5)+1u);
    uint16_t start=DIRECTORY[near>>5]+relative[near];
    uint16_t end=DIRECTORY[(near+1u)>>5]+relative[near+1u];
    for (uint16_t at=start;at<end;++at) {
        if (REFERENCES[at]>far) break;
        if (REFERENCES[at]==far) return 1;
    }
    return 0;
}
/* AF70..7F is private until this column and its event list are complete.
   Preserve C truncation toward zero for a negative odd half-step. */
static void column_depths(void) NAKED {
    __asm
        ldh a,(#0xffa8)
        ld c,a
        ld a,(#0xae7b)
        cp c
        ret z
        ld b,a
        ld a,c
        ld (#0xaf7d),a
        ld a,b
        cp #255
        ld a,c
        jr z,54200$
        sub b
54200$:
        ld (#0xaf71),a
        ld a,(#0xd1bc)
        ld (#0xaf72),a
        add a,a
        add a,a
        ld b,a
        ld a,c
        add a,a
        add a,a
        add a,a
        add b
        ld (#0xaf73),a
        xor a
        ld hl,#0xae60
        .rept 8
            ld (hl+),a
        .endm
        ld (#0xaf75),a
        ld a,(#0xae7a)
        ld (#0xaf74),a
        or a
        jp z,54230$
        ld hl,#0xa800
54201$:
        ld a,l
        ld (#0xaf76),a
        ld a,h
        ld (#0xaf77),a
        ld a,(#0xaf71)
        or a
        jr z,54205$
        ld b,a
        push hl
        ld d,h
        ld e,l
        .rept 4
            inc hl
        .endm
54202$:
        push de
        push hl
        ld a,(de)
        add (hl)
        ld (de),a
        inc de
        inc hl
        .rept 3
            ld a,(de)
            adc (hl)
            ld (de),a
            inc de
            inc hl
        .endm
        pop hl
        pop de
        dec b
        jr nz,54202$
        pop hl
54205$:
        push hl
        ld a,(#0xaf75)
        add #0x90
        ld l,a
        ld h,#0xb3
        ld (hl),#0
        pop hl
        push hl
        ld de,#10
        add hl,de
        ld a,(#0xaf73)
        cp (hl)
        jr c,54206$
        inc hl
        cp (hl)
        jr nc,54206$
        pop hl
        jr 54207$
54206$:
        pop hl
        jp 54225$
54207$:
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl+)
        ld (#0xaf78),a
        ld a,(hl+)
        ld (#0xaf79),a
        ld a,(hl+)
        ld (#0xaf7a),a
        ld a,(hl)
        ld (#0xaf7b),a
        xor a
        ld (#0xaf7c),a
        ld a,(#0xaf72)
        cp #1
        jr nz,54212$
        ld a,(#0xaf7b)
        bit 7,a
        jr z,54210$
        ld a,(#0xaf78)
        and #1
        ld (#0xaf7c),a
54210$:
        ld hl,#0xaf7b
        sra (hl)
        .rept 3
            dec hl
            rr (hl)
        .endm
        jr 54215$
54212$:
        cp #2
        jr z,54215$
        ld hl,#0xaf78
        sla (hl)
        .rept 3
            inc hl
            rl (hl)
        .endm
54215$:
        ld hl,#0xaf78
        ld a,(#0xaf7c)
        rrca
        ld a,c
        adc (hl)
        ld c,a
        inc hl
        ld a,b
        adc (hl)
        ld b,a
        inc hl
        ld a,e
        adc (hl)
        ld e,a
        inc hl
        ld a,d
        adc (hl)
        ld d,a
        ; A finite portal through the camera has no reciprocal depth.
        ; Its exact affine numerator selects the entered angular half-plane.
        ld a,(#0xaf76)
        add #13
        ld l,a
        ld a,(#0xaf77)
        adc #0
        ld h,a
        ld a,(hl)
        or a
        jr nz,54220$
        bit 7,d
        jr nz,54219$
        ld a,b
        or c
        or d
        or e
        jr z,54219$
        ld a,#1
        jr 54221$
54219$:
        xor a
        jr 54221$
54220$:
        call _inverse_depth
54221$:
        ld b,a
        ld a,(#0xaf75)
        add #0x90
        ld l,a
        ld h,#0xb3
        ld (hl),b
54225$:
        ld hl,#0xaf75
        inc (hl)
        ld hl,#0xaf74
        dec (hl)
        jr z,54230$
        ld a,(#0xaf76)
        add #14
        ld l,a
        ld a,(#0xaf77)
        adc #0
        ld h,a
        jp 54201$
54230$:
        ld a,(#0xaf7d)
        ld (#0xae7b),a
        ret
    __endasm;
}
/* A quarter-wave copy uses130B and exactly reproduces the wall refiner's
   emitted256 integer bearings, including quadrant endpoints. */
static __at (0xadb0) uint8_t exact_source_near;
static __at (0xadb1) uint8_t exact_source_far;
static const int16_t source_ray_quarter[65]={0,25,50,75,100,125,150,175,200,224,249,273,297,321,345,369,392,415,438,460,483,505,526,548,569,590,610,630,650,669,688,706,724,742,759,775,792,807,822,837,851,865,878,891,903,915,926,936,946,955,964,972,980,987,993,999,1004,1009,1013,1016,1019,1021,1023,1024,1024};
static int16_t source_ray_component(uint8_t bearing) {
    uint8_t index=bearing&63;
    if (bearing&64) index=64-index;
    int16_t value=source_ray_quarter[index];
    return bearing&128 ? -value : value;
}
static __at (0xaf08) int32_t exact_source_n;
static __at (0xaf0c) int32_t exact_source_d;
static __at (0xaf10) int32_t exact_source_a;
static __at (0xaf14) int32_t exact_source_b;
static __at (0xaf40) int16_t exact_source_dx;
static __at (0xaf42) int16_t exact_source_dy;
static __at (0xaf50) int16_t exact_source_ax;
static __at (0xaf52) int16_t exact_source_ay;
static __at (0xaf54) int16_t exact_source_bx;
static __at (0xaf56) int16_t exact_source_by;
/* The source and wall use identical emitted direction components. Strict
   integer-radial ordering proves the source lies in front without a64-bit
   product. Same-integer ties remain uncertain and are rejected. */
#define BEARING (*(uint8_t *)0xffb5u)
#define PLANE_NEAR exact_source_near
#define PLANE_FAR exact_source_far
#define WALL_RADIAL OPAQUE_HIT_RADIAL
static uint8_t exact_source_before_wall(void) {
    /* Source coordinates are nonnegative native-map positions. Refuse an
       unsupported wrap before forming signed camera-relative differences. */
    if (G.x>32767u || G.y>32767u || EDGE->ax<0 || EDGE->ay<0 ||
        EDGE->bx<0 || EDGE->by<0) return 0;
    exact_source_ax=EDGE->ax-(int16_t)G.x;exact_source_ay=EDGE->ay-(int16_t)G.y;
    exact_source_bx=EDGE->bx-(int16_t)G.x;exact_source_by=EDGE->by-(int16_t)G.y;
    /* The checked coordinate envelope bounds all four cross products and
       the source numerator times1024 below signed32. */
    if ((uint16_t)(exact_source_ax+4095u)>8190u ||
        (uint16_t)(exact_source_ay+4095u)>8190u ||
        (uint16_t)(exact_source_bx+4095u)>8190u ||
        (uint16_t)(exact_source_by+4095u)>8190u) return 0;
    exact_source_n=shore_multiply(exact_source_ax,EDGE->nx);
    exact_source_n+=shore_multiply(exact_source_ay,EDGE->ny);
    if (!exact_source_n) return 0;
    if (PLANE_NEAR!=(exact_source_n<0 ? EDGE->front : EDGE->back) ||
        PLANE_FAR!=(exact_source_n<0 ? EDGE->back : EDGE->front)) return 0;
    exact_source_dx=source_ray_component(BEARING+64);
    exact_source_dy=source_ray_component(BEARING);
    exact_source_d=shore_multiply(exact_source_dx,EDGE->nx);
    exact_source_d+=shore_multiply(exact_source_dy,EDGE->ny);
    if (!exact_source_d || ((exact_source_n<0)!=(exact_source_d<0))) return 0;
    exact_source_a=shore_multiply16(exact_source_ax,exact_source_dy);
    exact_source_a-=shore_multiply16(exact_source_ay,exact_source_dx);
    exact_source_b=shore_multiply16(exact_source_bx,exact_source_dy);
    exact_source_b-=shore_multiply16(exact_source_by,exact_source_dx);
    if ((exact_source_a>0 && exact_source_b>0) ||
        (exact_source_a<0 && exact_source_b<0)) return 0;
    if (exact_source_n<0) { exact_source_n=-exact_source_n;exact_source_d=-exact_source_d; }
    NUMERATOR=exact_source_n*1024L;DENOMINATOR=exact_source_d;
    exact_source_n=shore_divide();
    return (uint32_t)exact_source_n<WALL_RADIAL;
}

#undef BEARING
#undef PLANE_NEAR
#undef PLANE_FAR
#undef WALL_RADIAL
static __at (0xadb2) uint8_t exact_source_slot;
static __at (0xadb3) uint8_t exact_source_mask;
static __at (0xadb4) uint8_t exact_source_byte;
static uint8_t cached_source_before_wall(uint8_t index) {
    exact_source_slot=index;
    if (index>=PLANE_COUNT || !PLANE_SOURCE_PHASE ||
        (!OPAQUE_SOURCE_EXACT && !DEPTHS[index])) return 0;
    if (!PLANES[index].priority) return DEPTHS[index]!=0; /* Existing on-camera proof. */
    exact_source_mask=1u<<(index&7);
    exact_source_byte=index>>3;
    if (!(OPAQUE_SOURCE_CHECKED[exact_source_byte]&exact_source_mask)) {
        OPAQUE_SOURCE_CHECKED[exact_source_byte]|=exact_source_mask;
        if (OPAQUE_SOURCE_EXACT) DEPTHS[exact_source_slot]=0;
        SOURCE_ID=PLANE_SOURCE_IDS[exact_source_slot];
        if (SOURCE_ID>=PLANE_MAP->count) return 0;
        copy_rom(plane_geometry_maps+G.mission,
            PLANE_MAP->boundaries+12u*SOURCE_ID,EDGE,sizeof(PlaneBoundary));
        exact_source_near=PLANES[exact_source_slot].near;
        exact_source_far=PLANES[exact_source_slot].far;
        if (exact_source_before_wall()) {
            if (OPAQUE_SOURCE_EXACT) {
                exact_source_d=shore_multiply16((int16_t)exact_source_n,
                    source_ray_component(*(uint8_t *)0xffb5u-G.yaw+64));
                if (exact_source_d<=0) return 0;
                exact_source_d=(exact_source_d+2048L)>>12;
                DEPTHS[exact_source_slot]=exact_source_d>255 ? 255 :
                    exact_source_d ? (uint8_t)exact_source_d : 1;
            }
            OPAQUE_SOURCE_BEFORE[exact_source_byte]|=exact_source_mask;
        }
    }
    return (OPAQUE_SOURCE_BEFORE[exact_source_byte]&exact_source_mask)!=0;
}
uint8_t opaque_source_before_wall(uint8_t index) BANKED {
    SWITCH_RAM(3);
    return cached_source_before_wall(index);
}

/* The opaque terminal reconciler consumes the same projected crossings
   before any wall is painted. Keep SRAM3 mapped for its bounded merge. */
void prepare_opaque_portal_depths(void) BANKED {
    SWITCH_RAM(3);
    column_depths();
    OPAQUE_SOURCE_EXACT=0;
    memset(OPAQUE_SOURCE_CHECKED,0,16);
}
/* A quantized bearing can lie across a finite endpoint from its affine
   screen sample. AE00 is not live event output until the later collector;
   use it to restore an unsuccessful retry without advancing q twice. */
void retry_opaque_portal_depths(uint8_t enabled) BANKED {
    SWITCH_RAM(3);
    if (enabled) memcpy(OPAQUE_SOURCE_DEPTH_BACKUP,DEPTHS,64);
    else memcpy(DEPTHS,OPAQUE_SOURCE_DEPTH_BACKUP,64);
    OPAQUE_SOURCE_EXACT=enabled;
    memset(OPAQUE_SOURCE_CHECKED,0,16);
}
uint8_t opaque_portal_pair_present(uint16_t pair) BANKED {
    SWITCH_RAM(3);
    return pair_present((uint8_t)pair,(uint8_t)(pair>>8));
}

/* A raster cell at a sector junction can offer A->C even when the finite
   ray actually crosses B->C. The floor stream already proves which original
   edge is visible. Reuse the native face only when the importer proves that
   the incoming source faces have the same finish and vertical anchoring.
   Ceiling replacements must not expose a new, unverified lower sidedef.
   Keep ambiguous junctions unchanged rather than borrowing unrelated art. */
static uint8_t replacement_plane_face(uint8_t near,uint8_t far,uint8_t guess) {
    uint8_t bit=1u<<(far&7);
    uint8_t lower=(FACE_COMPAT[far>>3]&bit) && SECT[near].floor<SECT[far].floor;
    uint8_t upper=(CEIL_COMPAT[far>>3]&bit) && SECT[near].ceil>SECT[far].ceil;
    uint8_t bytes=*(uint8_t *)0xc0b0u,found=0;
    if (bytes>45) return 0;
    for (uint8_t at=0,index=0;at<bytes;at+=3,++index) {
        uint8_t owner=((uint8_t *)0xc0c0u)[at+1];
        uint8_t next=at+3<bytes ? ((uint8_t *)0xc0c0u)[at+4] : *(uint8_t *)0xc0b2u;
        uint8_t depth=((uint8_t *)PLANE_EXACT_DEPTH_ADDR)[index];
        if (next!=far || !depth ||
            (depth>guess ? depth-guess : guess-depth)>6) continue;
        for (uint8_t i=0;i<PLANE_COUNT;++i) {
            uint8_t actual=PLANES[i].near;
            if (actual==near || PLANES[i].far!=far || DEPTHS[i]!=depth ||
                (HEIGHT_DRAWN[i>>3]&(1u<<(i&7))) ||
                SECT[actual].ceil!=SECT[near].ceil) continue;
            uint8_t rise=SECT[actual].floor<SECT[far].floor &&
                SECT[near].floor<SECT[far].floor;
            uint8_t soffit=SECT[actual].ceil>SECT[far].ceil &&
                SECT[actual].floor>=SECT[far].floor;
            if (!rise && !soffit) continue;
            /* The floor stream merges coplanar sector ownership. Its near
               ID need not be the actual incoming sidedef. A unique source
               crossing at the same exact depth proves that face when both
               retained and raster near planes have the same live support.
               Its own descriptor supplies the finish; never borrow art from
               the merged owner. Uniform legacy families retain their broader
               height-junction proof above. */
            uint8_t uniform=owner==actual && ((rise && lower) || (soffit && upper));
            uint8_t coplanar=SECT[owner].floor==SECT[actual].floor &&
                SECT[owner].ceil==SECT[actual].ceil &&
                SECT[actual].floor==SECT[near].floor &&
                (geometry_only || (PLANE_SOURCE_PHASE &&
                 PLANE_SOURCE_IDS[i]!=PLANE_SOURCE_NONE));
            if (!uniform && !coplanar) continue;
            if (found && found!=i+1) return 0;
            found=i+1;
        }
    }
    return found;
}

uint8_t correct_plane_crossing(uint16_t sectors,uint8_t guess) BANKED {
    SWITCH_RAM(3);
    uint8_t best=0,error=255,best_index=0,near=sectors,far=sectors>>8;
    if (near==G.zone && near!=*(uint8_t *)0xff9au) {
        near=*(uint8_t *)0xff9au;
        *(uint8_t *)0xd40eu=near;
    }
    if (far==G.zone && far!=*(uint8_t *)0xff9au) {
        far=*(uint8_t *)0xff9au;
        *(uint8_t *)0xd40fu=far;
    }
    *(uint8_t *)PLANE_QUERY_NEAR_ADDR=near;
    *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR&=15;
    *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
    *(uint16_t *)PLANE_SOURCE_ID_ADDR=PLANE_SOURCE_NONE;
    if (geometry_only && *(uint8_t *)PLANE_GEOMETRY_COLUMN_ADDR!=*(uint8_t *)0xffa8u) {
        /* The diagnostic enters before the material renderer stages its axial
           projection. Order retained grid crossings by cosine depth instead,
           and rebuild this column only once for all of its portal queries. */
        uint8_t axis=*(uint8_t *)0xc0bcu;
        *(uint8_t *)0xc0bcu=255;
        SWITCH_RAM(0);
        reconcile_plane_crossings();
        *(uint8_t *)0xc0bcu=axis;
        SWITCH_RAM(3);
        *(uint8_t *)PLANE_GEOMETRY_COLUMN_ADDR=*(uint8_t *)0xffa8u;
    }
    *(uint8_t *)PLANE_OWNER_ADDR=pair_present(near,far);
    if (*(uint8_t *)PLANE_OWNER_ADDR) {
        column_depths();
        for (uint8_t i=0;i<PLANE_COUNT;++i) {
            if (PLANES[i].near!=near || PLANES[i].far!=far) continue;
            uint8_t depth=DEPTHS[i];
            if (!depth) continue;
            uint8_t diff=depth>guess ? depth-guess : guess-depth;
            if (diff<error) { best=depth;error=diff;best_index=i; }
        }
        if (!best) {
            uint8_t replacement=replacement_plane_face(near,far,guess);
            if (replacement) {
                best_index=replacement-1;
                best=DEPTHS[best_index];
                /* D407 is the renderer's working hit, never its saved ray.
                   Project the true near floor without modifying cached hits. */
                *(uint8_t *)0xd40eu=PLANES[best_index].near;
                *(uint8_t *)PLANE_QUERY_NEAR_ADDR=PLANES[best_index].near;
                if (SECT[PLANES[best_index].near].ceil>SECT[far].ceil &&
                    SECT[PLANES[best_index].near].floor>=SECT[far].floor)
                    *(uint8_t *)PLANE_SOURCE_ANCHOR_ADDR=source_upper_anchor(PLANES[best_index].near,far);
                else if (SECT[PLANES[best_index].near].floor<SECT[far].floor)
                    *(uint8_t *)PLANE_SOURCE_ANCHOR_ADDR=source_lower_anchor(PLANES[best_index].near,far);
            }
        }
    }
    if (best) {
        uint8_t bit=1u<<(best_index&7);
        if (HEIGHT_DRAWN[best_index>>3]&bit) best=0;
        else {
            HEIGHT_DRAWN[best_index>>3]|=bit;
            *(uint8_t *)PLANE_OWNER_ADDR=2;
            if (!geometry_only && PLANE_SOURCE_PHASE && best_index<PLANE_COUNT &&
                PLANE_SOURCE_IDS[best_index]!=PLANE_SOURCE_NONE)
                stage_source_plane_surface(PLANE_SOURCE_IDS[best_index],
                    PLANES[best_index].near,PLANES[best_index].far);
        }
    }
    if (!best) {
        *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR&=15;
        *(uint8_t *)PLANE_SOURCE_DRAW_ACTIVE_ADDR=0;
        *(uint16_t *)PLANE_SOURCE_ID_ADDR=PLANE_SOURCE_NONE;
    }
    SWITCH_RAM(0);
    return best;
}
/* Floor events and portal ownership share one finite source-before-wall
   predicate. Never compare affine64-trig q against an exact1024-ray wall. */
static uint8_t source_before_opaque(uint8_t index) {
    if (!(OPAQUE_WORK_FLAGS&OPAQUE_PENDING) || OPAQUE_HIT_STATE!=2) return 1;
    return cached_source_before_wall(index);
}
uint8_t collect_plane_crossings(void) BANKED NAKED {
    __asm
        ld a,#3
        ld (#0x4000),a
        call _column_depths
        ld a,(#0xae7a)
        ld b,a
        ld c,#0
        or a
        jp z,54330$
        ld hl,#0xa800
        ld de,#0xb390
54300$:
        ld a,(de)
        inc de
        or a
        jp z,54325$
        ld (#0xaf70),a
        push hl
        ld a,l
        add #12
        ld l,a
        jr nc,54301$
        inc h
54301$:
        ld a,(hl)
        pop hl
        or a
        jp z,54325$
        ld a,(#0xd414)
        bit 2,a
        jr z,54303$
        push bc
        push de
        push hl
        ld a,(#0xae7a)
        sub b
        call _source_before_opaque
        pop hl
        pop de
        pop bc
        or a
        jp z,54325$
54303$:
        push bc
        push de
        push hl
        ld a,l
        add #8
        ld l,a
        jr nc,54302$
        inc h
54302$:
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,c
        cp #32
        jr z,54310$
        add a,a
        add c
        ld l,a
        ld h,#0xae
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(#0xaf70)
        ld (hl),a
        pop hl
        pop de
        pop bc
        inc c
        jr 54325$
54310$:
        ld a,e
        ld (#0xaf78),a
        ld a,d
        ld (#0xaf79),a
        ld a,(#0xae02)
        ld d,a
        ld e,#0
        ld hl,#0xae05
        ld b,#31
        ld c,#1
54311$:
        ld a,(hl)
        cp d
        jr c,54312$
        jr z,54312$
        ld d,a
        ld e,c
54312$:
        inc hl
        inc hl
        inc hl
        inc c
        dec b
        jr nz,54311$
        ld a,(#0xaf70)
        cp d
        jr nc,54320$
        ld a,e
        add a,a
        add e
        ld l,a
        ld h,#0xae
        ld a,(#0xaf78)
        ld (hl+),a
        ld a,(#0xaf79)
        ld (hl+),a
        ld a,(#0xaf70)
        ld (hl),a
54320$:
        pop hl
        pop de
        pop bc
54325$:
        ld a,l
        add #14
        ld l,a
        jr nc,54326$
        inc h
54326$:
        dec b
        jp nz,54300$
54330$:
        xor a
        ld (#0x4000),a
        ld a,c
        ret
    __endasm;
}

void draw_native_columns(uint8_t probe) BANKED;
/* kind0 starts a camera, kind1 samples a door, kind2 repeats a main pass at
   width1 after a wider pass refused it. Only kind1 is a native probe. */
void render_columns(uint8_t probe) BANKED {
    SWITCH_RAM(3);
    if (!probe && (ROOM_SPANS_ACTIVE & ROOM_SPANS_COMPLETE)) {
        /* Every bearing terminates at a source-certified plain perimeter
           face. There is no visible portal/height boundary to project or
           repair: this is the authoritative source path for that field. */
        PLANE_COUNT=0;
        LAST_COLUMN=255;
        PLANE_SOURCE_PHASE=0;
        prepare_plane_floor_guards();
        draw_native_columns(0);
        finish_plane_edges(0);
        return;
    }
    if (!probe || !PLANE_SOURCE_PHASE) prepare_plane_edges();
    else SWITCH_RAM(0);
    /* The later door half-column probe may only narrow the certificates
       collected by the main pass, never reset the other nineteen lanes. */
    if (probe!=1) prepare_plane_floor_guards();
    mark_opaque_cells();
    draw_native_columns(probe&1);
    restore_opaque_cells();
    finish_plane_edges(probe!=1 && !geometry_only &&
        (!POST_WIDTH || *(uint8_t *)0xd5ebu!=255));
}
