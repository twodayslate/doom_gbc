#pragma bank 255
#include "doom.h"
#include "thing_solidity.h"
#include "sector_lookup.h"

typedef struct { Rom data; uint16_t root; } SectorTree;
typedef struct { int16_t x, y, dx, dy; uint16_t child[2]; } Partition;
typedef struct { uint8_t mission, tag, sector; uint16_t x,y; uint8_t yaw; } Teleport;
typedef struct { Rom offsets, values; } Neighbors;
typedef struct { uint8_t mission, pillar, ring, outer; } Donut;
#include "interactions.inc"

#define LAST_X (*(uint16_t *)0xccfbu)
#define LAST_Y (*(uint16_t *)0xccfdu)
#define CONTACT_X (*(uint16_t *)0xccf0u)
#define CONTACT_Y (*(uint16_t *)0xccf2u)
#define CONTACT_COUNT (*(uint8_t *)0xccf4u)
#define CONTACT_PTRS ((Thing **)0xbf60u)
#define CONTACT_LIMIT 32
/* Intermission uses this space for its tally after the level has ended.
   A new level invalidates the BSP certificate before its first camera. */
typedef struct { uint16_t x,y,node; } SectorCell;
#define SECTOR_CELL (*(SectorCell *)0xcdf2u)

void show_finale(void) BANKED {
    Rom image=finale;
    video_screen(&image);
}

void load_interactions(void) BANKED {
    uint8_t first = decor_start[G.mission], count = decor_start[G.mission+1]-first;
    SVBK_REG = 4;
    memcpy(THINGS+G.level.objects,decor+first,(uint16_t)count*sizeof(Thing));
    G.level.objects += count;
    memset(DISABLED_SPECIALS,0,32);
    SECTOR_CELL.x=65535u;
    LAST_X = CONTACT_X = 65535u;
    TELEPORT_WAIT = BOSS_WAIT = 0;
    SWITCH_RAM(2);
    memset(BARON_PAGES,0,96);
    SWITCH_RAM(0);
}
uint8_t effect_picture(uint8_t kind,uint8_t size,Rom *image) BANKED {
    uint8_t index = (kind-38)*4+size;
    *image = pictures[index];
    return shapes[index];
}
/* The rendering grid can merge adjacent sectors with identical heights and
   materials. A Doom secret belongs to its original BSP subsector. */
void update_special_sector(void) BANKED {
    LAST_X = G.x; LAST_Y = G.y;
    SPECIAL_SECTOR=original_sector(G.x,G.y);
}
uint8_t original_sector(uint16_t wx,uint16_t wy) BANKED {
    uint16_t left=wx&~127u, top=wy&~127u;
    /* Cache the deepest subtree shared by every point in the 128x128
       cell. If it straddles a divider we must test that divider again,
       but all the ancestors remain valid. Leaves carry bit 15. */
    const SectorTree *tree=&trees[G.mission];
    uint16_t index;
    uint8_t uniform;
    if (SECTOR_CELL.x==left && SECTOR_CELL.y==top) {
        index=SECTOR_CELL.node;
        uniform=0;
    } else {
        index=tree->root;
        uniform=1;
    }
    while (!(index&0x8000u)) {
        Partition p;
        copy_rom(&tree->data,index,&p,sizeof(p));
        int16_t x=wx-p.x, y=p.y-wy;
        uint8_t side;
        uint8_t shared=uniform;
        if (!p.dx) {
            side=x<=0 ? p.dy>0 : p.dy<0;
            if ((uint16_t)(p.x-left)<128) uniform=0;
        } else if (!p.dy) {
            side=y<=0 ? p.dx<0 : p.dx>0;
            if ((uint16_t)(p.y-top)<128) uniform=0;
        } else {
            int32_t cross=(int32_t)y*p.dx-(int32_t)x*p.dy;
            side=cross>=0;
            if (uniform) {
                uint16_t width=(p.dx<0 ? -p.dx : p.dx)+(p.dy<0 ? -p.dy : p.dy);
                /* Moving anywhere inside this cell can change the cross
                   product by at most 127*(abs(dx)+abs(dy)). */
                if ((uint32_t)(cross<0 ? -cross : cross)<=((uint32_t)width<<7)) uniform=0;
            }
        }
        if (shared && !uniform) {
            SECTOR_CELL.x=left; SECTOR_CELL.y=top; SECTOR_CELL.node=index;
        }
        index=p.child[side];
    }
    if (uniform) {
        SECTOR_CELL.x=left; SECTOR_CELL.y=top; SECTOR_CELL.node=index;
    }
    return (uint8_t)index;
}

