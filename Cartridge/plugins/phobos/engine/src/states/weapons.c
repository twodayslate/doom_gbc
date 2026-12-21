#pragma bank 255
#include "doom.h"
#include "weapon_travel.inc"

/* Doom weapon states advance at 35 Hz. Fire is an entry action: the flash,
   hit, ammo debit and sound belong to the same attack, even after a tap. */
enum { SHOOT=1, REFIRE=2, END=4 };
typedef struct { uint8_t pose, tics, flags; } AttackFrame;
static const AttackFrame fist[] = {
    {1,4,0}, {2,4,SHOOT}, {3,5,0}, {2,4,0}, {1,5,REFIRE|END}
};
static const AttackFrame pistol[] = {
    {0,4,0}, {1,6,SHOOT}, {2,1,0}, {3,3,0}, {4,5,REFIRE|END}
};
static const AttackFrame shotgun[] = {
    {0,3,0}, {1,4,SHOOT}, {2,3,0}, {3,5,0}, {4,5,0}, {5,4,0},
    {4,5,0}, {3,5,0}, {0,3,0}, {0,7,REFIRE|END}
};
static const AttackFrame chaingun[] = {{1,4,SHOOT}, {2,4,SHOOT|END}};
static const AttackFrame launcher[] = {
    {1,3,0}, {2,4,0}, {3,1,0}, {3,3,SHOOT}, {4,4,0}, {5,5,END}
};
static const AttackFrame saw[] = {{1,4,SHOOT}, {2,4,SHOOT|END}};
static const AttackFrame *const attack[] = {fist,pistol,shotgun,chaingun,launcher,saw};
static const uint8_t ammo_type[] = {3,0,1,0,2,3};

enum { NO_WEAPON=255 };
void weapon_reset(void) BANKED {
    __critical { memset(&WEAPON, 0, sizeof(WeaponState)); }
    WEAPON_REFIRE = 0;
    WEAPON.clock = SIM_TIC;
    WEAPON.pending = NO_WEAPON;
    WEAPON.mode = WEAPON_RAISE;
    WEAPON.travel = 16;
    WEAPON.drop = travel_y[G.weapon][16];
    G.firing = G.delay = 0;
}

static uint8_t loaded(uint8_t w) {
    uint8_t ammo = ammo_type[w];
    return ammo == 3 || G.ammo[ammo];
}
static void select_loaded(void) {
    static const uint8_t order[] = {3,2,1,5,4,0};
    for (uint8_t i=0; i<sizeof(order); ++i) {
        uint8_t w = order[i];
        if ((G.owned & (1u << w)) && loaded(w)) {
            WEAPON.pending = w;
            break;
        }
    }
}
static void enter_frame(uint8_t index) {
    const AttackFrame *f = &attack[G.weapon][index];
    WEAPON.index = index;
    G.firing = f->pose;
    G.delay = f->tics;
    if ((f->flags & SHOOT) && loaded(G.weapon)) {
        if (G.weapon == 1 || G.weapon == 2) WEAPON.flash = f->pose;
        fire_weapon();
    }
}
static void begin(void) {
    if (!loaded(G.weapon)) {
        select_loaded();
        return;
    }
    WEAPON.mode = WEAPON_ATTACK;
    WEAPON.attack_down = 1;
    enter_frame(0);
}
static void advance(uint8_t held) {
    if (WEAPON.mode == WEAPON_ATTACK) {
        if (--G.delay) return;
        const AttackFrame *f = &attack[G.weapon][WEAPON.index];
        if (!(f->flags & END)) {
            ++f;
            if ((f->flags & REFIRE) && WEAPON.pending == NO_WEAPON) {
                if (!loaded(G.weapon)) select_loaded();
                else if (held) { WEAPON_REFIRE=1; begin(); return; }
            }
            enter_frame(WEAPON.index+1);
            return;
        }
        /* Chaingun, rocket and saw end in a zero-tic A_ReFire state. */
        if (WEAPON.pending == NO_WEAPON && !(f->flags & REFIRE)) {
            if (!loaded(G.weapon)) select_loaded();
            else if (held) { WEAPON_REFIRE=1; begin(); return; }
        }
        WEAPON.mode = WEAPON_READY;
        G.firing = 0;
    }
    if (WEAPON.mode == WEAPON_READY) {
        if (WEAPON.pending != NO_WEAPON) WEAPON.mode = WEAPON_LOWER;
        else {
            if (held && (G.weapon != 4 || !WEAPON.attack_down)) begin();
            return;
        }
    }
    if (WEAPON.mode == WEAPON_LOWER) {
        if (++WEAPON.travel == 16) {
            G.weapon = WEAPON.pending;
            G.firing = 0;  /* Raise the new weapon in its own ready pose. */
            WEAPON.pending = NO_WEAPON;
            change_saw(G.weapon);
            WEAPON.mode = WEAPON_RAISE;
        }
    } else if (WEAPON.mode == WEAPON_RAISE && !--WEAPON.travel) {
        WEAPON.mode = WEAPON_READY;
    }
    /* The ready poses have different heights. Reach the HUD edge at
       step 16 for each one, leaving the simulation clock unchanged. */
    WEAPON.drop = travel_y[G.weapon][WEAPON.travel];
}
void weapon_tick(uint8_t keys, uint8_t just) BANKED {
    /* Use the same interrupt sample for the trigger level and its edges.
       A separate main-loop P1 read can transiently lose a held chord. */
    /* Camera movement and monster thinkers run outside this weapon update. */
    AIM_BATCH_RANGE=0;
    uint8_t held = !!(keys & J_A);
    if (!held || (just & J_A)) WEAPON_REFIRE = WEAPON.attack_down = 0;
    if (just & J_SELECT) {
        uint8_t w = WEAPON.pending == NO_WEAPON ? G.weapon : WEAPON.pending;
        do { if (++w == 6) w = 0; } while (!(G.owned & (1u << w)));
        WEAPON.pending = w == G.weapon && WEAPON.mode != WEAPON_LOWER ? NO_WEAPON : w;
    }
    uint8_t now = SIM_TIC, ticks = now - WEAPON.clock;
    /* The presentation boundary clears flash once per displayed batch. */
    while (ticks-- && G.mode==PLAY) {
        ++WEAPON.clock;
        advance(held && WEAPON.held);
    }
    if (G.mode!=PLAY) return;
    if (WEAPON.mode == WEAPON_READY && WEAPON.pending == NO_WEAPON) {
        if ((held || (just & J_A)) && (G.weapon != 4 || !WEAPON.attack_down)) begin();
        else if (G.weapon == 5) {
            G.firing = (WEAPON.clock & 4) ? 3 : 0;
            saw_idle();
        }
    }
    WEAPON.held = held;
}
