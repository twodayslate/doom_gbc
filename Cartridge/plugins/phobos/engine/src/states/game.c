#pragma bank 255
#define DOOM_USE_SHOT_HELPER
#include "doom.h"
#include "sin128.inc"
#include "actor_scale_x.inc"

#include "flat_margin.inc"
#include "sector_lookup.h"
#include "sight_step.h"
#include "combat_maps.h"
static const uint8_t hp_for[] = {20, 30, 60, 150, 235, 30};
static uint16_t mag(int16_t n) { return n < 0 ? -n : n; }
static uint8_t add_limit(uint8_t n, uint8_t add, uint8_t max) { return n > max - add ? max : n + add; }
#include "camera_actor.h"
uint8_t pickup(uint8_t kind, uint8_t variant) BANKED {
    uint8_t weapon = 0;
    switch (kind) {
    case 6:
        if (!give_ammo(0,variant == 2 ? 5 : variant ? 50 : 10)) return 0;
        break;
    case 7:
        if (!give_ammo(1,variant ? 20 : 4)) return 0;
        break;
    case 8:
        if (G.hp >= 100) return 0;
        G.hp = add_limit(G.hp, 25, 100);
        break;
    case 9:
        if (G.armor >= (variant ? 200 : 100)) return 0;
        G.armor = variant ? 200 : 100;
        BLUE_ARMOR = !!variant;
        break;
    case 10:
    case 11:
    case 12:
        G.keys |= 1 << (kind - 10);
        break;
    case 13:
        if (!give_ammo(1,variant == 2 ? 4 : 8) && (G.owned & 4)) return 0;
        weapon = 2;
        break;
    case 14:
        if (!give_ammo(0,20) && (G.owned & 8)) return 0;
        weapon = 3;
        break;
    case 15:
        if (!give_ammo(2,2) && (G.owned & 16)) return 0;
        weapon = 4;
        break;
    case 16:
        if (G.owned & 32) return 0;
        weapon = 5;
        break;
    case 17:
        if (!give_ammo(2,variant ? 5 : 1)) return 0;
        break;
    case 18:
        G.hp = add_limit(G.hp, 1, 200);
        break;
    case 19:
        G.armor = add_limit(G.armor, 1, 200);
        break;
    case 22:
        if (G.hp >= 100) return 0;
        G.hp = add_limit(G.hp, 10, 100);
        break;
    case 24:
        G.hp = add_limit(G.hp, 100, 200);
        break;
    case 25:
        G.sector_time = 60u * 35u;
        break;
    case 34:
        BACKPACK = 1;
        give_ammo(0,10); give_ammo(1,4); give_ammo(2,1);
        break;
    case 35: PARTIAL_INVIS = 60u*35u; break;
    case 36:
        if (COMPUTER_MAP) return 0;
        COMPUTER_MAP = 1;
        break;
    case 37: LIGHT_GOGGLES = 120u*35u; G.redraw = 2; break;
    default:
        return 0;
    }
    if (weapon && !(G.owned & (1 << weapon))) {
        G.owned |= 1 << weapon;
        WEAPON.pending = weapon;
    }
    if (kind == 18 || kind == 19 || kind == 24 || kind >= 35) ++G.items;
    play_sound(weapon ? SFX_WPNUP : kind == 24 || kind == 25 || kind >= 35 ? SFX_GETPOW : SFX_ITEMUP);
    return 1;
}
static uint8_t try_walk(uint16_t x,uint16_t y) {
    uint8_t zone=step_sector(x,y);
    if (zone==255) return 0;
    G.x=x; G.y=y; G.zone=zone; G.support_sector=G.trial_support;
    return 1;
}
static void move(int8_t dx,int8_t dy) {
    if (G.zone==255) return;
    if (!try_walk(G.x+dx,G.y+dy)) {
        /* Slide along the free axis and retain its momentum. A partial
           step brings the player's 16-unit footprint up to the wall. */
        if (CACHED_VIEW(view_mode)) {
            /* A rejected component loses its momentum in walk_tics.
               The next input starts with a single-unit step. Avoid retrying
               the same blocked move at every smaller speed in this tic. */
            if (dx && dy && !try_walk(G.x+dx,G.y)) try_walk(G.x,G.y+dy);
        } else {
            if (!dy) dx/=2;
            else if (!dx) dy/=2;
            while (dx && !try_walk(G.x+dx,G.y)) dx/=2;
            while (dy && !try_walk(G.x,G.y+dy)) dy/=2;
        }
    }
    if ((uint16_t)((G.x >> 4) - G.cache_anchor_x + 12) >= 24 ||
        (uint16_t)((G.y >> 4) - G.cache_anchor_y + 12) >= 24) {
        fill_cache();
        G.zone = original_sector(G.x,G.y);
    }
}
uint8_t actor_sight(uint16_t ax, uint16_t ay, uint16_t bx, uint16_t by) BANKED {
    int16_t dx = bx - ax, dy = by - ay;
    uint16_t len = mag(dx) > mag(dy) ? mag(dx) : mag(dy);
    uint8_t source=sector_at(ax,ay),target=sector_at(bx,by);
    if (source==255 || target==255) return 0;
    /* The endpoints are both in the interior of the same physical
       window. A monotone ray cannot leave it and re-enter. */
    uint8_t decision=SIGHT_MAP(source,target);
    if (decision!=COMBAT_EXACT) return decision==COMBAT_CLEAR;
    uint8_t n=(len>>4)+1,previous=source;
    int16_t eye=(int16_t)SECT[source].floor*8+42;
    int16_t low=(int16_t)SECT[target].floor*8-eye,high=low+56;
    sight_axis(&TRACE.x,ax,dx,n);
    sight_axis(&TRACE.y,ay,dy,n);
    TRACE.index=0;
    TRACE.count=n;
    for (;;) {
        uint8_t next=next_sector(previous);
        if (next==254) break;
        uint8_t i=TRACE.index;
        if (next==255) return 0;
        const Sector *a=&SECT[previous],*b=&SECT[next];
        int8_t floor=a->floor>b->floor ? a->floor : b->floor;
        int8_t ceiling=a->ceil<b->ceil ? a->ceil : b->ceil;
        if (floor>=ceiling) return 0;
        if (a->floor!=b->floor) {
            int16_t rise=((int32_t)floor*8-eye)*n/i;
            if (rise>low) low=rise;
        }
        if (a->ceil!=b->ceil) {
            int16_t rise=((int32_t)ceiling*8-eye)*n/i;
            if (rise<high) high=rise;
        }
        if (low>=high) return 0;
        previous=next;
    }
    return 1;
}
uint8_t clear_to_action(int16_t x, int16_t y) BANKED {
    uint8_t s = sector_at(x,y);
    return s != 255 && !(((uint8_t *)0xb400)[s] & 4) && actor_sight(G.x,G.y,x,y);
}
/* The 35 Hz thinker integrates thrust and then applies 0xe800 friction.
   Carry sub-unit position across tics, including after the D-pad is released. */