void teleport_player(uint8_t tag) BANKED {
    for (uint8_t i=0;i<sizeof(destinations)/sizeof(*destinations);++i) {
        const Teleport *d = &destinations[i];
        if (d->mission != G.mission || d->tag != tag) continue;
        spawn_shot(FOG_FIRST,G.x,G.y,0,0);
        world_sound(SFX_TELEPT);
        G.x = d->x; G.y = d->y; G.yaw = d->yaw;
        G.turn_pending = 0;
        reset_motion();
        fill_cache();
        update_special_sector();
        G.zone = SPECIAL_SECTOR;
        G.support_sector = SPECIAL_SECTOR;
        G.view_floor = SECT[SPECIAL_SECTOR].floor;
        G.actor_phase = 0; G.redraw = 2;
        TELEPORT_WAIT = 18;
        SVBK_REG = 4;
        for (uint16_t j=0;j<G.active_count;++j) {
            Thing *o = &THINGS[ACTIVE[j]];
            if (!(o->kind < 6 && o->state) && !(o->kind==20 && o->state<128)) continue;
            uint8_t radius = 16+solid_radius(o);
            if ((uint16_t)(o->x-G.x+radius-1) >= 2u*radius-1 ||
                (uint16_t)(o->y-G.y+radius-1) >= 2u*radius-1) continue;
            if (o->kind == 20) hit_barrel(o,255);
            else monster_hit(o,10000u);
        }
        static const int8_t offset[] = {20,14,0,-14,-20,-14,0,14};
        uint8_t heading = d->yaw >> 5;
        spawn_shot(FOG_FIRST,G.x+offset[heading],G.y+offset[(heading+6)&7],0,0);
        play_sound(SFX_TELEPT);
        *(uint8_t *)0xcdc6u=SIM_TIC;
        return;
    }
}

/* Cache original two-dimensional solid Thing footprints near the player.
   Actors travel at most ten units per AI update. Refresh after their pass
   or when the player leaves the inner box. Crowds fall back to ACTIVE. */
/* ACTIVE is a source-ordered list of 16-bit Thing IDs. D8F0..D8F5
   are the refresh bounds in WRAM4, free until the next recenter.
   CONTACT_PTRS lives in SRAM2. A 33rd match selects the full scan. */
