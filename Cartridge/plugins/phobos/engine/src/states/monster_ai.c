#pragma bank 255
#include "doom.h"
#include "thing_solidity.h"
#include "combat_index.h"
#include "command_queue.h"
#include "hearing_cache.h"
#include "sector_lookup.h"
#include "sin128.inc"
#include <stdlib.h>

/* The weapon slot stages up to 640 bytes, the three world slots up to 576.
   The densest Episode One map has 118 monsters on medium. Index by Thing ID
   so item drops never shift a brain. */
typedef struct { uint16_t target; uint8_t threshold; } Target;
typedef struct { uint8_t state, delay, reaction; } Thinker;
typedef struct { uint8_t heading, moves, step; } Chase;
#define INDEX ((uint8_t *)0xd280u)
#define TARGETS ((Target *)0xd680u)
#define THINKERS ((Thinker *)0xda80u)
#define CHASES ((Chase *)0xde80u)
#define AI_CURSOR (*(uint8_t *)0xd8feu)
#define BRAIN_COUNT (*(uint8_t *)0xcd38u)
#define NOISE_SECTOR (*(uint8_t *)0xcd39u)
/* SRAM3, between the 16-byte tile transfer at BF80 and the remap code at
   BFB0. The two largest shotgun poses use all 640 bytes of WRAM1's gun slot. */
#define HEARD ((uint8_t *)0xbf90u)
enum { LOOK, PURSUE, WINDUP, RECOVER, HURT };
static const uint8_t stride[]={4,3,3,2,3,4}, recovery[]={16,20,6,8,8,16};
static uint16_t distance(int16_t x,int16_t y) {
    uint16_t ax=abs(x),ay=abs(y);
    return ax>ay ? ax+(ay>>1) : ay+(ax>>1);
}
/* A sleeping monster stays in one sector between noises. These two
   64-byte gaps follow the last pixels of the third and fourth OBJ slots. */
static uint8_t *hearing_sector(uint8_t k) {
    return k<64 ? (uint8_t *)0xda40u+k : (uint8_t *)0xde40u+(k-64);
}
static uint8_t allocate(uint16_t id,uint8_t heading) {
    if (BRAIN_COUNT==128) return 255;
    uint8_t k=BRAIN_COUNT++;
    INDEX[id]=k;
    *hearing_sector(k)=255;
    TARGETS[k].target=TARGET_NONE; TARGETS[k].threshold=0;
    THINKERS[k].state=LOOK; THINKERS[k].delay=1+(id%10); THINKERS[k].reaction=8;
    CHASES[k].heading=heading; CHASES[k].moves=CHASES[k].step=0;
    return k;
}
void reset_monsters(void) BANKED {
    Rom data={184+G.mission,(const uint8_t *)0xc000};
    SVBK_REG=1;
    memset(INDEX,255,384);
    SWITCH_RAM(3); memset(HEARD,0,32); SWITCH_RAM(0);
    SVBK_REG=4; AI_CURSOR=0; SVBK_REG=1;
    invalidate_hearing();
    BRAIN_COUNT=0; NOISE_SECTOR=255; *(uint8_t *)0xcd3cu=0;
    for (uint16_t id=0;id<G.level.objects;++id) {
        SVBK_REG=4;
        if (THINGS[id].kind>=6) continue;
        uint8_t face;
        copy_rom(&data,BRAIN_COUNT,&face,1);
        SVBK_REG=1; allocate(id,face);
    }
    SVBK_REG=4;
}
void retaliate(uint16_t id,uint16_t source,uint8_t pain) BANKED {
    SVBK_REG=1;
    uint8_t k=INDEX[id];
    if (k==255) k=allocate(id,0);
    if (k!=255) {
        Target *goal=&TARGETS[k]; Thinker *ai=&THINKERS[k];
        if (source!=TARGET_NONE && source!=id && (!goal->threshold || goal->target==TARGET_NONE)) {
            goal->target=source; goal->threshold=100;
            if (ai->state==LOOK) { ai->state=PURSUE; ai->delay=1; }
        }
        ai->reaction=0;
        if (pain) {
            SVBK_REG=4; uint8_t wait=THINGS[id].kind<2 ? 6 : 4;
            SVBK_REG=1; ai->state=HURT; ai->delay=wait;
        }
    }
    SVBK_REG=4;
}
uint8_t monster_pose(uint16_t id) BANKED {
    SVBK_REG=1;
    uint8_t k=INDEX[id],pose=0;
    if (k!=255) {
        uint8_t state=THINKERS[k].state;
        pose=state==HURT ? 4 : state==WINDUP || state==RECOVER ? 2 : (CHASES[k].step>>1)&1;
    }
    SVBK_REG=4; return pose;
}