typedef struct { int16_t vx,vy; uint16_t fx,fy; } Motion;
#define MOTION (*(Motion *)0xcd30u)
/* Three bytes after the turn accumulator and the AI timer, before
   the wave buffers. Retry sustained pressure against a blocked axis
   every fourth tic. Direction changes and moving geometry cancel it. */
#define PRESSURE_KEYS (*(uint8_t *)0xcd3eu)
#define PRESSURE_YAW (*(uint8_t *)0xcd3fu)
void reset_motion(void) BANKED {
    PRESSURE=0;
    memset(&MOTION,0,sizeof(Motion));
    G.turn_age=G.turn_pending=0;
    *(int8_t *)0xcd3bu=0;
}
/* floor(29*v/32), including negative velocities. Carries from
   the low five bits cost one eight-bit addition per term. */
static int16_t friction(int16_t v) NAKED {
    v;
    __asm
        ld a,e
        and #31
        ld c,a
        add a
        add c
        add #31
        rlca
        rlca
        rlca
        and #3
        ld c,a
        ld b,#0
        ld a,d
        rlca
        rlca
        rlca
        and #7
        bit 7,d
        jr z,49370$
        or #0xf8
49370$:
        push af
        ld l,e
        ld h,d
        add hl,hl
        add hl,hl
        add hl,hl
        ld l,h
        pop af
        ld h,a
        add hl,bc
        ; q + q + q plus ceil(3*(v&31)/32)
        ld a,l
        sub c
        ld c,a
        ld a,h
        sbc #0
        ld b,a
        add hl,bc
        add hl,bc
        ld a,e
        sub l
        ld c,a
        ld a,d
        sbc h
        ld b,a
        ret
    __endasm;
}
static void walk_tics(uint8_t elapsed,uint8_t frozen,uint8_t command) {
    int8_t quarters=*(int8_t *)0xcd3bu;
    while (elapsed--) {
        if (frozen) { --frozen; command=0; }
        uint8_t held=command&(J_LEFT|J_RIGHT|J_B);
        if (held==J_LEFT || held==J_RIGHT) {
            if (G.turn_age<6) ++G.turn_age;
            int8_t amount=G.turn_age<6 ? 5 : 10;
            quarters+=held==J_LEFT ? -amount : amount;
            int8_t whole=quarters/4;
            G.yaw+=whole;
            quarters-=4*whole;
        } else G.turn_age=0;
        uint8_t intent=command & (J_UP|J_DOWN|J_LEFT|J_RIGHT|J_B);
        if (PRESSURE && (intent!=PRESSURE_KEYS || G.yaw!=PRESSURE_YAW ||
            !CACHED_VIEW(view_mode))) PRESSURE=0;
        if (!(command&(J_UP|J_DOWN)) && !(command&J_B) && !MOTION.vx && !MOTION.vy) continue;
        int8_t forward=((command & J_UP)!=0)-((command & J_DOWN)!=0);
        int8_t side=(command & J_B) ? ((command & J_RIGHT)!=0)-((command & J_LEFT)!=0) : 0;
        int8_t cs=sin128[(uint8_t)(G.yaw+64)],sn=sin128[G.yaw];
        /* Direction components are -1, 0 or 1. Form the signed
           numerators before the shift to preserve negative rounding. */
        int16_t ax=0, ay=0;
        if (forward) {
            if (forward<0) { cs=-cs; sn=-sn; }
            ax=(int16_t)cs*25;
            ay=(int16_t)sn*25;
        }
        if (side) {
            if ((forward<0)!=(side<0)) { cs=-cs; sn=-sn; }
            ax-=(int16_t)sn*24;
            ay+=(int16_t)cs*24;
        }
        ax>>=1; ay>>=1;
        if (!ax && !ay && !MOTION.vx && !MOTION.vy) continue;
        if (PRESSURE) {
            if (PRESSURE&1) ax=0;
            if (PRESSURE&2) ay=0;
            PRESSURE=PRESSURE<8 ? 0 : PRESSURE-4;
            if (!ax && !ay && !MOTION.vx && !MOTION.vy) continue;
        }
        MOTION.vx+=ax; MOTION.vy+=ay;
        int16_t x=MOTION.fx+MOTION.vx,y=MOTION.fy+MOTION.vy;
        int8_t dx=x>>10,dy=y>>10;
        uint16_t destx=G.x+dx,desty=G.y+dy;
        if (dx || dy) move(dx,dy);
        if (CACHED_VIEW(view_mode) && (G.x!=destx || G.y!=desty)) {
            PRESSURE_KEYS=intent; PRESSURE_YAW=G.yaw;
            PRESSURE=12 | (G.x!=destx) | ((G.y!=desty)<<1);
        }
        if (G.x!=destx) { MOTION.vx=0; x=0; }
        if (G.y!=desty) { MOTION.vy=0; y=0; }
        MOTION.fx=x&1023; MOTION.fy=y&1023;
        if (!forward && !side && MOTION.vx<64 && MOTION.vx>-64 &&
            MOTION.vy<64 && MOTION.vy>-64) { MOTION.vx=MOTION.vy=0; continue; }
        MOTION.vx=friction(MOTION.vx); MOTION.vy=friction(MOTION.vy);
    }
    *(int8_t *)0xcd3bu=quarters;
}