typedef char ContactThingSize[(sizeof(Thing)==6 && CONTACT_LIMIT==32) ? 1 : -1];
static uint8_t collect_contacts(void) NAKED {
    __asm
        ld hl,#0xd900
        ld de,#0xbf60
49300$:
        ld a,(#0xd8f4)
        cp l
        jr nz,49301$
        ld a,(#0xd8f5)
        cp h
        jr z,49305$
49301$:
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        push hl
        ld h,b
        ld l,c
        add hl,hl
        add hl,bc
        add hl,hl
        ld bc,#0xd000
        add hl,bc
        push hl
        .irp axis,0xd8f0,0xd8f2
            ld a,(#axis)
            ld c,a
            ld a,(hl+)
            sub c
            ld b,a
            ld a,(#axis+1)
            ld c,a
            ld a,(hl+)
            sbc c
            jr nz,49304$
            ld a,b
            cp #161
            jr nc,49304$
        .endm
        ld a,(hl)
        inc a
        jr z,49304$
        pop bc
        pop hl
        ld a,e
        cp #0xa0
        jr z,49306$
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        jr 49300$
49304$:
        pop bc
        pop hl
        jr 49300$
49305$:
        ld a,e
        sub #0x60
        srl a
        ret
49306$:
        ld a,#33
        ret
    __endasm;
}

/* The compact cache holds live pointers, never radii or health.
   No item contact can have a side effect outside +/-35. Test for a
   solid or an item before paying for the full pickup path. */
static uint8_t contact_test(uint16_t x, uint16_t y) NAKED {
    x; y;
    __asm
        ld hl,#0xd8f0
        ld a,e
        sub #45
        ld (hl+),a
        ld a,d
        sbc #0
        ld (hl+),a
        ld a,c
        sub #45
        ld (hl+),a
        ld a,b
        sbc #0
        ld (hl+),a
        ld a,(#0xccf4)
        add a
        add #0x60
        ld (hl+),a
        xor a
        ld (hl),a
        ld de,#0xbf60
49320$:
        ld a,(#0xd8f4)
        cp e
        jr z,49323$
        ld a,(de)
        ld l,a
        inc e
        ld a,(de)
        ld h,a
        inc e
        ld a,(#0xd8f0)
        ld c,a
        ld a,(hl+)
        sub c
        ld b,a
        ld a,(#0xd8f1)
        ld c,a
        ld a,(hl+)
        sbc c
        jr nz,49320$
        ld a,b
        cp #91
        jr nc,49320$
        ld a,(#0xd8f2)
        ld c,a
        ld a,(hl+)
        sub c
        ld c,a
        ld a,(#0xd8f3)
        adc #0
        cp (hl)
        inc hl
        jr nz,49320$
        ld a,c
        cp #91
        jr nc,49320$
        ld a,(hl+)
        cp #6
        jr nc,49321$
        push af
        ld a,(hl)
        or a
        jr nz,49326$
        pop af
        jr 49320$
49326$:
        pop af
        cp #3
        jr z,49324$
        cp #4
        ld a,#10
        jr nz,49322$
        ld a,#6
        jr 49322$
49321$:
        cp #20
        jr nz,49325$
        bit 7,(hl)
        jr nz,49320$
        ld a,#20
49322$:
        ld l,a
        ld a,#91
        sub l
        ld h,a
        ld a,b
        cp l
        jr c,49320$
        cp h
        jr nc,49320$
        ld a,c
        cp l
        jr c,49320$
        cp h
        jr nc,49320$
49324$:
        ld a,#1
        ld (#0xd8f5),a
        jr 49320$
49325$:
        cp #255
        jr z,49320$
        ; Defer uncommon kinds to the regular ordered interaction loop.
        ld a,#2
        ret
49323$:
        ld a,(#0xd8f5)
        ret
    __endasm;
}
void invalidate_contacts(void) BANKED { CONTACT_X = 65535u; }
uint8_t step_sector(uint16_t x,uint16_t y) BANKED {
    SVBK_REG = 4;
    SWITCH_RAM(2); /* Contact pointers follow the extended health table in SRAM 2. */
    if (CONTACT_X == 65535u || (uint16_t)(x-CONTACT_X+24)>48 ||
        (uint16_t)(y-CONTACT_Y+24)>48) {
        CONTACT_X=x; CONTACT_Y=y;
        *(uint16_t *)0xd8f0=x-80;
        *(uint16_t *)0xd8f2=y-80;
        *(uint16_t *)0xd8f4=(uint16_t)(ACTIVE+G.active_count);
        CONTACT_COUNT=collect_contacts();
    }
    /* A certain body collision can reject the step before visiting any
       walls. If a pickup could be touched, test the opening FIRST and
       preserve source order, including pickups adjacent to a blocker. */
    uint8_t result=CONTACT_COUNT>CONTACT_LIMIT ? 2 : CONTACT_COUNT ? contact_test(x,y) : 0;
    SWITCH_RAM(0);
    if (result==1) return 255;
    uint8_t zone=player_sector(x,y,G.support_sector);
    if (!result || zone==255) return zone;
    SVBK_REG=4;
    SWITCH_RAM(2);
    uint16_t count=CONTACT_COUNT>CONTACT_LIMIT ? G.active_count : CONTACT_COUNT;
    uint8_t cached=CONTACT_COUNT<=CONTACT_LIMIT;
    uint8_t blocked=0;
    for (uint16_t i=0;i<count;++i) {
        Thing *o=cached ? CONTACT_PTRS[i] : &THINGS[ACTIVE[i]];
        uint8_t kind=o->kind;
        if ((kind>=6 && kind<=19) || kind==22 || kind==24 || kind==25 || (kind>=34 && kind<=37)) {
            if ((uint16_t)(x-o->x+35)<71 && (uint16_t)(y-o->y+35)<71) {
                SWITCH_RAM(0);
                uint8_t s=sector_at(o->x,o->y);
                if (s!=255 && SECT[s].floor>=SECT[G.support_sector].floor-1 &&
                    SECT[s].floor<=SECT[G.support_sector].floor+7 && pickup(kind,o->state)) o->kind=255;
                SVBK_REG=4;
                SWITCH_RAM(2);
            }
            continue;
        }
        uint8_t r=solid_radius(o);
        if (!r) continue;
        r+=16;
        if ((uint16_t)(o->x-x+r-1)<2u*r-1 && (uint16_t)(o->y-y+r-1)<2u*r-1) blocked=1;
    }
    SWITCH_RAM(0);
    return blocked ? 255 : zone;
}

void sector_limits(uint8_t id, Bounds *out) BANKED {
    const Neighbors *n=&neighbors[G.mission];
    uint16_t start;
    uint8_t count, adjacent[64];
    copy_rom(&n->offsets,2u*id,&start,2);
    copy_rom(&n->values,start,&count,1);
    if (count) copy_rom(&n->values,start+1,adjacent,count);
    int8_t f=SECT[id].floor, low=f, high=-63, next=127, ceiling=127;
    for (uint8_t i=0;i<count;++i) {
        const Sector *s=&SECT[adjacent[i]];
        if (s->floor<low) low=s->floor;
        if (s->floor>high) high=s->floor;
        if (s->floor>f && s->floor<next) next=s->floor;
        if (s->ceil<ceiling) ceiling=s->ceil;
    }
    out->low=low; out->high=high; out->next=next==127 ? f : next; out->ceil=ceiling;
}
uint8_t donut_ring(uint8_t pillar,uint8_t *outer) BANKED {
    for (uint8_t i=0;i<sizeof(donuts)/sizeof(*donuts);++i) {
        const Donut *d=&donuts[i];
        if (d->mission==G.mission && d->pillar==pillar) { *outer=d->outer; return d->ring; }
    }
    return 255;
}
