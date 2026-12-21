#pragma bank 255
#define DOOM_USE_SHOT_HELPER
#include "doom.h"
#include "sector_lookup.h"
#include <stdlib.h>
#include "sin128.inc"
#include "thing_solidity.h"
#include "combat_index.h"
#include "sound_world.inc"

#define last_tic (*(uint8_t *)0xcdc6u)
static void move_missile(uint8_t slot, uint8_t steps);

/* Missiles reuse a compact list of shootable neighbors for all half-steps
   in the same update. The renderer borrows this memory after combat. */
#define BODIES ((Thing **)0xdc00u)
typedef struct { uint8_t rx,ry,fx,fy; } Horizontal;
#define XY ((Horizontal *)0xdcc0u)
#define BODY_COUNT (*(uint8_t *)0xddb0u)
static void collect_bodies(void) {
    if (HAS_GRID && CACHED_BODIES<=96) {
        BODY_COUNT=CACHED_BODIES;
        if (BODY_COUNT) memcpy(BODIES,BODY_CACHE,(uint8_t)(BODY_COUNT*2));
        return;
    }
    uint8_t count=0;
    const uint16_t *ids=HAS_SOLID_INDEX ? SOLID_IDS : ACTIVE;
    const uint16_t *end=ids+(ids==ACTIVE ? G.active_count : SOLID_COUNT);
    while (ids!=end) {
        Thing *o=&THINGS[*ids++];
        if ((o->kind<6 && o->state) || (o->kind==20 && o->state<128)) {
            if (count==96) { BODY_COUNT=255; return; }
            BODIES[count++]=o;
        }
    }
    BODY_COUNT=count;
}
static uint8_t new_shot(uint8_t kind,uint16_t x,uint16_t y,int16_t dx,int16_t dy,
                        uint16_t owner,int16_t dz) {
    SVBK_REG=4;
    for (uint8_t i=0;i<MAX_SHOTS;++i) {
        Shot *p=shot_at(i);
        if (p->t.state) continue;
        /* Crossing a lip can put the center over a different sector.
           Launch player rockets at body height, like the target box. */
        uint8_t s=owner==TARGET_PLAYER ? G.support_sector : sector_at(x,y);
        int8_t base=SECT[s==255 ? G.zone : s].floor;
        uint8_t moving=kind>=29 && kind<=31;
        FLIGHTS[i].owner=owner;
        FLIGHTS[i].z=(int16_t)base*128+(moving ? 512 : 0);
        FLIGHTS[i].dz=dz;
        SHOT_BASE[i]=base+(moving ? 3 : 0);
        p->t.x=x; p->t.y=y; p->t.kind=kind;
        p->t.state=kind==FOG_FIRST ? 72 : kind==32 ? 10 : 1;
        p->dx=dx>>7; p->dy=dy>>7;
        XY[i].rx=dx&127; XY[i].ry=dy&127;
        XY[i].fx=XY[i].fy=0;
        LIVE_SHOTS|=128;
        if (kind>=29 && kind<=32) LIVE_SHOTS|=1;
        if (kind==FOG_FIRST) ++G.fog_count;
        if (moving) {
            collect_bodies();
            move_missile(i,1);  /* P_CheckMissileSpawn's half-step. */

        }
        return i;
    }
    return MAX_SHOTS;
}
void spawn_shot(uint8_t kind,uint16_t x,uint16_t y,int8_t dx,int8_t dy) BANKED {
    new_shot(kind,x,y,(int16_t)dx*64,(int16_t)dy*64,TARGET_NONE,0);
}
void launch_missile(uint8_t kind,uint16_t owner,uint8_t yaw,int16_t dz) BANKED {
    uint8_t speed=kind==31 ? 20 : kind==30 ? 15 : 10;
    uint16_t x=G.x,y=G.y;
    SVBK_REG=4;
    if (owner!=TARGET_PLAYER) { x=THINGS[owner].x; y=THINGS[owner].y; }
    new_shot(kind,x,y,sin128[(uint8_t)(yaw+64)]*speed,sin128[yaw]*speed,owner,dz);
}
/* The live body and AI lists already check the state of a killed actor.
   A drop is a non-solid pickup. Keep the current neighborhood stable:
   insert its ID in map order, without rebuilding the collision chains or
   changing the AI cursor in the middle of an attack. */