static int16_t project_x(int16_t lateral, uint16_t z, uint8_t kind) {
    /* Test the final footprint in the renderer. At the coarse cone edge the
       largest supported sprite extends 32 LCD pixels beyond its midpoint. */
    if (view_mode) {
        uint16_t radius = patch_margin[kind] + 2u;
        uint16_t offset = mag(lateral);
        if (offset > z + radius) return -128;
        if (z >= 640) {
            static const uint8_t far_scale[] = {32,31,30,29,29,28,28,27,26,26,25,25,24,24,23,23,23};
            return 80+((lateral*(int16_t)far_scale[(uint8_t)(z>>4)-40])>>8);
        }
        if (offset > z+(z>>1)) {
            if (CACHED_VIEW(view_mode)) return -128;
            return 80 + (int32_t)lateral*80/(int16_t)z;
        }
        return 80 + ((lateral*(int16_t)actor_scale_x[ACTOR_BIN(z)])>>8);
    }
    uint8_t broad=kind==33 || kind==TECH_PILLAR || kind==20;
    if (mag(lateral)>z+(z>>1)+(broad?40:0)) return -128;
    int16_t x;
    if(z>=640 || mag(lateral)>z+(z>>1))
        x=80+(int32_t)lateral*80/(int16_t)z;
    else x=80+((lateral*(int16_t)actor_scale_x[ACTOR_BIN(z)])>>8);
    if ((uint16_t)x<160) return x;
    uint16_t margin=broad ? (uint16_t)(kind==33?2640:kind==20?1040:1520)/z+2 : 20;
    return (x<=-(int16_t)margin || x>=160+(int16_t)margin) ? -128 : x;

}
/* Beyond the six records in fixed RAM retain the displaced IDs in WRAM 7.
   The actor pass visits each thing once, including shots and dropped items. */
