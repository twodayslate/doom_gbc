#pragma bank 255
#include "doom.h"
#include "thing_solidity.h"
#include "sector_lookup.h"
#include "sight_step.h"
#include "combat_maps.h"
#include "sin128.inc"

/* A trigger may produce seven independent rays. Project each shootable Thing
   once. This is the same transient SRAM area used by AI between frames. */
typedef struct { Thing *thing; int16_t depth, side; uint8_t radius,visibility; } Aim;
/* The game advances queued weapon tics at a single camera pose. */
#define BATCH_AIM_COUNT (*(uint16_t *)0xce8cu)
#define CANDIDATES ((Aim *)0xa400u)

#include "combat_dot.h"
#include "combat_index.h"

/* The table lives above the code banks, leaving lower ROM space for kernels.
   Its first byte is bank 505:4000. Rom bit 15 selects the upper MBC5 banks. */
static const Rom aim_data={505-256,(const uint8_t *)0xc000};
/* Six-byte Thing scan in original map order, with an outward-rounded
   world-space cone box before the exact dot products below. */
#define AIM_BOX ((uint16_t *)0xce90u)
#define AIM_END (*(uint16_t *)0xce98u)
static Thing *next_target(Thing *next) NAKED {
    next;
    __asm
        ld h,d
        ld l,e
        ld de,#4
        add hl,de
48962$:
        ld a,(#0xce98)
        cp l
        jr nz,48963$
        ld a,(#0xce99)
        cp h
        jr z,48970$
48963$:
        ld a,(hl)
        cp #6
        jr nc,48964$
        inc hl
        ld a,(hl-)
        or a
        jr nz,48966$
        jr 48965$
48964$:
        cp #20
        jr nz,48965$
        inc hl
        bit 7,(hl)
        dec hl
        jr z,48966$
48965$:
        ld de,#6
        add hl,de
        jr 48962$
48966$:
        ld de,#-4
        add hl,de
        ld a,(#0xce90)
        ld e,a
        ld a,(hl+)
        sub e
        ld c,a
        ld a,(#0xce91)
        ld e,a
        ld a,(hl+)
        sbc e
        ld b,a
        ld a,(#0xce92)
        sub c
        ld a,(#0xce93)
        sbc b
        jr c,48968$
        ld a,(#0xce94)
        ld e,a
        ld a,(hl+)
        sub e
        ld c,a
        ld a,(#0xce95)
        ld e,a
        ld a,(hl+)
        sbc e
        ld b,a
        ld a,(#0xce96)
        sub c
        ld a,(#0xce97)
        sbc b
        jr c,48965$
        ld de,#-4
        add hl,de
        ld b,h
        ld c,l
        ret
48968$:
        ld de,#8
        add hl,de
        jr 48962$
48970$:
        ld bc,#0
        ret
    __endasm;
}

/* The indexed bodies are in source order. Reject out-of-cone entries
   while walking their compact pointer list. Stop at the exclusive end,
   then recheck state since a previous action may have killed a target. */
#define AIM_CURSOR (*(uint8_t *)0xce9au)
static Thing *local_body(void) NAKED {
    __asm
        ld a,(#0xce9a)
48972$:
        ld hl,#0xce98
        cp (hl)
        jr nc,48979$
        ld h,#0xdb
        ld l,a
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,l
        push af
        ld h,d
        ld l,e
        .irp edge,0xce90,0xce94
            ld a,(edge)
            ld e,a
            ld a,(hl+)
            sub e
            ld c,a
            ld a,(edge+1)
            ld e,a
            ld a,(hl+)
            sbc e
            ld b,a
            ld a,(edge+2)
            sub c
            ld a,(edge+3)
            sbc b
            jr c,48978$
        .endm
        ld a,(hl+)
        cp #6
        jr nc,48976$
        ld a,(hl)
        or a
        jr z,48978$
        jr 48977$
48976$:
        cp #20
        jr nz,48978$
        bit 7,(hl)
        jr nz,48978$
48977$:
        pop af
        ld (#0xce9a),a
        ld de,#-5
        add hl,de
        ld b,h
        ld c,l
        ret
48978$:
        pop af
        jr 48972$
48979$:
        ld bc,#0
        ret
    __endasm;
}
static uint16_t candidates(uint16_t range,uint8_t yaw) {
    uint16_t count=0;
    /* The compact list uses at most 95 eight-byte entries starting
       at A400. Only a full scan can reach the AA00 collision cache. */
    int8_t cs=sin128[(uint8_t)(yaw+64)], sn=sin128[yaw];
    SVBK_REG=4;
    SWITCH_RAM(0);
    int16_t box[4];
    uint16_t offset=64u*(range==64 ? 0 : range==65 ? 1 : range==1050 ? 2 : 3)+(yaw&63);
    copy_rom(&aim_data,offset*8u,box,8);
    int16_t xmin=box[0],ymin=box[2];
    uint16_t xspan=box[1],yspan=box[3];
    switch (yaw>>6) {
        case 1: xmin=-box[2]-box[3]; ymin=box[0]; xspan=box[3]; yspan=box[1]; break;
        case 2: xmin=-box[0]-box[1]; ymin=-box[2]-box[3]; break;
        case 3: xmin=box[2]; ymin=-box[0]-box[1]; xspan=box[3]; yspan=box[1]; break;
    }
    AIM_BOX[0]=G.x+xmin; AIM_BOX[1]=xspan;
    AIM_BOX[2]=G.y+ymin; AIM_BOX[3]=yspan;
    /* DB40..DBFF is already populated in source order. The exclusive
       end at DC00 would wrap the byte cursor, so 96 uses the full scan. */
    uint8_t local=CACHED_VIEW(view_mode) && HAS_GRID && CACHED_BODIES<96;
    if (local) {
        AIM_CURSOR=0x40;
        AIM_END=0x40u+2u*CACHED_BODIES;
    } else {
        G.footing_block=65535;
        AIM_END=(uint16_t)(THINGS+G.level.objects)+4;
    }
    uint8_t diagonal=(cs<0 ? -cs : cs)+(sn<0 ? -sn : sn);
    for (Thing *o=local ? local_body() : next_target(THINGS); o;
         o=local ? local_body() : next_target(o+1)) {
        int16_t dx=o->x-G.x, dy=o->y-G.y;
        int16_t z=combat_dot(dx,cs,dy,sn);
        uint8_t r=solid_radius(o);
        if (z < -(int16_t)r || z > (int16_t)range+r) continue;
        int16_t side=combat_dot(dy,cs,-dx,sn);
        if (side < -((z>>3)+2*r) || side > (z>>3)+2*r) continue;
        SWITCH_RAM(3);
        Aim *a=&CANDIDATES[count++];
        a->thing=o; a->visibility=0; a->depth=z; a->side=side;
        /* Doom traces a diagonal across the actor's axis-aligned bounding box. */
        a->radius=(uint16_t)r*diagonal>>6;
        SWITCH_RAM(0);
    }
    return count;
}

static uint8_t level_sector(uint16_t x,uint16_t y) {
    uint16_t bx=x>>7, by=y>>7;
    if (bx>=G.level.width || by>=G.level.height) return 255;
    uint16_t id;
    copy_rom(&G.level.index,2*(by*G.level.width+bx),&id,2);
    uint16_t cell=((id&127)<<6)+((y>>1)&56)+((x>>4)&7);
    uint8_t zone;
    copy_rom(&G.level.blocks[id>>7],cell,&zone,1);
    return zone;
}

static uint8_t trace_clear(const Thing *o,int16_t *slope) {
    int16_t dx=o->x-G.x, dy=o->y-G.y;
    uint16_t ax=dx<0 ? -dx : dx, ay=dy<0 ? -dy : dy;
    uint8_t n=((ax>ay ? ax : ay)>>4)+1;
    uint8_t target=sector_at(o->x,o->y);
    if (target==255) target=level_sector(o->x,o->y);
    if (target>=G.level.sectors) return 0;
    /* The player's physical cell may use a different canonical alias
       from the original BSP sector. The footprint sets the eye height. */
    uint8_t origin=sector_at(G.x,G.y);
    uint8_t decision=origin==255 ? COMBAT_EXACT : SIGHT_MAP(origin,target);
    if (decision==COMBAT_BLOCKED) return 0;
    int16_t eye=8*(int16_t)SECT[G.support_sector].floor+36;
    int16_t bottom=8*(int16_t)SECT[target].floor-eye;
    int16_t top=bottom+(o->kind==20 ? 42 : o->kind==4 ? 64 : 56);
    /* Preserve the open interval of slopes through consecutive portals. */
    int16_t low=-100, high=100;
    int16_t span=ax>ay ? ax : ay;
    if (!span) return 1;
    /* For a certified unobstructed hitscan, a target crossing the eye
       plane is in the aiming cone. Prove a nonempty rounded interval
       without two 32-bit divides. Even the shortest target spans 42
       units, so one end is >=21 from zero and 21*160 > 2048.
       Missile aim still needs the exact midpoint. */
    if (!slope && decision==COMBAT_CLEAR && origin==G.zone &&
        bottom<=0 && top>=0 && span<=2048) return 1;
    int16_t lower=(int32_t)bottom*160/span, upper=(int32_t)top*160/span;
    if (lower>low) low=lower;
    if (upper<high) high=upper;
    if (low>=high) return 0;
    if (decision==COMBAT_CLEAR && origin==G.zone) {
        if (slope) *slope=(low+high)>>1;
        return 1;
    }
    uint8_t previous=G.zone;
    sight_axis(&TRACE.x,G.x,dx,n);
    sight_axis(&TRACE.y,G.y,dy,n);
    TRACE.index=0;
    TRACE.count=n;
    for (;;) {
        uint8_t s=next_sector(previous);
        if (s==254) break;
        int16_t x=TRACE.x.pos,y=TRACE.y.pos;
        if (s==255) s=level_sector(x,y);
        if (s>=G.level.sectors) return 0;
        if (s==previous) continue;
        const Sector *a=&SECT[s],*b=&SECT[previous];
        int8_t floor=a->floor>b->floor ? a->floor : b->floor;
        int8_t ceil=a->ceil<b->ceil ? a->ceil : b->ceil;
        if (floor>=ceil) return 0;
        int16_t distance=ax>ay ? (dx<0 ? G.x-x : x-G.x) : (dy<0 ? G.y-y : y-G.y);
        if (!distance) distance=1;
        if (a->floor!=b->floor) {
            lower=((int32_t)floor*8-eye)*160/distance;
            if (lower>low) low=lower;
        }
        if (a->ceil!=b->ceil) {
            upper=((int32_t)ceil*8-eye)*160/distance;
            if (upper<high) high=upper;
        }
        if (low>=high) return 0;
        previous=s;
    }
    if (slope) *slope=(low+high)>>1;
    return 1;
}

/* P_SpawnPlayerMissile tries center, left, then right within 1024 units.
   Convert the midpoint of the visible slope interval to Q4 vertical speed. */
void rocket_aim(uint8_t *yaw,int16_t *dz) BANKED {
    static const int8_t offset[]={0,-4,4};
    AIM_BATCH_RANGE=0;
    *dz=0;
    uint16_t n=candidates(1050,G.yaw);
    for (uint8_t pass=0;pass<3;++pass) {
        uint8_t angle=G.yaw+offset[pass];
        uint16_t nearest=1025;
        int16_t velocity=0;
        SWITCH_RAM(3);
        for (uint16_t j=0;j<n;++j) {
            Aim a=CANDIDATES[j];
            int16_t side=a.side,depth=a.depth;
            if (pass) {
                /* Rotate by 5.625 degrees. cos=255/256, sin=25/256. */
                int16_t offset=((int32_t)a.depth*25)>>8;
                side=side-(side>>8)+(pass==1 ? offset : -offset);
                offset=((int32_t)a.side*25)>>8;
                depth=depth-(depth>>8)+(pass==1 ? -offset : offset);
            }
            if (depth<=0 || depth>=nearest || side < -(int16_t)a.radius || side>a.radius) continue;
            SWITCH_RAM(0);
            int16_t slope=0;
            uint8_t clear=trace_clear(a.thing,&slope);
            SWITCH_RAM(3);
            if (!clear) continue;
            int16_t dx=a.thing->x-G.x,dy=a.thing->y-G.y;
            uint16_t ax=dx<0 ? -dx : dx,ay=dy<0 ? -dy : dy;
            nearest=depth;
            velocity=(int32_t)slope*2*(ax>ay ? ax : ay)/nearest;
        }
        SWITCH_RAM(0);
        if (nearest<=1024) { *yaw=angle; *dz=velocity; return; }
    }
    *yaw=G.yaw;
}

/* Exact floor(deviation * depth / 2608). Form the 12.4 product
   in a 24-bit accumulator, then divide its upper 16 bits by 163.
   The result is at most 200, so eight quotient bits suffice. */
static uint8_t spread_distance(uint16_t depth,uint8_t deviation) NAKED {
    depth; deviation;
    __asm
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
        ; Product high nibble in B. Shift the product right four.
        swap l
        ld a,l
        and #15
        ld l,a
        swap h
        ld a,h
        and #0xf0
        or l
        ld l,a
        ld a,h
        and #15
        swap b
        or b
        ld h,a
        ld de,#20864
        ld bc,#0x0800
48980$:
        ld a,l
        sub e
        ld a,h
        sbc d
        jr c,48981$
        ld h,a
        ld a,l
        sub e
        ld l,a
        scf
        jr 48982$
48981$:
        and a
48982$:
        rl c
        srl d
        rr e
        dec b
        jr nz,48980$
        ld a,c
        ret
    __endasm;
}
void player_hitscan(uint8_t w,uint8_t refire) BANKED {
    uint8_t pellets=w==2 ? 7 : 1, melee=!w || w==5;
    uint16_t range=melee ? 64+(w==5) : 2048;
    uint16_t count;
    if (AIM_BATCH_RANGE==range) count=BATCH_AIM_COUNT;
    else {
        count=candidates(range,G.yaw);
        BATCH_AIM_COUNT=count;
        AIM_BATCH_RANGE=range;
    }
    while (pellets--) {
        uint8_t power=melee ? 2*(1+doom_random()%10) : 5*(1+doom_random()%3);
        int16_t spread=0;
        if (w==2 || refire || melee) {
            spread=doom_random();
            spread-=doom_random();
        }
        uint16_t reach=range;
        uint8_t deviation=spread<0 ? -spread : spread;
        Thing *target=NULL;
        SWITCH_RAM(3);
        for (uint16_t i=0;i<count;++i) {
            Aim *a=&CANDIDATES[i];
            Thing *o=a->thing;
            if (o->kind==20 ? o->state>=128 : !o->state) continue;
            int16_t depth=a->depth>0 ? a->depth : 0;
            if (depth>reach) continue;
            /* 2^18 binary-angle units of spread per random step. */
            int16_t miss=a->side;
            if (deviation) {
                /* 2608 = 16 * 163. After the first shift the largest
                   numerator is 255 * 2048 / 16 = 32640. */
                int16_t offset=spread_distance(depth,deviation);
                miss+=spread<0 ? offset : -offset;
            }
            if (miss<-(int16_t)a->radius || miss>a->radius) continue;
            if (!a->visibility) {
                SWITCH_RAM(0);
                uint8_t clear=trace_clear(o,NULL);
                SWITCH_RAM(3);
                a->visibility=clear ? 1 : 2;
            }
            if (a->visibility==1) { reach=depth; target=o; }
        }
        SWITCH_RAM(0);
        if (G.shot_actions) {
            uint8_t line=aimed_action(1,reach);
            if (line!=255) {
                AIM_BATCH_RANGE=0;
                Action action=TRIGGERS[line];
                press_switch(line,action.type);
                operate(&action);
                if (line_has_switch(line)) play_sound(SFX_SWTCHN);
            }
            SVBK_REG=4;
        }
        if (w==5) play_sound(target ? SFX_SAWHIT : SFX_SAWFUL);
        else if (!w && target) play_sound(SFX_PUNCH);
        if (target) {
            AIM_BATCH_RANGE=0;
            if (target->kind==20) hit_barrel(target,power);
            else monster_hit(target,power);
            SVBK_REG=4;
        }
    }
}