static void index_drop(uint16_t id) {
    SVBK_REG=4;
    uint16_t count=G.active_count;
    if (INDEXED_ACTIVE!=count) {
        refresh_active();
        return;
    }
    uint8_t keep=*(uint8_t *)0xd8ffu;
    if (keep!=255) {
        /* Shift the shortened draw list to make room for the new ID.
           On exhaustion, the renderer can always use the complete list. */
        if (count+keep+2u>GRID_LIMIT || (count && ACTIVE[count-1]>=id)) {
            *(uint8_t *)0xd8ffu=255;
        } else {
            uint16_t *end=ACTIVE+count+keep;
            end[1]=id;
            while (keep--) { end[0]=end[-1]; --end; }
            ++*(uint8_t *)0xd8ffu;
        }
    }
    /* A full thing table may reuse the ID of a previously collected item. */
    uint16_t i=count;
    while (i && ACTIVE[i-1]>id) --i;
    if (!i || ACTIVE[i-1]!=id) {
        for (uint16_t j=count;j>i;--j) ACTIVE[j]=ACTIVE[j-1];
        ACTIVE[i]=id;
        INDEXED_ACTIVE=G.active_count=count+1;
    }
    invalidate_contacts();
}
void monster_hit(Thing *o,uint16_t power) BANKED { monster_hit_from(o,power,TARGET_PLAYER); }
void monster_hit_from(Thing *o,uint16_t power,uint16_t source) BANKED {
    G.struck_id = (uint16_t)(o - THINGS);
    uint16_t health = o->state;
    if (o->kind == 4) {
        uint8_t shift=(G.struck_id&3)*2;
        SWITCH_RAM(2);
        uint8_t *page=BARON_PAGES+(G.struck_id>>2);
        health += 255u*((*page>>shift)&3);
        uint16_t remaining = health>power ? health-power : 0;
        uint8_t high=remaining ? (remaining-1)/255u : 0;
        *page=(*page&~(3u<<shift))|(high<<shift);
        SWITCH_RAM(0);
        o->state=remaining-high*255u;
    }
    G.struck_ticks = 5;
    for (uint8_t i = 0; i < G.seen_count; ++i)
        if (G.seen[i].id == G.struck_id)
            G.seen[i].pose = health > power ? 4 : 5;
    if (health > power) {
        uint8_t pain=monster_feedback(G.struck_id, o->kind, VOICE_PAIN);
        retaliate(G.struck_id,source,pain);
        if (o->kind != 4) o->state -= power;
        return;
    }
    static const uint8_t gib_threshold[] = {20,30,60};
    uint8_t gib = o->kind < 3 && power - health > gib_threshold[o->kind];
    monster_feedback(G.struck_id, o->kind, gib ? VOICE_GIB : VOICE_DEATH);
    o->state = 0;
    ++G.kills;
    if (o->kind <= 1) {
        uint16_t n=G.level.objects;
        if (n<380) ++G.level.objects;
        else {
            for (n=0;n<G.level.objects && THINGS[n].kind!=255;++n) {}
        }
        if (n>=G.level.objects) return;
        THINGS[n].x = o->x;
        THINGS[n].y = o->y;
        THINGS[n].kind = o->kind ? 13 : 6;
        THINGS[n].state = 2; /* Dropped ammunition or weapon. */
        index_drop(n);
    }
    if (o->kind == 4 && G.bosses && !--G.bosses && G.mission == 7)
        BOSS_WAIT = 48-(doom_random()&3); /* A_BossDeath on entry to BOSS_DIE7. */
}
/* The blast uses Doom's distance to the target's bounding box. Sweep live
   sector openings between its eye and the explosion to reject occluded hits. */