#define SPILL_IDS ((uint16_t *)0xda00u)
#define SPILL_COUNT (*(uint16_t *)0xd9fcu)
#define SPILL_X (*(uint16_t *)0xd9f4u)
#define SPILL_Y (*(uint16_t *)0xd9f6u)
#define SPILL_YAW (*(uint8_t *)0xd9f8u)
static uint8_t detect(void) {
    uint16_t i, idx;
    uint8_t s;
    /* The spill projection arrays share SRAM3 with collision records. */
    uint8_t rapid=CACHED_VIEW(view_mode);
    if (!rapid) G.footing_block=65535;
    uint16_t spill = 0;
    int8_t cs = sin128[(uint8_t)(G.yaw + 64)], sn = sin128[G.yaw];
    G.seen_count = 0;
    G.priority_objects = 0;
    SVBK_REG = 4;
    const uint16_t *candidates = ACTIVE;
    uint16_t count = G.active_count;
    if (count) {
        uint16_t filtered = filter_actors();
        /* A short Fast Play list is already projected in the filter's
           bank. A zero count still lets projectiles merge below. */
        if (filtered<=96) {
            count=filtered;
            candidates=(const uint16_t *)0xdc00;
        }
    }
    uint16_t end=count;
    if ((LIVE_SHOTS & 63) || G.fog_count) end+=MAX_SHOTS;
    for (idx = 0; idx < end; ++idx) {
        if (!(idx & 3)) poll_frame();
        Thing *o;
        if (idx < count) {
            i = candidates[idx];
            o = &THINGS[i];
        } else {
            i = idx - count;
            o = &shot_at(i)->t;
            if (!o->state)
                continue;
            i |= 0x8000;
        }
        if (o->kind == 26)
            continue;
        int16_t dx, dy, z, lateral, screen;
        uint16_t len;
        if (o->kind == 255 || (o->kind == 20 && o->state >= 128))
            continue;
        dx = (int16_t)o->x - G.x;
        dy = (int16_t)o->y - G.y;
        {
            uint16_t mx = mag(dx), my = mag(dy);
            len = mx > my ? mx : my;
        }
        if (rapid && o->kind<6 && !o->state && len>224) continue;
        if (rapid && o->kind>=6 && !(i&0x8000) && (o->kind<10 || o->kind>12) &&
            len>(o->kind==20 ? 352u : 176u)) continue;
        if (len > ((view_mode || o->kind == 20) ? 900u : 640u)) continue;
        z = rotated(dx, cs, dy, sn);
        if (z < 9 || z > ((view_mode || o->kind == 20) ? 900 : 620)) continue;
        if (rapid && G.seen_count==6 && z>(int16_t)G.seen[5].depth) continue;
        lateral = rotated(dy, cs, -dx, sn);
        screen = project_x(lateral, z, o->kind);
        if (screen == -128 || (rapid && (uint16_t)(screen+32)>=224u))
            continue;
        if (PRIORITY_OBJECT(o->kind, i) && G.priority_objects != 255) ++G.priority_objects;
        if (!rapid && G.seen_count == 6) {
            uint8_t farther = z > (int16_t)G.seen[5].depth;
            if (spill < SPILL_CACHE_CAPACITY)
                save_spill_projection(spill, farther ? z : G.seen[5].depth,
                                      farther ? screen : G.seen[5].screen);
            SVBK_REG = 7;
            SPILL_IDS[spill++] = farther ? i : G.seen[5].id;
            SVBK_REG = 4;
            if (farther) continue;
        }
        Seen *v = reserve_seen(z);
        if (!v) continue;
        v->id = i;
        v->depth = z;
        v->screen = screen;
        v->kind = o->kind;
        v->pose = o->kind < 6 ? actor_pose(i,o->state) : 0;
        if (i & 0x8000) v->floor = SHOT_BASE[i & 15];
        else {
            s = sector_at(o->x, o->y);
            v->floor = SECT[s == 255 ? G.zone : s].floor;
        }
    }
    SVBK_REG = 7;
    SPILL_COUNT = spill;
    SPILL_X = G.x; SPILL_Y = G.y; SPILL_YAW = G.yaw;
    SVBK_REG = 4;
    return spill != 0;
}
static uint8_t project_spill(SpriteCursor *cursor) {
    int8_t cs = sin128[(uint8_t)(G.yaw+64)], sn = sin128[G.yaw];
    SVBK_REG = 7;
    uint16_t count = SPILL_COUNT, last = count;
    uint8_t cache = count <= SPILL_CACHE_CAPACITY;
    if (cache && cursor->offset) return read_spill_batch(cursor);
    uint8_t same_view = cache && SPILL_X == G.x && SPILL_Y == G.y && SPILL_YAW == G.yaw;
    if (cursor->depth)
        while (last && SPILL_IDS[last-1] != cursor->last_id) --last;
    G.seen_count = 0;
    uint8_t more = 0, cached = 0;
    for (uint16_t j=0; j<count; ++j) {
        SVBK_REG = 7;
        uint16_t id = SPILL_IDS[j];
        SVBK_REG = 4;
        Thing *o = id & 0x8000 ? &shot_at(id & 15)->t : &THINGS[id];
        if (o->kind == 255 || ((id & 0x8000) && !o->state)) continue;
        int16_t z, x;
        if (same_view) {
            SWITCH_RAM(2);
            z = ((uint16_t *)0xab00u)[j];
            x = ((int16_t *)0xaf00u)[j];
            SWITCH_RAM(0);
        } else {
            int16_t dx = (int16_t)o->x-G.x, dy = (int16_t)o->y-G.y;
            z = rotated(dx, cs, dy, sn);
            /* Ties enter reserve_seen in reverse traversal order. */
            if (z < 9 || z > ((view_mode || o->kind == 20) ? 900 : 620) || z < cursor->depth ||
                (z == cursor->depth && j + 1 >= last)) continue;
            x = project_x(rotated(dy, cs, -dx, sn), z, o->kind);
        }
        if (x == -128) continue;
        if (G.seen_count == 6) more = 1;
        Seen local;
        Seen *v = cache ? &local : reserve_seen(z);
        if (!v) continue;
        v->id = id; v->depth = z; v->screen = x; v->kind = o->kind;
        v->pose = o->kind < 6 ? actor_pose(id,o->state) : 0;
        if (id & 0x8000) v->floor = SHOT_BASE[id & 15];
        else {
            uint8_t s = sector_at(o->x, o->y);
            v->floor = SECT[s == 255 ? G.zone : s].floor;
        }
        if (cache) {
            SWITCH_RAM(3);
            SPILL_CACHE[cached++] = local;
            SWITCH_RAM(0);
        }
    }
    SVBK_REG = 4;
    if (cache) {
        cursor->length = cached;
        sort_spill(cached);
        return read_spill_batch(cursor);
    }
    return more;
}
/* Rendering and aiming both consult the overflow only if their initial
   six candidates do not fill the available slots or yield a target. */
uint8_t next_sprite_batch(SpriteCursor *cursor) BANKED {
    if (G.seen_count != 6) return 0;
    uint8_t bank = SVBK_REG;
    SVBK_REG = 5;
    if (!cursor->active) {
        if (!SPRITE_OVERFLOW) { SVBK_REG = bank; return 0; }
        memcpy((void *)0xdb80, G.seen, sizeof(G.seen));
        cursor->depth = 0;
        cursor->offset = 0;
        cursor->active = 1;
    } else {
        if (!cursor->more) { SVBK_REG = bank; return 0; }
        cursor->depth = G.seen[5].depth;
        cursor->last_id = G.seen[5].id;
    }
    cursor->more = project_spill(cursor);
    SVBK_REG = bank;
    return G.seen_count != 0;
}
void restore_sprite_batch(void) BANKED {
    uint8_t bank = SVBK_REG;
    SVBK_REG = 5;
    memcpy(G.seen, (void *)0xdb80, sizeof(G.seen));
    G.seen_count = 6;
    SVBK_REG = bank;
}
/* Between actor ticks, reproject the known objects at the current camera
   position. Their poses and world coordinates advance on the next actor tick. */