/* Flood pass zero along normal portals. Pass one seeds the far side of each
   sound-blocking line and continues through normal portals only. */
#define QUEUE ((uint8_t *)0xa400u)
#define DIST ((uint8_t *)0xa500u)
#define ADJ ((uint8_t *)0xa600u)
void alert_monsters(void) BANKED {
    uint8_t source=SPECIAL_SECTOR;
    if (source==255) return;
    /* The source graph is symmetric. Every sector reached in pass zero
       has exactly the same zero- and one-barrier reachability until a
       door or floor moves. HEARD is cumulative and is never cleared here. */
    SVBK_REG=5;
    if (NOISE_SECTOR<254 && OPEN_AREAS_VALID && (OPEN_AREAS[source>>3] & (1u<<(source&7)))) {
        NOISE_SECTOR=source;
        SVBK_REG=4;
        return;
    }
    AIM_BATCH_RANGE=0; /* The alert queue shares the aim scratch. */
    NOISE_SECTOR=source;
    Rom data={184+G.mission,(const uint8_t *)0xc000};
    SWITCH_RAM(3);
    memset(DIST,255,G.level.sectors);
    uint16_t tail=1, normal=0;
    uint8_t boundary=0;
    DIST[source]=0; QUEUE[0]=source;
    for (uint8_t pass=0;pass<2;++pass) {
        uint16_t start=pass ? tail : 0;
        for (uint16_t j=0;j<tail;++j) {
            uint8_t sec=QUEUE[j], count; uint16_t offset;
            copy_rom(&data,128+2u*sec,&offset,2);
            copy_rom(&data,offset,&count,1);
            copy_rom(&data,offset+1,ADJ,2u*count);
            for (uint8_t n=0;n<count;++n) {
                uint8_t to=ADJ[2u*n],barrier=ADJ[2u*n+1];
                if (DIST[to]!=255) continue;
                if (barrier!=(pass && j<start)) {
                    if (!pass) boundary=1;
                    continue;
                }
                const Sector *a=&SECT[sec],*b=&SECT[to];
                int8_t floor=a->floor>b->floor ? a->floor : b->floor;
                int8_t ceil=a->ceil<b->ceil ? a->ceil : b->ceil;
                if (floor>=ceil) continue;
                DIST[to]=pass; QUEUE[tail++]=to;
            }
        }
        if (!pass) {
            normal=tail;
            if (!boundary) break;
        }
    }
    memset(OPEN_AREAS,0,32);
    for (uint16_t i=0;i<tail;++i) {
        uint8_t s=QUEUE[i], mask=1u<<(s&7);
        HEARD[s>>3]|=mask;
        if (i<normal) OPEN_AREAS[s>>3]|=mask;
    }
    OPEN_AREAS_VALID=1;
    SVBK_REG=4; SWITCH_RAM(0);
}
static uint8_t hears(Thing *o,uint8_t k) {
    if (NOISE_SECTOR==255) return 0;
    SVBK_REG=1;
    uint8_t *cached=hearing_sector(k), s=*cached;
    if (s==255) {
        SVBK_REG=4; s=original_sector(o->x,o->y);
        SVBK_REG=1; *cached=s;
    }
    SWITCH_RAM(3);
    uint8_t bit=HEARD[s>>3]&(1u<<(s&7));
    SWITCH_RAM(0);
    SVBK_REG=4;
    return bit;
}
#include "combat_dot.h"
static int16_t along(int16_t dx,int16_t dy,int8_t cs,int8_t sn) {
    /* Preserve the original two-bit coordinate truncation and signed
       16-bit accumulator wrap before the final four-bit shift. */
    uint16_t z=combat_dot(dx&~3,cs,dy&~3,sn);
    return (int16_t)(z<<4)>>4;
}
static void pellet(uint16_t id,uint8_t yaw,int16_t slope,uint16_t goal) {
    Thing *a=&THINGS[id];
    int16_t spread=doom_random(); spread-=doom_random();
    yaw+=spread>>4;
    uint8_t power=3*(1+doom_random()%5);
    int8_t cs=sin128[(uint8_t)(yaw+64)],sn=sin128[yaw];
    uint16_t best=2049,hit=TARGET_NONE;
    uint8_t sec=sector_at(a->x,a->y);
    if (sec==255) return;
    int16_t eye=(int16_t)SECT[sec].floor*8+36;
    /* Use the shot-body pointers for all pellets. They omit decorations
       and retain original object order. Dead bodies are rechecked below. */
    uint8_t cached=HAS_GRID && CACHED_BODIES<=96;
    const uint16_t *targets=HAS_SOLID_INDEX ? SOLID_IDS : ACTIVE;
    uint16_t count=cached ? CACHED_BODIES : targets==ACTIVE ? G.active_count : SOLID_COUNT;
    for (uint16_t j=0;j<=count;++j) {
        uint16_t victim=TARGET_PLAYER,x=G.x,y=G.y;
        uint8_t radius=16,height=56;
        if (j<count) {
            Thing *o=cached ? BODY_CACHE[j] : &THINGS[targets[j]];
            if (o==a || (o->kind>=6 && o->kind!=20) || !(radius=solid_radius(o))) continue;
            /* A local enemy burst can still strike another body or barrel.
               Keep nearby interceptors, the intended target and the player. */
            if (CACHED_VIEW(view_mode) &&
                ((uint16_t)(o->x-a->x+256)>=512 || (uint16_t)(o->y-a->y+256)>=512) &&
                (goal>=G.level.objects || o!=&THINGS[goal])) continue;
            x=o->x; y=o->y; height=o->kind==4 ? 64 : o->kind==20 ? 42 : 56;
        }
        int16_t dx=x-a->x,dy=y-a->y,z=along(dx,dy,cs,sn);
        if (z<0 || z>=best || abs(along(dy,-dx,cs,sn))>((uint16_t)radius*(abs(cs)+abs(sn))>>6)) continue;
        uint8_t s=j==count ? G.support_sector : sector_at(x,y);
        if (s==255) continue;
        int16_t above=eye+((int32_t)slope*z>>8)-(int16_t)SECT[s].floor*8;
        if (above<0 || above>height || !actor_sight(a->x,a->y,x,y)) continue;
        if (j<count) victim=cached ? (uint16_t)(BODY_CACHE[j]-THINGS) : targets[j];
        best=z; hit=victim;
    }
    if (hit==TARGET_PLAYER) damage(power);
    else if (hit!=TARGET_NONE) {
        if (THINGS[hit].kind==20) hit_barrel_from(&THINGS[hit],power,id);
        else monster_hit_from(&THINGS[hit],power,id);
    }
    SVBK_REG=4;
}
static void attack(uint16_t id,uint16_t target,uint16_t x,uint16_t y,uint16_t dist,uint8_t reach) {
    Thing *o=&THINGS[id];
    uint8_t kind=o->kind,yaw=actor_bearing(x-o->x,y-o->y);
    if (target==TARGET_PLAYER && PARTIAL_INVIS) {
        int16_t jitter=doom_random(); jitter-=doom_random(); yaw+=jitter>>3;
    }
    uint8_t sector=sector_at(o->x,o->y),dest=target==TARGET_PLAYER ? G.support_sector : sector_at(x,y);
    if (sector==255 || dest==255) return;
    int16_t rise=(int16_t)(SECT[dest].floor-SECT[sector].floor)*8;
    if (kind<2 || kind==5) {
        monster_voice(id,kind,VOICE_ATTACK);
        int16_t slope=(int32_t)(rise-8)*256/(dist ? dist : 1);
        uint8_t n=kind==1 ? 3 : 1;
        while (n-- && G.mode==PLAY) pellet(id,yaw,slope,target);
    } else if (dist<reach && actor_sight(o->x,o->y,x,y)) {
        monster_voice(id,kind,kind==3 ? VOICE_ATTACK : VOICE_CLAW);
        uint8_t power=kind==3 ? 4*(1+doom_random()%10) : (kind==4 ? 10 : 3)*(1+doom_random()%8);
        if (target==TARGET_PLAYER) damage(power); else monster_hit_from(&THINGS[target],power,id);
    } else if (kind!=3) {
        monster_voice(id,kind,VOICE_ATTACK);
        uint16_t travel=dist/(kind==4 ? 15 : 10);
        launch_missile(kind==4 ? 30 : 29,id,yaw,rise*16/(int16_t)(travel ? travel : 1));
    }
}
static void think(uint16_t id,uint8_t k,uint8_t *moved) {
    /* Timers and targets live in WRAM1. Copy before switching to the Thing
       bank and commit before an attack which can cause immediate retaliation. */
    Target goal=TARGETS[k]; Thinker ai=THINKERS[k]; Chase chase_state=CHASES[k];
    SVBK_REG=4;
    Thing *o=&THINGS[id]; uint8_t kind=o->kind;
    uint16_t x=G.x,y=G.y;
    if (goal.target<G.level.objects) {
        Thing *target=&THINGS[goal.target];
        if (target->kind<6 && target->state) { x=target->x; y=target->y; }
        else { goal.target=TARGET_NONE; goal.threshold=0; ai.state=LOOK; }
    }
    int16_t dx=x-o->x,dy=y-o->y;
    uint16_t dist=distance(dx,dy);
    uint8_t reach=44+(goal.target<G.level.objects ? solid_radius(&THINGS[goal.target]) : 16);
    uint8_t strike=0;
    ai.delay=stride[kind];
    if (ai.state==LOOK || goal.target==TARGET_NONE) {
        uint8_t heard=hears(o,k);
        uint8_t facing=(uint8_t)(actor_bearing(dx,dy)-32*(chase_state.heading&7)+64)<=128;
        ai.delay=10;
        if ((heard && !(chase_state.heading&8)) ||
            ((heard || facing || dist<64) && actor_sight(o->x,o->y,x,y))) {
            goal.target=TARGET_PLAYER; ai.state=PURSUE; ai.delay=1;
            monster_voice(id,kind,VOICE_ALERT);
        }
    } else if (ai.state==WINDUP) {
        strike=1; ai.state=RECOVER; ai.delay=recovery[kind];
    } else {
        uint8_t follow=ai.state==RECOVER;
        uint8_t hurt=ai.state==HURT;
        ai.state=PURSUE;
        if (ai.reaction) --ai.reaction;
        if (goal.threshold) --goal.threshold;
        uint8_t melee=kind>=2 && kind<=4 && dist<reach;
        if (!follow && (melee || (kind!=3 && !ai.reaction && (hurt || !chase_state.moves)))) {
            int16_t chance=(int16_t)dist-64-(kind<2 ? 128 : 0);
            if (chance>200) chance=200;
            if (actor_sight(o->x,o->y,x,y) && (melee || hurt || doom_random()>=chance)) {
                ai.state=WINDUP; ai.delay=kind<2 || kind==5 ? 10 : 16;
            }
        }
        if (ai.state==PURSUE) {
            uint8_t s=sector_at(o->x,o->y);
            if (s!=255) {
                uint8_t dir=chase_state.heading&7;
                if (!chase_state.moves || follow) {
                    dir=(uint8_t)(actor_bearing(dx,dy)+16)>>5;
                    chase_state.moves=1+(doom_random()&15);
                }
                --chase_state.moves;
                uint8_t next=chase(o,dir,s);
                if (next==255) chase_state.moves=0;
                else {
                    /* A cached body is always tested at its live position.
                       Only arrivals inside the cached square can add a contact. */
                    if ((uint16_t)(o->x-*(uint16_t *)0xccf0u+80)<=160 &&
                        (uint16_t)(o->y-*(uint16_t *)0xccf2u+80)<=160) *moved=1;
                    chase_state.heading=next; ++chase_state.step;
                    SVBK_REG=1; *hearing_sector(k)=255; SVBK_REG=4;
                }
            }
            if (doom_random()<3) monster_voice(id,kind,VOICE_ACTIVE);
        }
    }
    SVBK_REG=1; TARGETS[k]=goal; THINKERS[k]=ai; CHASES[k]=chase_state;
    SVBK_REG=4;
    if (strike) attack(id,goal.target,x,y,dist,reach);
}
/* An inactive timer only needs one decrement. Stay in source order and
   stop before every due actor. A hit or retaliation can still change a
   later timer before it is examined. Enter and exit in WRAM4. */