static uint8_t blast_damage(uint16_t x, uint16_t y, int8_t base, uint8_t source_height,
                            uint16_t tx, uint16_t ty, uint8_t radius, uint8_t height, uint8_t player) {
    int16_t dx = (int16_t)x - tx, dy = (int16_t)y - ty;
    uint16_t distance = abs(dx) > abs(dy) ? abs(dx) : abs(dy);
    if (distance >= 128u + radius) return 0;
    uint8_t target = sector_at(tx, ty);
    if (target == 255) return 0;
    /* The trace starts in the center sector. Its height starts at the
       supported body, even while straddling an opening. */
    int16_t eye = SECT[player ? G.support_sector : target].floor * 8 + height - height/4;
    int16_t bottom = base * 8 - eye, top = bottom + source_height;
    uint8_t steps = (distance >> 3) + 1, last = target;
    for (uint8_t i = 1; i <= steps; ++i) {
        uint8_t sector = sector_at(tx + dx*i/steps, ty + dy*i/steps);
        if (sector == last) continue;
        if (sector == 255) return 0;
        int8_t floor = SECT[sector].floor > SECT[last].floor ? SECT[sector].floor : SECT[last].floor;
        int8_t ceil = SECT[sector].ceil < SECT[last].ceil ? SECT[sector].ceil : SECT[last].ceil;
        if (floor >= ceil) return 0;
        if (SECT[sector].floor != SECT[last].floor) {
            int16_t slope = ((int32_t)floor*8 - eye)*steps/i;
            if (bottom < slope) bottom = slope;
        }
        if (SECT[sector].ceil != SECT[last].ceil) {
            int16_t slope = ((int32_t)ceil*8 - eye)*steps/i;
            if (top > slope) top = slope;
        }
        if (bottom >= top) return 0;
        last = sector;
    }
    return distance <= radius ? 128 : 128 + radius - distance;
}

#define burning (*(uint16_t *)0xcdc4u)
#define floor_tics (*(uint8_t *)0xcdc7u)
void damage(uint8_t amount) BANKED {
    if (G.mode != PLAY || !amount) return;
    if (SPECIAL_SECTOR != 255 && special_by_map[G.mission][SPECIAL_SECTOR] == 11 && amount >= G.hp) amount = G.hp-1;
    uint8_t soak = BLUE_ARMOR ? amount/2 : amount/3;
    if (soak > G.armor) soak = G.armor;
    G.armor -= soak;
    if (!G.armor) BLUE_ARMOR = 0;
    amount -= soak;
    int16_t health = (int16_t)G.hp - amount;
    G.hp = health > 0 ? health : 0;
    G.hurt = 2;
    if (health <= 0) {
        uint8_t gib = health < -100;
        player_feedback(gib ? SFX_SLOP : SFX_PLDETH, (gib ? 5 : 10) - (doom_random() & 3));
        G.mode = DEAD;
        game_panel();
    } else if (doom_random() < 255) player_feedback(SFX_PLPAIN, 4);
}

/* Episode One has at most 32 barrels per map. Keep the source of each
   live fuse across its delayed explosion, including chains of barrels. */
typedef struct { uint16_t id,owner; } Fuse;
#define FUSES ((Fuse *)0xa010u) /* SRAM1, after the checkpoint */
void hit_barrel(Thing *o,uint8_t power) BANKED { hit_barrel_from(o,power,TARGET_PLAYER); }
void hit_barrel_from(Thing *o,uint8_t power,uint16_t source) BANKED {
    if (o->kind != 20 || o->state >= 128) return;
    uint8_t hp = o->state ? o->state : 20;
    if (hp > power) {
        o->state = hp - power;
        return;
    }
    o->state = 128 + 15 - (doom_random() & 3);
    uint16_t id=o-THINGS;
    SWITCH_RAM(1); FUSES[burning].id=id; FUSES[burning].owner=source; SWITCH_RAM(0);
    ++burning;
    for (uint8_t i = 0; i < G.seen_count; ++i)
        if (G.seen[i].id == id) G.seen[i].screen = -128;
    spawn_shot(32, o->x, o->y, 0, 0);
}