static void reproject(void) {
    uint8_t i;
    int8_t cs = sin128[(uint8_t)(G.yaw + 64)], sn = sin128[G.yaw];
    SVBK_REG = 4;
    for (i = 0; i < G.seen_count; ++i) {
        Seen *v = &G.seen[i];
        Thing *o = v->id & 0x8000 ? &shot_at(v->id & 15)->t : &THINGS[v->id];
        int16_t dx = (int16_t)o->x - G.x, dy = (int16_t)o->y - G.y;
        int16_t z = rotated(dx, cs, dy, sn), lat;
        if (z < 9 || z > ((view_mode || o->kind == 20) ? 900 : 620) || o->kind == 255) {
            v->screen = -128;
            continue;
        }
        lat = rotated(dy, cs, -dx, sn);
        v->depth = z;
        v->screen = project_x(lat, z, o->kind);
        if (i && z < G.seen[i-1].depth) {
            /* Turning can reverse two depths between simulation ticks.
               OAM priority and hitscan both use this nearest-first list. */
            Seen moved = *v;
            do { *v = v[-1]; --v; } while (v != G.seen && z < v[-1].depth);
            *v = moved;
        }
    }
}
static void finish(uint8_t secret) {
    G.choice = secret ? 8 : (G.mission == 8 ? 3 : G.mission + 1);
    G.mode = G.mission == 7 ? ENDING : INTER;
    game_panel();
    if (G.mode == INTER) start_tally();
}
static void use(uint8_t press) {
    uint8_t line = G.near_actions ? aimed_action(0,64) : 255;
    if (line == 255) {
        if (press && blocked_use()) play_sound(SFX_NOWAY);
        return;
    }
    Action action = TRIGGERS[line];
    uint8_t type = action.type;
    if (type == 1 || (type >= 26 && type <= 34)) {
        if (action.back == 255) return;
        Sector *door = &SECT[action.back];
        if (door->ceil >= door->open_ceil && !(door->flags & 8)) return;
        uint8_t key = type == 26 || type == 32 ? 1 : type == 27 || type == 34 ? 2 :
                      type == 28 || type == 33 ? 4 : 0;
        uint8_t locked = key && !(key & G.keys);
        G.prompt = locked ? PROMPT_LOCK : PROMPT_OPEN;
        if (press) {
            if (locked) play_sound(SFX_OOF);
            else start_door(action.back, type < 31);
        }
        return;
    }
    if (type == 11 || type == 51) {
        G.prompt = PROMPT_EXIT;
        if (press) {
            G.used_switches[line >> 3] |= 1u << (line & 7);
            G.exit_secret = type == 51;
            G.exit_delay = 8;
            G.prompt = PROMPT_NONE;
            G.redraw = 2;
            /* Vanilla clears a one-shot line before selecting the switch sound. */
            play_sound(SFX_SWTCHN);
        }
        return;
    }
    if (G.used_switches[line>>3] & (1u<<(line&7))) return;
    G.prompt = PROMPT_USE;
    if (press) {
        press_switch(line,type);
        operate(&action);
        if (line_has_switch(line)) play_sound(SFX_SWTCHN);
    }
}

static void walk_triggers(int16_t old_x, int16_t old_y) {
    if (!G.walk_actions || (old_x == G.x && old_y == G.y)) return;
    for (uint8_t j=0; j<G.walk_actions; ++j) {
        SVBK_REG = 7;
        uint8_t i=WALK_ACTIONS[j], bit=1u<<(i&7);
        if ((G.used_switches[i>>3] & bit) || !crossed_action(i,old_x,old_y)) continue;
        Action action = TRIGGERS[i];
        if (action.type < 72) G.used_switches[i>>3] |= bit;
        if (action.type == 52 || action.type == 124) {
            finish(action.type == 124);
            return;
        }
        if (action.type == 97 || action.type == 39) {
            teleport_player(action.tag);
            return;
        } else operate(&action);
    }
}
void fire_weapon(void) BANKED {
    uint8_t w = G.weapon, a = w == 2 ? 1 : w == 4 ? 2 : 0;
    if (w != 0 && w != 5) {
        if (!a && BULLET_RESERVE) --BULLET_RESERVE;
        else --G.ammo[a];
    }
    if (w == 1 || w == 3) play_sound(SFX_PISTOL);
    else if (w == 2) play_sound(SFX_SHOTGN);
    else if (w == 4) play_sound(SFX_RLAUNC);
    SVBK_REG = 4;
    alert_monsters();
    if (w == 4) {
        uint8_t yaw; int16_t dz;
        rocket_aim(&yaw,&dz);
        launch_missile(31,TARGET_PLAYER,yaw,dz);
        return;
    }
    player_hitscan(w,WEAPON_REFIRE);
}
/* WRAM4, after the six nearby_objects query bytes and before ACTIVE.
   Keep the current list (including drops and collected items) intact while
   Geometry Only excludes it from rendering, collision and simulation. */
#define PARKED_OBJECTS (*(uint16_t *)0xd8f6u)
#define MAP_ENTRY_VIEW (*(uint8_t *)0xd8fcu)
static void apply_view(uint8_t starting_level) {
    SVBK_REG = 4;
    uint8_t previous = geometry_only;
    geometry_only = view_mode == VIEW_GEOMETRY;
    if (geometry_only) {
        PARKED_OBJECTS = G.level.objects;
        G.level.objects = 0;
    } else if (!starting_level && previous) {
        G.level.objects = PARKED_OBJECTS;
    }
    G.footing_block = 65535;
    fill_cache();
}

static void show_level(void) {
    SVBK_REG = 4;
    uint8_t overflow = detect();
    SVBK_REG = 5;
    SPRITE_OVERFLOW = overflow;
    video_game();
}

