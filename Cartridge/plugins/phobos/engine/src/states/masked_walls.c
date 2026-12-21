#pragma bank 255
#include "masked_view.h"
#include "sin128.inc"
typedef struct { int16_t u,v; uint8_t sector, image, profile; } MaskSide;
typedef struct { int16_t x,y,dx,dy; uint16_t length; uint8_t bottom; MaskSide side[2]; } MaskFace;
typedef struct { const uint8_t *const *columns; uint8_t width,height; } MaskImage;
typedef struct { const Rom *columns; int16_t relative,low,high; } MaskProfile;
#include "masked_walls.inc"
#define NEAR_FACES ((uint8_t *)0xa744u)
/* SRAM2 follows the cached list of masked faces. Invalidate this
   proof on every recenter or map change. It certifies camera space
   only. No wall depths, lighting or sprite data are cached here. */
typedef struct { uint8_t valid,yaw; uint16_t x,y; } RearView;
#define REAR_VIEW (*(RearView *)0xa7f0u)
typedef char FaceListFits[(sizeof(faces)/sizeof(*faces)<=0xa7f0u-0xa744u)?1:-1];
#define NEAR_COUNT (*(uint8_t *)0xa740u)

void cache_masked_faces(void) BANKED {
    SWITCH_RAM(2);
    REAR_VIEW.valid=0;
    MASK_ACTIVE = NEAR_COUNT = 0;
    int16_t left=G.cx*16, top=G.cy*16;
    for (uint8_t i=first[G.mission]; i<first[G.mission+1]; ++i) {
        const MaskFace *f=faces+i;
        int16_t x=f->x-left, y=f->y-top, x2=x+f->dx, y2=y+f->dy;
        if ((x<0 && x2<0) || (x>=1024 && x2>=1024) ||
            (y<0 && y2<0) || (y>=1024 && y2>=1024)) continue;
        NEAR_FACES[NEAR_COUNT++]=i;
    }
    SWITCH_RAM(0);
}

typedef struct { int32_t forward, across; int16_t dz, da; } FaceRotation;
typedef char RotationBytes[(sizeof(FaceRotation)==12) ? 1 : -1];
#define ROTATION (*(FaceRotation *)0xdfe4u)
#define CAMERA_Z (*(int32_t *)0xdff0u)
#define CAMERA_A (*(int32_t *)0xdff4u)

/* num < den <= 32767. Each subtraction supplies one fractional bit.
   DE and BC are the two 16-bit arguments in the SM83 calling convention. */
static uint8_t fraction8(uint16_t num, uint16_t den) NAKED {
    num; den;
    __asm
        ld h,d
        ld l,e
        ld e,#1
49101$:
        add hl,hl
        ld a,l
        sub c
        ld d,a
        ld a,h
        sbc b
        jr c,49102$
        ld h,a
        ld l,d
49102$:
        ccf
        rl e
        jr nc,49101$
        ld a,e
        ret
    __endasm;
}

/* 107 world-depth units advance the vertical texture step by exactly 1024.
   Fold each 128-unit block as 107+21 before reading the short period. */
static uint16_t vertical_step(uint16_t z) {
    uint16_t blocks=z>>7;
    uint16_t rem=(z&127u)+blocks*21u;
    while (rem>=107) { rem-=107; ++blocks; }
    return (blocks<<10)+mask_step[rem];
}

static uint16_t scale8(uint16_t length, uint8_t fraction) {
    if (length == 256) return (uint16_t)fraction << 8;
    return (uint16_t)(uint8_t)length * fraction;
}

/* The inner loop advances a signed 16.8 texture coordinate without
   multiplying or dividing per screen sample. Each byte packs four inks. */
typedef struct {
    const uint8_t *pixels;
    uint8_t *rows;
    int32_t v;
    uint16_t step;
    uint8_t low, high;
} MaskColumn;
#define COLUMN (*(MaskColumn *)0xdfd0u)