static void splash(uint16_t x, uint16_t y, int8_t base,uint8_t missile,uint16_t source) {
    static const uint8_t radii[] = {20,20,20,30,24,20};
    for (uint16_t j = 0; j < G.level.objects; ++j) {
        Thing *o = &THINGS[j];
        uint8_t barrel = o->kind == 20;
        if (barrel ? o->state >= 128 : o->kind >= 6 || !o->state) continue;
        if ((uint16_t)(o->x-x+158)>316u || (uint16_t)(o->y-y+158)>316u) continue;
        uint8_t power = blast_damage(x,y,base,missile ? 8 : 10,o->x,o->y,
                                     barrel ? 10 : radii[o->kind],barrel ? 42 : o->kind == 4 ? 64 : 56,0);
        if (!power) continue;
        if (barrel) hit_barrel_from(o,power,source);
        else monster_hit_from(o,power,source);
    }
    damage(blast_damage(x,y,base,missile ? 8 : 10,G.x,G.y,16,56,1));
}

static void advance_barrels(uint8_t tics) {
    SVBK_REG = 4;
    /* Mark all deadlines first so newly ignited barrels get their full fuse
       regardless of the order of objects in the map. */
    for (uint8_t j=0;j<burning;++j) {
        SWITCH_RAM(1);
        uint16_t id=FUSES[j].id;
        SWITCH_RAM(0);
        Thing *o=&THINGS[id];
        uint8_t left=o->state-128, next=left>tics ? left-tics : 0;
        if (left>10 && next<=10) actor_sound(id,SFX_BAREXP);
        o->state=128+next;
    }
    for (uint8_t j=0;j<burning;) {
        SWITCH_RAM(1);
        Fuse fuse=FUSES[j];
        Thing *o=&THINGS[fuse.id];
        if (o->state!=128) { SWITCH_RAM(0); ++j; continue; }
        FUSES[j]=FUSES[--burning];
        SWITCH_RAM(0);
        o->kind=255;
        uint8_t s=sector_at(o->x,o->y);
        if (s!=255) splash(o->x,o->y,SECT[s].floor,0,fuse.owner);
        if (G.mode!=PLAY) return;
    }
}

void reset_combat_clock(void) BANKED {
    G.fog_count = LIVE_SHOTS = burning = floor_tics = FOUND_SECRETS = 0;
    memset(SECRET_VISITED,0,32);
    last_tic = SIM_TIC;
}

/* Gameplay clocks are the consumed command sequence, never the renderer's
   wall clock. Non-gameplay feedback still follows the physical timer. */
uint8_t combat_clock(void) BANKED {
    uint8_t now=G.mode==PLAY ? SIM_TIC : WEAPON.timer_now;
    uint8_t elapsed=now-last_tic;
    last_tic=now;
    if (!elapsed || (G.mode!=PLAY && G.mode!=DEAD)) return 0;
    feedback_tick(elapsed);
    if (G.mode!=PLAY) return 0;
    if (TELEPORT_WAIT) --TELEPORT_WAIT;
    if (BOSS_WAIT && !--BOSS_WAIT) {
        Action lower={0,0,82,(uint8_t)666,0,0};
        operate(&lower);
    }
    return elapsed;
}

/* P_PlayerThink checks the sector reached on this tic before using or firing.
   Pickups and crossing specials have already been resolved by movement. */
void combat_special_tick(void) BANKED {
    uint8_t special=SPECIAL_SECTOR==255 ? 0 : special_by_map[G.mission][SPECIAL_SECTOR];
    if (SPECIAL_SECTOR!=255 &&
        (DISABLED_SPECIALS[SPECIAL_SECTOR>>3]&(1u<<(SPECIAL_SECTOR&7)))) special=0;
    /* At a ledge the marine can still be supported by the higher
       floor while the center is over a pit. Only apply the sector
       special at floor contact. Keep the global pulse clock running. */
    if (special && SECT[G.support_sector].floor!=SECT[SPECIAL_SECTOR].floor)
        special=0;
    if (special==9) {
        uint8_t mask=1u<<(SPECIAL_SECTOR&7),*seen=SECRET_VISITED+(SPECIAL_SECTOR>>3);
        if (!(*seen&mask)) { *seen|=mask; ++FOUND_SECRETS; }
    }
    /* Vanilla checks leveltime0 before incrementing it after the thinkers. */
    if (!(floor_tics++&31)) {
        if (special==5 || special==7) {
            if (!G.sector_time) damage(special==5 ? 10 : 5);
        } else if ((special==4 || special==16) && (!G.sector_time || doom_random()<5)) damage(20);
        else if (special==11) damage(20);
    }
    if (special==11 && G.hp<=10) { G.exit_secret=0; G.exit_delay=1; }
}