static void cycle_view(void) {
    if (view_mode == VIEW_DITHERED_COLOR) view_mode = VIEW_GEOMETRY;
    else if (view_mode == VIEW_GEOMETRY) view_mode = VIEW_FAST;
    else if (view_mode == VIEW_FAST) view_mode = VIEW_SHARED;
    else if (view_mode == VIEW_SHARED) view_mode = VIEW_PROJECTED;
    else if (view_mode == VIEW_PROJECTED) view_mode = VIEW_TEXTURED;
    else if (view_mode == VIEW_TEXTURED) view_mode = VIEW_DITHERED;
    else view_mode = VIEW_DITHERED_COLOR;
    map_view_label();
}

void start_level(uint8_t n, uint8_t fresh) BANKED {
    uint16_t i;
    audio_reset_level();
    reset_combat_clock();
    G.mission = n;
    G.door_sector = 255;
    G.struck_ticks = 0;
    G.prompt = PROMPT_NONE;
    G.actor_phase = 2; G.actor_ticks = 0; G.attacking_groups = 0;
    G.button_count=0;
    memset(G.used_switches, 0, sizeof(G.used_switches));
    G.exit_delay = 0;
    load_level_data(n);
    load_pickups();
    load_interactions();
    PARTIAL_INVIS = LIGHT_GOGGLES = COMPUTER_MAP = 0;
    reset_movers();
    G.x = G.level.startx;
    G.y = G.level.starty;
    G.yaw = G.level.angle;
    if (fresh) {
        G.hp = 100;
        BULLET_RESERVE = BACKPACK = BLUE_ARMOR = G.armor = 0;
        G.weapon = 1;
        G.owned = 3;
        G.ammo[0] = 50;
        G.ammo[1] = G.ammo[2] = 0;
    }
    /* The initial raise depends on the selected weapon's visible height. */
    weapon_reset();
    G.keys = G.ticks = G.kills = G.monsters = G.items = G.firing = G.delay = G.songpos = G.bosses =
        G.walk = 0;
    G.seconds = G.time_frac = G.music_delay = G.sector_time = 0;
    SVBK_REG = 4;
    for (i=0;i<MAX_SHOTS;++i) shot_at(i)->t.state=0;
    reset_motion();
    reset_monsters();
    for (i = 0; i < G.level.objects; ++i)
        if (THINGS[i].kind < 6) {
            THINGS[i].state = hp_for[THINGS[i].kind];
            ++G.monsters;
            if (THINGS[i].kind == 4) {
                /* 1000 = 3 * 255 + 235. A nonzero low byte always denotes a live actor. */
                SWITCH_RAM(2);
                BARON_PAGES[i>>2] |= 3u << ((i&3)*2);
                SWITCH_RAM(0);
                ++G.bosses;
            }
        }
    G.mode = PLAY;
    apply_view(1);
    update_special_sector();
    /* The camera's ceiling, sky and light belong to its original sector.
       A coarse boundary cell may contain a different adjacent room. */
    G.zone = SPECIAL_SECTOR;
    G.support_sector = SPECIAL_SECTOR;
    G.view_floor = SECT[SPECIAL_SECTOR].floor;
    G.light = 255;
    if (!geometry_only) save_checkpoint();
    show_level();
}
__at (0xc2fe) uint8_t geometry_only;
__at (0xc2ff) uint8_t view_mode;

static uint8_t move_view_floor(uint8_t tics);

