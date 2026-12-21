#pragma bank 255
#include "doom.h"
#include "hearing_cache.h"

/* Each 1 KiB ray-address block in SRAM 2 uses its first three pages.
   Blocks four through six reserve their fourth pages for floor movement. */
#define DEST ((int8_t *)0xb300u)
#define NEXT_FLOOR ((uint8_t *)0xb700u)
#define FRACTION ((uint8_t *)0xbb00u)
/* 255 terminates the floor list and is never a valid sector.
   Its spare SRAM2 bytes hold the time to the next height change and
   the ticks owed to the current list. Both are bounded by 32. */
#define FLOOR_WAIT NEXT_FLOOR[255]
#define FLOOR_OWED FRACTION[255]
#define RING_MODEL (*(uint8_t *)0xccf5u) /* Episode One has one donut pair. */
#define FLOOR_HEAD (*(uint8_t *)0xcdc8u)
#define MOVER_TIC (*(uint8_t *)0xcdc9u)
#define DOOR_MODE ((uint8_t *)0xdd00u) /* WRAM 7 */
enum { OPEN_STAY, OPEN_RETURN, CLOSING, CLOSE_THEN_OPEN, WAIT_OPEN=160 };
enum { STONE=1, TURBO, STAIR, HALF_SPEED, DONUT, DONUT_RING, LIFT_DOWN, LIFT_WAIT, LIFT_UP };

void reset_movers(void) BANKED {
    FLOOR_HEAD = G.door_sector = 255;
    MOVER_TIC = 0;
    SVBK_REG = 7;
    memset(DOOR_MODE,0,G.level.sectors);
    SWITCH_RAM(2);
    memset(NEXT_FLOOR,255,G.level.sectors);
    FLOOR_OWED=FLOOR_WAIT=0;
    SWITCH_RAM(0);
}

static void add_door(uint8_t sector, uint8_t mode, uint8_t sound) {
    Sector *s = &SECT[sector];
    SVBK_REG = 6;
    if (!(s->flags & 8)) {
        MOVERS[sector].next_door = G.door_sector;
        G.door_sector = sector;
    }
    SVBK_REG = 7;
    DOOR_MODE[sector] = mode;
    s->flags = (s->flags & ~1) | 8;
    sector_sound(sector,sound);
    SVBK_REG = 6;
}

void start_door(uint8_t sector, uint8_t returns) BANKED {
    Sector *s = &SECT[sector];
    if (s->flags & 8) {
        if (!returns) return;
        SVBK_REG = 7;
        uint8_t mode = DOOR_MODE[sector];
        if (mode == CLOSING) add_door(sector, OPEN_RETURN, SFX_DOROPN);
        else if (mode != CLOSE_THEN_OPEN && mode < WAIT_OPEN)
            add_door(sector, CLOSING, SFX_DORCLS);
    } else {
        Bounds b; sector_limits(sector,&b);
        s->open_ceil=b.ceil-1; /* Four map units below the neighbor, rounded down to the render grid. */
        if (s->ceil != s->open_ceil) add_door(sector,returns ? OPEN_RETURN : OPEN_STAY,SFX_DOROPN);
    }
}