/* Keep presentation-effect locals out of the live AI/projectile call stack.
   This leaf uses no shared scratch and performs no nested gameplay calls. */
static void advance_fog(void) {
    SVBK_REG=4;
    for (uint8_t i=0;G.fog_count && i<MAX_SHOTS;++i) {
        Shot *p=shot_at(i);
        if (!p->t.state || p->t.kind<FOG_FIRST) continue;
        --p->t.state;
        uint8_t step=(72-p->t.state)/6;
        uint8_t kind=FOG_FIRST+(step<2 ? step : step-2);
        if (p->t.kind!=kind || !p->t.state) LIVE_SHOTS|=128;
        p->t.kind=kind;
        if (!p->t.state) --G.fog_count;
    }
}

/* Run one complete thinker tic after the player's command and weapon action.
   This keeps newly emitted missiles on their original launch tic and prevents
   delayed rendering from advancing one system while throttling another. */
void combat_world_tick(void) BANKED {
    if (PARTIAL_INVIS) --PARTIAL_INVIS;
    if (LIGHT_GOGGLES && !--LIGHT_GOGGLES) G.redraw=2;
    if (G.sector_time) --G.sector_time;
    if (!geometry_only) advance_monsters(1);
    if (G.mode!=PLAY) return;
    if (G.fog_count) advance_fog();
    if (!geometry_only && (LIVE_SHOTS&63)) tick_doom_missiles(1);
    if (G.mode!=PLAY) return;
    advance_movers(1);
    if (!geometry_only && burning) advance_barrels(1);
    /* P_UpdateSpecials follows thinkers, including buttons just pressed. */
    if (G.button_count) release_buttons(1);
}

uint8_t line_has_switch(uint8_t line) BANKED {
    return switch_by_map[G.mission][line >> 3] & (1u << (line & 7));
}

/* Bounds of the current half-step, in the scratch space after BODY_COUNT in WRAM4.
   Scan the original pointer order so overlapping targets keep their hit priority.
   The result is the byte offset just past the first match, or zero at the end. */