void game_tick(uint8_t keys, uint8_t just) BANKED {
    uint8_t frozen=TELEPORT_WAIT;
    uint8_t elapsed = combat_clock();
    if (G.mode == INTER) tick_tally();
    if (G.mode != PLAY) {
        if (G.mode == TITLE) {
            if (just & (J_START | J_A)) {
                if (keys & just & J_B) view_mode = VIEW_GEOMETRY;
                start_level(0, 1);
            }
            else if (just & J_SELECT) {
                play_sound(SFX_SWTCHN);
                G.mode = MENU;
                G.choice = 0;
                game_panel();
            } else if (just & J_B) cycle_view();
        } else if (G.mode == MENU) {
            if (just & (J_LEFT | J_UP)) {
                play_sound(SFX_PSTOP);
                G.choice = (G.choice + 8) % 9;
                game_panel();
            } else if (just & (J_RIGHT | J_DOWN)) {
                play_sound(SFX_PSTOP);
                G.choice = (G.choice + 1) % 9;
                game_panel();
            } else if (just & (J_A | J_START)) {
                if (keys & just & J_B) view_mode = VIEW_GEOMETRY;
                start_level(G.choice, 1);
                play_sound(SFX_PISTOL);
            }
            else if (just & J_SELECT) {
                if (!load_checkpoint())
                    play_sound(SFX_OOF);
            } else if (just & J_B) {
                play_sound(SFX_SWTCHX);
                G.mode = TITLE;
                game_panel();
            }
        } else if (G.mode == MAP) {
            if (just & (J_B | J_START)) {
                G.mode = PLAY;
                /* Defer actor and cache changes until the player confirms. */
                SVBK_REG=4;
                uint8_t old_view=MAP_ENTRY_VIEW;
                if (geometry_only != (view_mode == VIEW_GEOMETRY) ||
                    (CACHED_VIEW(old_view) != CACHED_VIEW(view_mode))) {
                    G.prompt = PROMPT_NONE;
                    apply_view(0);
                    show_level();
                } else video_game();
            } else if (just & J_A) cycle_view();
        } else if (G.mode == DEAD || G.mode == INPUT_FAULT) {
            if (just & (J_A | J_START))
                start_level(G.mission, 1);
            else if (just & J_B) {
                G.mode = TITLE;
                game_panel();
            }
        } else if (G.mode == INTER && advance_tally(just)) {
            start_level(G.choice, 0);
            if (just & J_START) play_sound(SFX_SGCOCK);
        }
        else if (G.mode == ENDING && just & (J_A | J_START)) {
            G.mode = TITLE;
            game_panel();
        }
        return;
    }
    if (!elapsed) return;
    ++G.ticks;
    if (++G.time_frac == 35) { G.time_frac=0; ++G.seconds; }
    if (G.exit_delay) {
        if (!--G.exit_delay) finish(G.exit_secret);
        return;
    }
    if (G.struck_ticks) --G.struck_ticks;
    if (++G.actor_phase == 3) {
        G.actor_phase=0; ++G.actor_ticks; COMMAND_VIEW_DIRTY=1;
    }
    if (just & J_START) {
        SVBK_REG=4;
        MAP_ENTRY_VIEW=view_mode;
        G.mode = MAP;
        game_panel();
        return;
    }
    if (G.hurt)
        --G.hurt;
    if (TELEPORT_WAIT) { keys &= ~(J_UP|J_DOWN|J_LEFT|J_RIGHT); G.turn_pending = 0; }
    uint8_t old_yaw=G.yaw, s_before=G.support_sector;
    uint16_t old_x=G.x, old_y=G.y;
    walk_tics(1,frozen,keys);
    uint8_t turn=G.yaw!=old_yaw;
    /* Geometry uses a centered grid regardless of bearing. */
    if (turn && !geometry_only && !view_mode &&
        (uint8_t)(G.yaw-G.cache_yaw-96)<=64) {
        fill_cache();
        G.redraw=2;
    }
    uint8_t moved = old_x!=G.x || old_y!=G.y;
    if (moved) {
        if (G.view_floor - SECT[G.support_sector].floor >= 5 && G.support_sector != s_before &&
            SECT[s_before].floor - SECT[G.support_sector].floor >= 5) play_sound(SFX_OOF);
        ++G.walk;
        walk_triggers(old_x,old_y);
        /* step_sector and teleport_player both commit the original BSP
           sector. Do not traverse the same partitions twice per tic. */
        SPECIAL_SECTOR=G.zone;
    } else
        G.walk = 0;
    if (G.mode != PLAY) return;
    if (move_view_floor(1)) G.redraw=2;
    combat_special_tick();
    if (G.mode != PLAY) return;
    if (just & J_B && !(keys & (J_LEFT | J_RIGHT))) {
        G.prompt = PROMPT_NONE;
        use(1);
    }
    if (G.mode != PLAY)
        return;

    if (!geometry_only) weapon_tick(keys, just);
    if (G.mode != PLAY) return;
    combat_world_tick();
}

/* Projection is a presentation task. Catch-up tics retain movement, trigger,
   weapon and thinker ordering, then derive the visible list once at the final
   camera. No gameplay is called from a partially owned render scratch phase. */
static void update_game_view(uint8_t old_yaw,uint16_t old_x,uint16_t old_y) {
    if (geometry_only || G.mode != PLAY) return;
    uint8_t turn=G.yaw!=old_yaw;
    G.prompt=PROMPT_NONE;
    use(0);
    /* WRAM7 D9FA sits between the spill yaw and count.
       On a stationary camera the shortlist remains valid between
       simulation samples. Newly created or retired shots refresh immediately. */
    SVBK_REG=7;
    if (CACHED_VIEW(view_mode) && !turn && G.x==old_x && G.y==old_y &&
        !LIVE_SHOTS && !G.redraw && !G.fog_count &&
        (uint8_t)(G.actor_ticks-*(uint8_t *)0xd9fau)<2) {
        SVBK_REG=5;
        return;
    }
    if (CACHED_VIEW(view_mode)) *(uint8_t *)0xd9fau=G.actor_ticks;
    if (COMMAND_VIEW_DIRTY || (LIVE_SHOTS&128) ||
        (CACHED_VIEW(view_mode) && (turn || G.x!=old_x || G.y!=old_y))) {
        uint8_t overflow=detect();
        SVBK_REG=5; SPRITE_OVERFLOW=overflow;
        COMMAND_VIEW_DIRTY=0;
    } else {
        SVBK_REG=5;
        if (turn && SPRITE_OVERFLOW) {
            uint8_t overflow=detect();
            SVBK_REG=5; SPRITE_OVERFLOW=overflow;
        } else if (LIVE_SHOTS || turn || old_x!=G.x || old_y!=G.y) reproject();
    }
    LIVE_SHOTS&=63;
}
/* Settle even when the player releases the D-pad halfway up a riser. */
static uint8_t move_view_floor(uint8_t tics) {
    const Sector *sector = &SECT[SPECIAL_SECTOR];
    int8_t floor = sector->floor;
    /* A center can cross a high ledge while the player still stands on it. */
    if (SECT[G.support_sector].floor - floor > 3) floor = SECT[G.support_sector].floor;
    uint8_t changed=0;
    /* Integrate the consumed 35 Hz commands rather than the number of
       rendered pages. Eight halvings settle the complete int8 range. */
    if (tics>8) tics=8;
    while (tics-- && floor!=G.view_floor) {
        int16_t next = ((int16_t)floor + G.view_floor + (floor > G.view_floor)) >> 1;
        /* The eye is 41 units above this base. A lift or a low doorway
           can put an interpolated eye outside the destination sector. */
        int16_t eye = next + 5;
        G.view_floor = eye < floor || eye >= sector->ceil ? floor : (int8_t)next;
        changed=1;
    }
    return changed;
}