static void doors(uint8_t elapsed, uint8_t steps) {
    uint8_t *link = &G.door_sector;
    while (*link != 255) {
        uint8_t i = *link;
        Sector *s = &SECT[i];
        SVBK_REG = 7;
        uint8_t mode = DOOR_MODE[i], done = 0;
        /* Draw intermediate door positions at the command rate. The
           collision ceiling still moves on the original four-tic grid. */
        if (geometry_only && mode < 4 && !G.redraw) G.redraw=2;
        if (mode >= WAIT_OPEN) {
            if ((G.seconds & 63) == mode-WAIT_OPEN) add_door(i,OPEN_STAY,SFX_DOROPN);
        } else if (mode >= 4) {
            if (mode-3 <= elapsed) add_door(i,CLOSING,SFX_DORCLS);
            else DOOR_MODE[i] -= elapsed;
        } else if (steps) {
            int8_t was = s->ceil;
            if (mode == CLOSING || mode == CLOSE_THEN_OPEN) {
                int16_t z = (int16_t)was - steps;
                if (G.zone == i && (z-s->floor)*8 < 56) {
                    add_door(i,OPEN_RETURN,SFX_DOROPN);
                } else {
                    s->ceil = z <= s->floor ? s->floor : (int8_t)z;
                    if (s->ceil == s->floor) {
                        s->flags |= 1;
                        if (mode == CLOSE_THEN_OPEN) DOOR_MODE[i] = WAIT_OPEN+((G.seconds+30)&63);
                        else done = 1;
                    }
                }
            } else {
                int16_t z = (int16_t)was + steps;
                s->ceil = z >= s->open_ceil ? s->open_ceil : (int8_t)z;
                if (s->ceil == s->open_ceil) {
                    if (mode == OPEN_RETURN) DOOR_MODE[i] = 3+150;
                    else done = 1;
                }
            }
            if (done) s->flags &= ~8;
            if (s->ceil != was) {
                PRESSURE=0;
                invalidate_hearing();
                SVBK_REG = 6;
                refresh_door(i);
                if (!G.redraw) G.redraw = 2;
            }
        }
        SVBK_REG = 6;
        if (done) *link = MOVERS[i].next_door;
        else link = &MOVERS[i].next_door;
    }
}

static void change_floor(uint8_t sector,uint8_t model) {
    Sector *s=&SECT[sector], *ref=&SECT[model];
    s->palette=ref->palette;
    s->flags=(s->flags & 0xcb) | (ref->flags & 0x30);
    DISABLED_SPECIALS[sector>>3] |= 1u<<(sector&7);
    refresh_door(sector);
    SVBK_REG=6;
}
static void move_floor(uint8_t i, int8_t dest, uint8_t type) {
    Mover *m = &MOVERS[i];
    if (m->platform || (SECT[i].floor == dest && type != LIFT_DOWN && type != DONUT_RING)) return;
    m->platform = type;
    SWITCH_RAM(2);
    /* Flush only pre-existing members before admitting a new one.
       No waiting lifts, height changes or sounds can be deferred. */
    uint8_t owed=FLOOR_OWED;
    if (owed) {
        for (uint8_t j=FLOOR_HEAD;j!=255;j=NEXT_FLOOR[j]) FRACTION[j]+=owed;
    }
    FLOOR_OWED=FLOOR_WAIT=0;
    DEST[i] = dest;
    NEXT_FLOOR[i] = FLOOR_HEAD;
    FLOOR_HEAD = i;
    FRACTION[i] = 0;
    SWITCH_RAM(0);
    if (type == LIFT_DOWN) sector_sound(i,SFX_PSTART);
    else if (type == HALF_SPEED) sector_sound(i,SFX_STNMOV);
}