#define BODY_LEFT (*(uint16_t *)0xddb2u)
#define BODY_TOP (*(uint16_t *)0xddb4u)
static uint8_t next_near_body(uint8_t offset) NAKED {
    offset;
    __asm
        ld c,a
        ld a,(#0xddb0)
        add a
        ld b,a
49080$:
        ld a,c
        cp b
        jr nc,49082$
        ld l,c
        ld h,#0xdc
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        inc c
        inc c
        .irp coord,0xddb2,0xddb4
            ld a,(#coord)
            ld e,a
            ld a,(hl+)
            sub e
            ld d,a
            ld a,(#coord+1)
            ld e,a
            ld a,(hl+)
            sbc e
            jr nz,49080$
            ld a,d
            cp #83
            jr nc,49080$
        .endm
        ld a,c
        ret
49082$:
        xor a
        ret
    __endasm;
}

static void move_missile(uint8_t i, uint8_t steps) {
    Shot *p=shot_at(i);
    Flight *flight=&FLIGHTS[i];
    uint8_t d;
    for (d=0;d<steps;++d) {
        Horizontal *motion=&XY[i];
        uint8_t fx=motion->fx+motion->rx, fy=motion->fy+motion->ry;
        motion->fx=fx&127; motion->fy=fy&127;
        uint16_t x=p->t.x+p->dx+(fx>>7), y=p->t.y+p->dy+(fy>>7);
        int16_t half=flight->dz>>1;
        int16_t z=flight->z+(d==steps-1 && steps>1 ? flight->dz-half : half);
        uint8_t s=sector_at(x,y);
        if (s==255 || z<(int16_t)SECT[s].floor*128 ||
            z+128>(int16_t)SECT[s].ceil*128) break;
        p->t.x=x; p->t.y=y; flight->z=z;
        SHOT_BASE[i]=(z>>7)-1;
        uint8_t radius=p->t.kind==31 ? 11 : 6;
        uint16_t victim=TARGET_NONE;
        int16_t floor=(int16_t)SECT[G.support_sector].floor*128;
        if (flight->owner!=TARGET_PLAYER && abs((int16_t)(x-G.x))<radius+16 &&
            abs((int16_t)(y-G.y))<radius+16 && z<=floor+56*16 && z+128>=floor)
            victim=TARGET_PLAYER;
        uint16_t j=0;
        uint8_t cursor=0;
        BODY_LEFT=x-41;
        BODY_TOP=y-41;
        while (victim==TARGET_NONE) {
            Thing *o;
            if (BODY_COUNT==255) {
                if (j>=G.active_count) break;
                o=&THINGS[ACTIVE[j++]];
                if ((uint16_t)(x-o->x+41)>82 || (uint16_t)(y-o->y+41)>82) continue;
            } else {
                cursor=next_near_body(cursor);
                if (!cursor) break;
                o=BODIES[(cursor-2u)>>1];
            }
            uint16_t id=o-THINGS;
            if (id==flight->owner || !(o->kind<6 || o->kind==20)) continue;
            uint8_t r=solid_radius(o);
            if (!r || abs((int16_t)(x-o->x))>=radius+r || abs((int16_t)(y-o->y))>=radius+r) continue;
            uint8_t sector=sector_at(o->x,o->y);
            if (sector==255) continue;
            floor=(int16_t)SECT[sector].floor*128;
            if (z+128>=floor && z<=floor+16*(o->kind==20 ? 42 : o->kind==4 ? 64 : 56)) victim=id;
        }
        if (victim==TARGET_NONE) continue;
        if (victim!=TARGET_PLAYER && flight->owner<G.level.objects &&
            THINGS[victim].kind==THINGS[flight->owner].kind) break;
        uint8_t power=(1+(doom_random()&7))*(p->t.kind==31 ? 20 : p->t.kind==30 ? 8 : 3);
        if (victim==TARGET_PLAYER) damage(power);
        else if (THINGS[victim].kind==20) hit_barrel_from(&THINGS[victim],power,flight->owner);
        else monster_hit_from(&THINGS[victim],power,flight->owner);
        SVBK_REG=4;
        break;
    }
    if (d < steps) {
        if (p->t.kind == 31) {
            point_sound(0x4000+i,SFX_BAREXP,p->t.x,p->t.y);
            splash(p->t.x, p->t.y, flight->z>>7,1,flight->owner);
            if (G.mode != PLAY) return;
        } else point_sound(0x4000+i,SFX_FIRXPL,p->t.x,p->t.y);
        LIVE_SHOTS |= 128;
        p->t.kind = 32;
        p->t.state = 10;
    }
}

void tick_doom_missiles(uint8_t elapsed) BANKED {
    uint8_t list[MAX_SHOTS],count=0;
    SVBK_REG=4; collect_bodies();
    for (uint8_t i=0;i<MAX_SHOTS;++i) {
        Shot *p=shot_at(i);
        if (p->t.state && p->t.kind<FOG_FIRST) list[count++]=i;
    }
    while (elapsed-- && count && G.mode==PLAY) {
        uint8_t kept=0;
        for (uint8_t n=0;n<count;++n) {
            uint8_t i=list[n]; Shot *p=shot_at(i);
            if (p->t.kind==32) {
                if (!--p->t.state) { LIVE_SHOTS|=128; continue; }
            } else {
                move_missile(i,2);
                if (G.mode!=PLAY) return;
            }
            list[kept++]=i;
        }
        count=kept;
    }
    /* Blast damage can ignite another barrel and allocate an effect during
       this batch. Include newly allocated slots at the next thinker pass. */
    LIVE_SHOTS&=128;
    for (uint8_t i=0;i<MAX_SHOTS;++i) {
        Shot *p=shot_at(i);
        if (p->t.state && p->t.kind<FOG_FIRST) { LIVE_SHOTS|=1; break; }
    }
}