void doom_main(void) BANKED {
    uint8_t keys, just;
    IE_REG = 0;
    IF_REG = 0;
    ENABLE_RAM;
    SWITCH_RAM(0);
    memset(&G, 0, sizeof(Game));
    geometry_only = 0;
    /* Start in the interactive renderer. B at the title and A on the
       automap still cycle every presentation, including geometry. */
    view_mode = VIEW_SHARED;
    NR52_REG = 0x80;
    NR50_REG = 0x77;
    NR51_REG = 0xff;
    COMMAND_ENABLED=0;
    COMMAND_WRITE=COMMAND_READ=0;
    COMMAND_OVERFLOW=COMMAND_EDGES=0;
    SIM_TIC=COMMAND_PREVIOUS=COMMAND_LEVEL=COMMAND_VIEW_DIRTY=0;
    audio_init();
    load_assets();
    G.mode = TITLE;
    game_panel();
    G.prev = joypad();
    G.clock_keys = G.prev;
    for (;;) {
        uint8_t prior, angle, elapsed, zone;
        uint16_t xx, yy;
        poll_controls();
        if (G.mode==PLAY && COMMAND_OVERFLOW) {
            COMMAND_ENABLED=0;
            G.mode=INPUT_FAULT;
            game_panel();
            G.prev=joypad(); G.latched=0;
            __critical { WEAPON.trigger_edge=0; }
        }
        prior=G.mode; zone=G.zone; angle=G.yaw; xx=G.x; yy=G.y;
        elapsed=G.clock; G.clock=0;
        if (G.mode==PLAY) {
            uint16_t pending=pending_commands();
            if (!pending && !G.redraw && (CACHED_VIEW(view_mode) || !VIEW_TILTING)) { poll_frame(); continue; }
            keys=COMMAND_LEVEL; just=0;
            WEAPON.flash=0;
            /* Keep the normal path to one snapshot. After a prolonged
               stall let the simulation catch up before paying for another
               full scene. Cap the number of snapshots to avoid starvation. */
            uint8_t drain=pending>=8 && !CACHED_VIEW(view_mode) ? 1 : 0;
            while (pending && G.mode==PLAY) {
                --pending;
                keys=pop_command();
                just=keys&~COMMAND_PREVIOUS;
                COMMAND_PREVIOUS=keys;
                game_tick(keys,just);
                /* Never wait behind a whole batch of commands. */
                if (G.pending_buffer && CACHED_VIEW(view_mode)) finish_frame();
                if (!pending && drain && G.mode==PLAY) {
                    --drain;
                    uint16_t late=pending_commands();
                    if (late>=4) pending=late;
                }
            }
            /* Render policy follows the final consumed command, independently
               of COMMAND_PREVIOUS's per-tic edge history. */
            G.prev=keys;
            if (G.mode==PLAY) update_game_view(angle,xx,yy);
            music_tick(elapsed);
            G.latched=0;
            __critical { WEAPON.trigger_edge=0; }
        } else {
            keys=joypad();
            just=((keys&~G.prev)|G.latched)&15;
            __critical {
                just|=WEAPON.trigger_edge<<4;
                WEAPON.trigger_edge=0;
            }
            G.latched=0; G.prev=keys;
            game_tick(keys,just);
        }
        poll_frame();
        if (G.mode == PLAY && prior == PLAY) {
            uint8_t turn=keys&(J_LEFT|J_RIGHT|J_B);
            uint8_t bank=SVBK_REG;
            SVBK_REG=G.performance_buffer;
            /* The rapid BSP never calls terrain_pitch(), so its scratch
               byte cannot request a redraw on a stationary camera. */
            uint8_t settle=(geometry_only || view_mode) && POST_WIDTH>1 && turn!=J_LEFT && turn!=J_RIGHT;
            SVBK_REG=bank;
            if (settle || xx != G.x || yy != G.y || angle != G.yaw || G.redraw || (!CACHED_VIEW(view_mode) && VIEW_TILTING)) {
                if (geometry_only) {
                    draw_performance();
                    finish_frame();
                    G.pending_buffer=G.performance_buffer;
                    poll_frame();
                    G.redraw = 0;
                    continue;
                }
                if (zone != G.zone || G.redraw) video_light();
                draw_performance();
                finish_frame();
                video_hud();
                video_objects(1);
                /* Allow at most one game tick before publishing an early
                   page. Leave most of the scanout for travel and combat,
                   where a single tick can cost more than a turn. */
                if (!G.redraw && (!CACHED_VIEW(view_mode) ||
                    ((turn==J_LEFT || turn==J_RIGHT) ? LY_REG<88 : LY_REG<64))) {
                    G.pending_buffer = G.performance_buffer;
                    poll_frame();
                } else video_present();
                G.redraw = 0;
            } else {
                if (geometry_only) {
                    /* Leave idle as soon as a 35 Hz command is available. */
                    while (!pending_commands() && !G.latched) poll_frame();
                    continue;
                }
                finish_frame();
                video_hud();
                if(video_objects(0)) video_present();
                else video_commit_objects();
                /* Both presenters just synchronized to VBlank. Waiting a second
                   refresh here delayed the next movement command at rest. */
                poll_controls();
            }
        } else {
            if (prior != G.mode) {
                G.clock_keys = G.prev = joypad();
                WEAPON.trigger_edge = 0;
                if (G.mode!=INPUT_FAULT) reset_command_queue();
                WEAPON.clock=SIM_TIC;
                *(uint8_t *)0xcdc6u=SIM_TIC;
                G.latched = 0;
                G.clock = 0;
                G.turn_pending = G.turn_age = 0;
                G.sampled_turn = G.unclocked_turn = 0;
            }
            frame_wait();
        }
    }
}