static void floors(uint8_t elapsed, uint8_t stone_pulse) {
    uint8_t previous = 255, i = FLOOR_HEAD, earliest=32;
    SWITCH_RAM(2);
    if (!stone_pulse && elapsed<FLOOR_WAIT) {
        FLOOR_WAIT-=elapsed;
        FLOOR_OWED+=elapsed;
        SWITCH_RAM(0);
        return;
    }
    uint16_t delta=(uint16_t)FLOOR_OWED+elapsed;
    FLOOR_OWED=0;
    SWITCH_RAM(0);
    while (i != 255) {
        uint8_t sound=0;
        SVBK_REG = 6;
        Mover *m = &MOVERS[i];
        uint8_t type = m->platform;
        SWITCH_RAM(2);
        uint8_t next = NEXT_FLOOR[i], *phase = FRACTION+i;
        int8_t dest = DEST[i], was = SECT[i].floor;
        if (type == LIFT_WAIT) {
            earliest=1; /* Lift delays count down, unlike height phases. */
            if (*phase > elapsed) *phase -= elapsed;
            else {
                m->platform = LIFT_UP;
                DEST[i] = m->original;
                *phase = 0;
                sound = SFX_PSTART;
            }
        } else {
            uint8_t period = type == STAIR ? 32 : (type == HALF_SPEED || type == DONUT || type == DONUT_RING) ? 16 :
                             type == STONE ? 8 : 2;
            uint16_t phase_total = (uint16_t)*phase+delta;
            /* The normal advance cannot cross two steps. Keep full
               elapsed-time semantics for batched callers. */
            uint8_t steps=0;
            if (phase_total>=period) {
                phase_total-=period;
                steps=1;
                if (phase_total>=period) {
                    steps+=phase_total/period;
                    phase_total%=period;
                }
            }
            *phase=(uint8_t)phase_total;
            uint8_t wait=period-*phase;
            if (wait<earliest) earliest=wait;
            if (!steps && was!=dest && (!stone_pulse || type>DONUT_RING)) {
                SWITCH_RAM(0);
                previous=i;
                i=next;
                continue;
            }
            /* Publish each eight-unit crossing on its original Doom tic.
               Arriving earlier would also stop the sound or reverse a lift early. */
            if (stone_pulse && type <= DONUT_RING && !sound) sound = SFX_STNMOV;
            int16_t z = was < dest ? (int16_t)was+steps : (int16_t)was-steps;
            SECT[i].floor = (was <= dest && z >= dest) || (was >= dest && z <= dest) ? dest : (int8_t)z;
            if (SECT[i].floor == dest) {
                sound = SFX_PSTOP;
                if (type == LIFT_DOWN) { m->platform = LIFT_WAIT; *phase = 105; earliest=1; }
                else m->platform = 0;
            }
        }
        if (!m->platform) {
            if (previous == 255) FLOOR_HEAD = next;
            else NEXT_FLOOR[previous] = next;
        } else previous = i;
        SWITCH_RAM(0);
        if (type == DONUT_RING && !m->platform) change_floor(i,RING_MODEL);
        if (SECT[i].floor != was) {
            PRESSURE=0;
            invalidate_hearing();
            if (SECT[i].ceil > SECT[i].floor) SECT[i].flags &= ~1;
            refresh_door(i);
            G.redraw = 2;
        }
        if (sound) sector_sound(i,sound);
        i = next;
    }
    SWITCH_RAM(2);
    FLOOR_WAIT=earliest;
    SWITCH_RAM(0);
}

void advance_movers(uint8_t elapsed) BANKED {
    uint8_t now = MOVER_TIC;
    MOVER_TIC += elapsed;
    if (G.door_sector != 255) doors(elapsed,((uint16_t)(now&3)+elapsed)>>2);
    if (FLOOR_HEAD != 255) floors(elapsed,(uint16_t)(now&7)+elapsed>=8);
}

void operate(Action *a) BANKED {
    for (uint8_t i = 0; i < G.level.sectors; ++i) {
        uint8_t sound=0;
        SVBK_REG = 6;
        Mover *m = &MOVERS[i];
        Sector *s = &SECT[i];
        if ((a->type == 7 || a->type == 8) && m->stair_tag == a->tag) {
            move_floor(i,m->stair,STAIR);
            continue;
        }
        if (s->tag != a->tag) continue;
        Bounds b;
        if (!(s->flags&8) && !m->platform) sector_limits(i,&b); else continue;
        switch (a->type) {
        case 2: case 4: case 46: case 63: case 86: case 90: case 103:
            if (!(s->flags&8)) start_door(i,a->type==4 || a->type==63 || a->type==90);
            break;
        case 16: case 76:
            if (!(s->flags&8) && s->ceil>s->floor) {
                s->open_ceil=s->ceil;
                add_door(i,CLOSE_THEN_OPEN,SFX_DORCLS);
            }
            break;
        case 18: move_floor(i,b.next,STONE); break;
        case 20: case 22:
            change_floor(i,a->front);
            move_floor(i,b.next,HALF_SPEED); break;
        case 5: case 91: move_floor(i,b.ceil<s->ceil?b.ceil:s->ceil,STONE); break;
        case 9: {
            uint8_t outer, ring=donut_ring(i,&outer);
            if (ring!=255) {
                move_floor(i,SECT[outer].floor,DONUT);
                RING_MODEL=outer;
                move_floor(ring,SECT[outer].floor,DONUT_RING);
            }
            break;
        }
        case 23: case 82: move_floor(i,b.low,STONE); break;
        case 36: case 70: case 98: move_floor(i,b.high==s->floor ? b.high : b.high+1,TURBO); break;
        case 62: case 88:
            m->original=s->floor;
            move_floor(i,b.low,LIFT_DOWN); break;
        case 35:
            s->light_ramp &= 0xfcu;
            refresh_door(i);
            break;
        }
    }
    G.redraw = 2;
}