static uint8_t raster_column(void) NAKED {
    __asm
        ld de,#0xdfd6
        ld a,(de)
        ld h,a
        dec e
        ld a,(de)
        ld l,a
        dec e
        ld a,(de)
        ld c,a
        ; H:L:C is the signed 16.8 vertical texture coordinate.
        xor a
        ld (#0xdfe0),a
        ld (#0xdfe1),a
49241$:
        ld b,#0
        .macro mask_sample advance,upper
            ld a,h
            or a
            jr nz, advance
            ld a,(#0xdfda)
            cp l
            jr c, upper
            jr nz, advance
upper:
            ld a,(#0xdfdb)
            cp l
            jr c, advance
            jr z, advance
            push hl
            ld a,l
            srl a
            srl a
            ld hl,#0xdfd0
            add (hl)
            inc hl
            ld h,(hl)
            ld l,a
            jr nc, .+3
            inc h
            ld a,(hl)
            pop hl
            or b
            ld b,a
advance:
            rrc b
            rrc b
            ld a,(#0xdfd8)
            add c
            ld c,a
            ld a,(#0xdfd9)
            adc l
            ld l,a
            jr nc, .+3
            inc h
        .endm
        mask_sample 49340$,49350$
        mask_sample 49341$,49351$
        mask_sample 49342$,49352$
        mask_sample 49343$,49353$
        ld a,(#0xdfe1)
        or b
        ld (#0xdfe1),a
        push hl
        ld hl,#0xdfd2
        ld a,(#0xdfe0)
        add (hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr nc, .+3
        inc h
        ld a,(hl)
        or b
        ld (hl),a
        pop hl
        ld a,(#0xdfe0)
        inc a
        ld (#0xdfe0),a
        cp #7
        jp nz,49241$
        ld a,(#0xdfe1)
        ret
    __endasm;
}

/* Bound the exact lane intersection loop by both projected endpoints.
   One extra lane at each edge covers fixed-point endpoint rounding. */
static uint8_t screen_lane(int16_t across, int16_t forward) {
    if (across<=-forward) return 0;
    if (across>=forward) return 40;
    uint8_t f=fraction8(across<0 ? -across : across,forward);
    uint8_t offset=((uint16_t)f*20)>>8;
    return across<0 ? 20-offset : 20+offset;
}
typedef char MaskPageSize[(40*sizeof(MaskLane)==720) ? 1 : -1];
static void clear_lanes(void) NAKED {
    __asm
        xor a
        ld hl,#0xdd00
        ld b,#45
50100$:
        .rept 16
            ld (hl+),a
        .endm
        dec b
        jr nz,50100$
        ret
    __endasm;
}

/* Rasterize in the same world and eye coordinate system as the opaque
   wall renderer. Four samples per native tile preserve holes in each rail. */
static void project(const MaskFace *f) {
    int16_t x=f->x-G.x, y=f->y-G.y;
    int16_t z0=(ROTATION.forward-CAMERA_Z)>>6, dz=ROTATION.dz;
    if (z0<=0 && z0+dz<=0) return;
    REAR_VIEW.valid=0;
    int16_t a0=(ROTATION.across-CAMERA_A)>>6, da=ROTATION.da;
    if ((a0 < -z0 && a0+da < -z0-dz) || (a0>z0 && a0+da>z0+dz)) return;
    uint8_t back;
    if (!f->dx) back = x && ((x < 0) != (f->dy < 0));
    else if (!f->dy) back = y && ((y < 0) == (f->dx < 0));
    else back = (int32_t)x*f->dy < (int32_t)y*f->dx;
    const MaskSide *side=f->side+back;
    if (side->image==255) return;
    const MaskImage *pic=images+side->image;
    const Sector *s=SECT+f->side[0].sector,*t=SECT+f->side[1].sector;
    int16_t floor=(s->floor>t->floor?s->floor:t->floor)*8;
    int16_t ceil=(s->ceil<t->ceil?s->ceil:t->ceil)*8;
    int16_t anchor=(f->bottom ? floor+pic->height : ceil)+side->v;
    int16_t eye=G.view_floor*8+41, low=anchor-ceil, high=anchor-floor;
    if (low<0) low=0;
    if (high>pic->height) high=pic->height;
    if (low>=high) return;
    const MaskProfile *profile=mask_profiles+side->profile;
    uint8_t precooked=HORIZON_Y==56 && anchor-eye==profile->relative &&
                        low==profile->low && high==profile->high;
    int16_t near_z = dz < 0 ? z0 + dz : z0;
    uint8_t first_lane=0, end_lane=40;
    if (z0>0 && z0+dz>0) {
        uint8_t a=screen_lane(a0,z0), b=screen_lane(a0+da,z0+dz);
        if (b<a) { uint8_t swap=a; a=b; b=swap; }
        first_lane=a>1 ? a-2 : 0;
        end_lane=b<38 ? b+2 : 40;
    }
    int8_t first_ray=2*first_lane-39;
    int32_t num=(int32_t)first_ray*z0 - 40L*a0;
    /* At most 256 world units per masked face. The half-size coefficients
       bound the denominator to 15 bits at every screen heading. */
    int16_t den = 40*da - first_ray*dz;
    for (uint8_t lane=first_lane; lane<end_lane; ++lane, num+=2L*z0, den-=2*dz) {
        if (near_z > 0 && (uint16_t)near_z > G.depth[lane]+4) continue;
        if (den>0 ? num<0 || num>=den : den==0 || num>0 || num<=den) continue;
        uint8_t frac = den > 0 ? fraction8((uint16_t)num,den)
                               : fraction8((uint16_t)-num,-den);
        int16_t z = z0;
        if (dz < 0) z -= (scale8(-dz,frac) + 255u) >> 8;
        else z += scale8(dz,frac) >> 8;
        if (z<=2 || z>G.depth[lane]+4) continue;
        uint16_t u = side->u;
        if (back && !frac) u += f->length;
        else u += scale8(f->length, back ? (uint8_t)-frac : frac) >> 8;
        uint16_t col=(u & (pic->width-1))>>2;
        const uint8_t *pixels=pic->columns[col];
        if (MASK_ACTIVE==2) { clear_lanes(); MASK_ACTIVE=0; }
        MaskLayer *layer=mask_lane(lane)->layers;
        if (layer[0].z && layer[0].z!=z) {
            if (!layer[1].z || layer[1].z==z) ++layer;
            else {
                if (layer[1].z>layer[0].z) ++layer;
                if (layer->z<z) continue;
                memset(layer,0,sizeof(*layer));
            }
        }
        if (precooked && z<512) {
            uint8_t packed[8];
            copy_rom(&profile->columns[col],(uint16_t)z<<3,packed,8);
            if (packed[7]) {
                for (uint8_t i=0;i<7;++i) layer->rows[i]|=packed[i];
                layer->z=z; MASK_ACTIVE=1;
            }
            continue;
        }
        /* 4.12 screen-to-world step carried between samples, with a signed
           32-bit phase so clipping a close face cannot wrap its texture V. */
        uint16_t step = vertical_step(z);
        int32_t v=(int32_t)(anchor-eye)*256+(int32_t)(2-(int16_t)HORIZON_Y)*step/4;
        COLUMN.pixels=pixels; COLUMN.rows=layer->rows;
        COLUMN.step=step; COLUMN.v=v; COLUMN.low=low; COLUMN.high=high;
        if (raster_column()) { layer->z=z; MASK_ACTIVE=1; }
    }
}
/* Multiply an unsigned world coordinate by a signed camera coefficient.
   The product fits 24 bits. Return a sign-extended DE:BC to SDCC. */
static int32_t axis_product(uint16_t coordinate,int8_t coefficient) NAKED {
    coordinate; coefficient;
    __asm
        push af
        bit 7,a
        jr z,49510$
        cpl
        inc a
49510$:
        ld c,a
        ld hl,#0
        ld b,h
        .rept 8
            add hl,hl
            rl b
            sla c
            jr nc,.+6
            add hl,de
            jr nc,.+3
            inc b
        .endm
        ld e,b
        ld b,h
        ld c,l
        ld d,#0
        pop af
        bit 7,a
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
        sbc a,a
        ld d,a
        ret
    __endasm;
}

void project_masked_faces(void) BANKED {
    SWITCH_RAM(2);
    MASK_ACTIVE=0;
    if (!NEAR_COUNT) { SWITCH_RAM(0); return; }
    int8_t cs=sin128[(uint8_t)(G.yaw+64)],sn=sin128[G.yaw];
    /* If both endpoints of every segment were behind the eye, a
       nondecreasing camera dot product cannot bring any of them back.
       Test the two terms independently, with no rounding or overflow. */
    if (REAR_VIEW.valid && G.yaw==REAR_VIEW.yaw &&
        (!cs || (cs>0 ? G.x>=REAR_VIEW.x : G.x<=REAR_VIEW.x)) &&
        (!sn || (sn>0 ? G.y>=REAR_VIEW.y : G.y<=REAR_VIEW.y))) {
        SWITCH_RAM(0);
        return;
    }
    REAR_VIEW.valid=1;
    REAR_VIEW.x=G.x; REAR_VIEW.y=G.y; REAR_VIEW.yaw=G.yaw;
    uint8_t previous = SVBK_REG;
    SVBK_REG = 6;
    MASK_ACTIVE=2; /* Clear only if an unobstructed sample reaches the compositor. */
    CAMERA_Z=axis_product(G.x,cs)+axis_product(G.y,sn);
    CAMERA_A=axis_product(G.y,cs)-axis_product(G.x,sn);
    uint16_t offset=(uint16_t)G.yaw*sizeof(FaceRotation);
    for (uint8_t i=0; i<NEAR_COUNT; ++i) {
        uint8_t face=NEAR_FACES[i];
        Rom table={208+face/5,(const uint8_t *)(0xc000u+(face%5)*3072u)};
        copy_rom(&table,offset,&ROTATION,sizeof(ROTATION));
        project(faces+face);
        poll_frame();
        /* Presenting the prior page can retire sprite tiles and leave
           SRAM0 mapped. Both the count and the next face ID are in SRAM2.
           Reading the grid here can turn six faces into 254 iterations. */
        SWITCH_RAM(2);
    }
    if (MASK_ACTIVE==2) MASK_ACTIVE=0;
    SVBK_REG = previous;
    SWITCH_RAM(0);
}

uint8_t behind_mask(int16_t left,int16_t right,int16_t top,int16_t foot,uint16_t depth) BANKED {
    uint8_t x0=left<0 ? 0 : left>>2, x1=right>=160 ? 40 : (right+3)>>2;
    uint8_t y0=top<0 ? 0 : top>>2, y1=foot>=112 ? 28 : (foot+3)>>2;
    if (x0>=x1 || y0>=y1) return 0;
    static const uint8_t first_mask[]={255,252,240,192};
    static const uint8_t last_mask[]={3,15,63,255};
    uint8_t first=y0>>2, last=(y1-1)>>2;
    uint8_t lower=first_mask[y0&3], upper=last_mask[(y1-1)&3];
    if (first==last) lower&=upper;
    uint8_t previous=SVBK_REG, hit=0;
    SVBK_REG=6;
    const MaskLane *lane=mask_lane(x0);
    for (uint8_t x=x0;x<x1 && !hit;++x,++lane) {
        const MaskLayer *p=lane->layers;
        for (uint8_t i=0;i<2 && !hit;++i,++p) {
            if (!p->z || p->z+2>=depth) continue;
            hit=p->rows[first]&lower;
            if (first==last) continue;
            hit|=p->rows[last]&upper;
            for (uint8_t j=first+1;j<last && !hit;++j) hit=p->rows[j];
        }
    }
    SVBK_REG=previous;
    return !!hit;
}