typedef char ThinkerStride[(sizeof(Thinker)==3 && offsetof(Thinker,delay)==1 &&
    sizeof(Thing)==6 && offsetof(Thing,state)==5 && AI_LIMIT<=120)?1:-1];
static uint8_t next_due(uint8_t i) NAKED {
    i;
    __asm
        ld c,a
        ld a,(#0xd8f8)
        ld b,a
49600$:
        ld a,c
        cp b
        jr nc,49605$
        add a
        add #0x10
        ld h,#0xde
        ld l,a
        ld a,(hl+)
        ld e,a
        ld d,(hl)
        ld h,d
        ld l,e
        add hl,hl
        add hl,de
        add hl,hl
        push bc
        ld bc,#0xd005
        add hl,bc
        ld a,(hl-)
        or a
        jr z,49603$
        ld a,(hl)
        cp #6
        jr nc,49603$
        ld a,#1
        ldh (#0x70),a
        ld hl,#0xd280
        add hl,de
        ld a,(hl)
        cp #255
        jr z,49604$
        ld e,a
        ld d,#0
        ld h,d
        ld l,e
        add hl,hl
        add hl,de
        ld bc,#0xda81
        add hl,bc
        ld a,(hl)
        cp #2
        jr c,49604$
        dec (hl)
        ld a,#4
        ldh (#0x70),a
49603$:
        pop bc
        inc c
        jr 49600$
49604$:
        ld a,#4
        ldh (#0x70),a
        pop bc
49605$:
        ld a,c
        ret
    __endasm;
}
void advance_monsters(uint8_t elapsed) BANKED {
    /* The caller advances one authoritative 35 Hz tic at a time. Never
       truncate pending time according to how many pictures were rendered. */
    if (!elapsed) return;
    uint8_t moved=0;
    SVBK_REG=4;
    uint16_t *ids=HAS_AI_INDEX ? AI_IDS : ACTIVE;
    uint16_t count=ids==ACTIVE ? G.active_count : AI_COUNT;
    /* A detailed frame can take several command intervals to finish.
       Only share Fast Play's scheduler in these modes while a crowd
       has at least eight queued commands to catch up on. */
    if (ids==AI_IDS && count>1 && (CACHED_VIEW(view_mode) ||
        (count>=5 && pending_commands()>=8))) {
        /* Budget one scheduled actor per tic, or three per four tics
           in crowds. Account for elapsed tics in the delay countdown.
           Excess actions are deferred. Movement and attacks can slow
           down when many actors are awake. Never discard player input. */
        if (count>=5 && !(G.ticks&3)) return;
        uint8_t j=AI_CURSOR;
        if (j>=count) j=0;
        AI_CURSOR=j+1;
        uint16_t id=ids[j];
        Thing *o=&THINGS[id];
        if (o->kind>=6 || !o->state) return;
        SVBK_REG=1;
        uint8_t k=INDEX[id];
        if (k==255) k=allocate(id,0);
        if (k!=255) {
            uint8_t delay=THINKERS[k].delay;
            if (count>=5) count+=count/3;
            if (delay<=count) think(id,k,&moved);
            else THINKERS[k].delay=delay-count;
        }
        SVBK_REG=4;
        if (moved) invalidate_contacts();
        return;
    }
    for (uint16_t j=0;j<count && G.mode==PLAY;++j) {
        if (ids==AI_IDS && elapsed==1) {
            j=next_due((uint8_t)j);
            if (j>=count) break;
        }
        uint16_t id=ids[j]; Thing *o=&THINGS[id];
        if (o->kind>=6 || !o->state || (ids==ACTIVE && sector_at(o->x,o->y)==255)) continue;
        SVBK_REG=1; uint8_t k=INDEX[id], remaining=elapsed;
        if (k==255) k=allocate(id,0);
        if (k!=255) {
            Thinker *ai=&THINKERS[k];
            while (remaining>=ai->delay && G.mode==PLAY) {
                remaining-=ai->delay;
                think(id,k,&moved);
                SVBK_REG=1;
            }
            ai->delay-=remaining;
        }
        SVBK_REG=4;
    }
    if (moved) invalidate_contacts();
}
