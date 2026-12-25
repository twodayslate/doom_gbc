#pragma bank 255
#include "doom.h"
#include "thing_solidity.h"
#include "combat_index.h"
#include "combat_maps.h"
#include "sector_lookup.h"

/* Static collision lines live in SRAM3 until the next compositor pass.
   The opening tests below always fetch live sector heights. */
typedef struct {
    uint8_t left, right, top, bottom;
    uint16_t anchor_x, anchor_y;
    int16_t nx, ny;
    uint8_t front, back, flags;
} MonsterLine;
/* Eight pages of 17 records plus one count byte. An oversized record
   borrows the whole original AA00..B29F span and expires all page keys. */
#define BLOCK_KEYS ((uint16_t *)0xb2a0u)
#define BLOCK_NEXT (*(uint8_t *)0xb2b0u)
#define BLOCK_SIZE (*(uint8_t *)0xb2b1u)
#define MONSTER_LINES (*(MonsterLine **)0xb2b2u)
#define BLOCK_PAGE(n) ((uint8_t *)((uint16_t)(0xaa+(n))<<8))
/* These keys are valid while the gameplay pass owns SRAM3 scratch. */
#define monster_block G.footing_block
#define monster_lines (*(uint8_t *)0xb2c2u)


static void load_monster_block(uint16_t block) {
    if (monster_block==65535) {
        BLOCK_NEXT=BLOCK_SIZE=0;
    } else {
        for (uint8_t i=0; i<BLOCK_SIZE; ++i) {
            if (BLOCK_KEYS[i]!=block) continue;
            uint8_t *page=BLOCK_PAGE(i);
            MONSTER_LINES=(MonsterLine *)page;
            monster_lines=page[255];
            monster_block=block;
            return;
        }
    }
    Rom directory = {18 + G.mission, (const uint8_t *)(0xc000u + 3 * block)};
    Rom list;
    copy_rom(&directory, 0, &list, sizeof(list));
    copy_rom(&list, 0, &monster_lines, 1);
    ++list.ptr;
    uint8_t *dest;
    if (monster_lines<=17) {
        uint8_t slot=BLOCK_NEXT;
        BLOCK_KEYS[slot]=block;
        BLOCK_NEXT=(slot+1)&7;
        if (BLOCK_SIZE<8) ++BLOCK_SIZE;
        dest=BLOCK_PAGE(slot);
        dest[255]=monster_lines;
    } else {
        BLOCK_NEXT=BLOCK_SIZE=0;
        dest=BLOCK_PAGE(0);
    }
    MONSTER_LINES=(MonsterLine *)dest;
    uint16_t length = (uint16_t)monster_lines * sizeof(MonsterLine);
    while (length) {
        uint8_t n = length > 32 ? 32 : length;
        copy_rom(&list, 0, dest, n);
        list.ptr += n;
        dest += n;
        length -= n;
    }
    monster_block = block;
}

/* The importer clips each bounding box to its 128-unit block plus a
   32-unit margin. Four unsigned byte comparisons eliminate distant lines
   before any 16-bit coordinate or live sector access. */
#define FOOT_BOX ((uint8_t *)0xb2c4u)
#define FOOT_LEFT (*(uint8_t *)0xb2c8u)
typedef char MonsterLineSize[(sizeof(MonsterLine)==15) ? 1 : -1];
static const MonsterLine *next_overlap(const MonsterLine *line) NAKED {
    line;
    __asm
        ld h,d
        ld l,e
        ld a,(#0xb2c8)
        ld b,a
        or a
        jr z,49506$
49500$:
        ld a,(#0xb2c4)
        cp (hl)
        jr c,49501$
        inc hl
        ld a,(#0xb2c5)
        cp (hl)
        jr nc,49502$
        inc hl
        ld a,(#0xb2c6)
        cp (hl)
        jr c,49503$
        inc hl
        ld a,(#0xb2c7)
        cp (hl)
        jr nc,49504$
        dec hl
        dec hl
        dec hl
        dec b
        ld a,b
        ld (#0xb2c8),a
        ld b,h
        ld c,l
        ret
49501$:
        inc hl
49502$:
        inc hl
49503$:
        inc hl
49504$:
        ld de,#12
        add hl,de
        dec b
        jr nz,49500$
49506$:
        ld bc,#0
        ret
    __endasm;
}

/* Doom checks the destination bounding box against original lines. A
   two-sided line contributes both live sector heights to the opening. */
static uint8_t monster_footing(uint16_t x, uint16_t y, uint8_t radius,
                               uint8_t height, uint8_t sector,uint8_t from) {
    uint16_t block = (y >> 7) * G.level.width + (x >> 7);
    /* These proofs bound all 256 positions in the cell, including the
       diagonal line tests. The player's smaller footprint uses live support. */
    if (radius>=20 && radius<=30) {
        uint8_t result=FOOTING_MAP(block,x,y);
        if (result==COMBAT_BLOCKED) return 0;
        if (result==COMBAT_CLEAR)
            return SECT[sector].ceil-SECT[sector].floor>=height &&
                   SECT[sector].floor-SECT[from].floor<=3;
    }
    if (block != monster_block) load_monster_block(block);
    int8_t high = SECT[sector].floor, low = high, ceiling = SECT[sector].ceil;
    uint8_t bx=(x&127)+32, by=(y&127)+32;
    FOOT_BOX[0]=bx+radius-1; FOOT_BOX[1]=bx-radius;
    FOOT_BOX[2]=by+radius-1; FOOT_BOX[3]=by-radius;
    FOOT_LEFT=monster_lines;
    const MonsterLine *line;
    for (line=next_overlap(MONSTER_LINES); line; line=next_overlap(line+1)) {
        if (line->nx && line->ny) {
            int16_t dx = x - line->anchor_x;
            int16_t dy = y - line->anchor_y;
            int32_t side = (int32_t)line->nx * dx + (int32_t)line->ny * dy;
            int32_t reach = (int32_t)radius * (line->nx + (line->ny < 0 ? -line->ny : line->ny));
            if (side >= reach || side <= -reach) continue;
        }
        if (line->back == NO_SECTOR || (line->flags & 3)) return 0;
        const Sector *a = &SECT[line->front], *b = &SECT[line->back];
        if (a->floor < low) low = a->floor;
        if (b->floor < low) low = b->floor;
        if (a->floor > high) high = a->floor;
        if (b->floor > high) high = b->floor;
        if (a->ceil < ceiling) ceiling = a->ceil;
        if (b->ceil < ceiling) ceiling = b->ceil;
        if (high-low>3 || ceiling-high<height || high-SECT[from].floor>3) return 0;
    }
    return ceiling-high>=height && high-SECT[from].floor<=3;
}
/* A single movement tic is shorter than the player radius. Every
   divider the center can cross therefore overlaps the destination box.
   Keep the original sector when no such edge exists, and query the BSP
   on a possible crossing. Collision still uses current opening heights. */
static uint8_t rapid_footing(uint16_t x,uint16_t y,uint8_t from) {
    uint8_t to=G.zone;
    uint8_t crossing=(uint16_t)(x-G.x+15)>30 || (uint16_t)(y-G.y+15)>30;
    uint16_t block=(y>>7)*G.level.width+(x>>7);
    SWITCH_RAM(3);
    if (block!=monster_block) load_monster_block(block);
    uint8_t bx=(x&127)+32, by=(y&127)+32;
    FOOT_BOX[0]=bx+15; FOOT_BOX[1]=bx-16;
    FOOT_BOX[2]=by+15; FOOT_BOX[3]=by-16;
    FOOT_LEFT=monster_lines;
    uint8_t high_sector=to;
    int8_t high=-128, ceiling=127;
    const MonsterLine *line;
    for (line=next_overlap(MONSTER_LINES); line; line=next_overlap(line+1)) {
        if (line->nx && line->ny) {
            int16_t dx=x-line->anchor_x, dy=y-line->anchor_y;
            int32_t side=(int32_t)line->nx*dx+(int32_t)line->ny*dy;
            int32_t reach=16L*(line->nx+(line->ny<0 ? -line->ny : line->ny));
            if (side>=reach || side<=-reach) continue;
            crossing=1;
        }
        if (line->back==NO_SECTOR || (line->flags&1)) {
            SWITCH_RAM(0);
            return 255;
        }
        if (!crossing) {
            if (!line->ny) {
                uint8_t before=bx+(int16_t)(G.x-x);
                if ((bx<=line->left && before>=line->left) ||
                    (before<=line->left && bx>=line->left)) crossing=1;
            } else {
                uint8_t before=by+(int16_t)(G.y-y);
                if ((by<=line->top && before>=line->top) ||
                    (before<=line->top && by>=line->top)) crossing=1;
            }
        }
        const Sector *a=&SECT[line->front], *b=&SECT[line->back];
        if (a->floor>high) { high=a->floor; high_sector=line->front; }
        if (b->floor>high) { high=b->floor; high_sector=line->back; }
        if (a->ceil<ceiling) ceiling=a->ceil;
        if (b->ceil<ceiling) ceiling=b->ceil;
    }
    SWITCH_RAM(0);
    if (crossing) to=original_sector(x,y);
    if (to>=G.level.sectors) return 255;
    const Sector *s=&SECT[to];
    if (s->floor>=high) { high=s->floor; high_sector=to; }
    if (s->ceil<ceiling) ceiling=s->ceil;
    if (ceiling-high<7 || high-SECT[from].floor>3) return 255;
    G.trial_support=high_sector;
    return to;
}
uint8_t player_sector(uint16_t x,uint16_t y,uint8_t from) BANKED {
    /* Use the same source-line hull and live floor support in every view. */
    if ((x>>7)>=G.level.width || (y>>7)>=G.level.height) return 255;
    return rapid_footing(x,y,from);
}
static uint16_t separation(uint16_t a, uint16_t b) { return a > b ? a - b : b - a; }
/* The largest pair of radii sums to 60. A candidate move consequently
   intersects at most two 128-unit cells along either axis. */
static uint8_t blocked_by(const Thing *self,const Thing *other,uint16_t x,uint16_t y,uint8_t own) {
    if (self==other) return 0;
    int16_t dx=x-other->x,dy=y-other->y;
    if ((uint16_t)(dx+59)>=119 || (uint16_t)(dy+59)>=119) return 0;
    uint8_t r=solid_radius(other);
    if (!r) return 0;
    uint8_t gap=own+r;
    if ((uint16_t)(dx+gap-1)>=2u*gap-1 || (uint16_t)(dy+gap-1)>=2u*gap-1) return 0;
    /* Preserve the existing escape rule for overlapping bodies. */
    return (dx<0 ? -dx : dx)<separation(self->x,other->x) ||
           (dy<0 ? -dy : dy)<separation(self->y,other->y);
}

/* The aim box is dead outside candidates(). Keep the lower bounds of
   the 119x119 search window here. The resident chains are WRAM4 and
   solid IDs are in source order, including any newly inactive bodies. */
#define LEFT_LIMIT (*(uint16_t *)0xce90u)
#define TOP_LIMIT (*(uint16_t *)0xce92u)
#define WALKER (*(const Thing **)0xce94u)
static uint8_t close_body(const Thing *other) {
    return blocked_by(WALKER, other, LEFT_LIMIT+59, TOP_LIMIT+59, solid_radius(WALKER));
}

/* Each query intersects one, two or four cells. DE contains the first
   and last indices, even when either row or column wraps 7 to 0. */
static uint8_t grid_blocked(uint16_t bounds) NAKED {
    bounds;
    __asm
        ld a,d
        xor e
        and #56
        jr z,49700$
        push de
        call 49700$
        pop de
        or a
        ret nz
        ld a,e
        xor d
        and #56
        xor e
        ld e,a
49700$:
        ld a,d
        xor e
        and #7
        jr z,49701$
        push de
        call 49701$
        pop de
        or a
        ret nz
        ld a,d
        xor e
        and #7
        xor e
        ld e,a
49701$:
        ld a,e
        or #0x80
        ld l,a
        ld h,#0xda
        ld a,(hl)
49702$:
        cp #255
        jr z,49706$
        ld c,a
        add a
        ld l,a
        ld h,#0xdf
        ld a,(hl+)
        ld h,(hl)
        ld l,a
        ; Six-byte Thing array, indexed by a 16-bit ID.
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        ld a,h
        add #0xd0
        ld h,a
        ld a,(#0xce94)
        cp l
        jr nz,49703$
        ld a,(#0xce95)
        cp h
        jr z,49705$
49703$:
        ; Unsigned (other - minimum) < 119 on both axes.
        .irp addr,0xce90,0xce92
            ld a,(addr)
            ld e,a
            ld a,(hl+)
            sub e
            ld d,a
            ld a,(addr+1)
            ld e,a
            ld a,(hl+)
            sbc e
            jr nz,49705$
            ld a,d
            cp #119
            jr nc,49705$
        .endm
        ld de,#-4
        add hl,de
        ld e,l
        ld d,h
        push bc
        call _close_body
        pop bc
        or a
        ret nz
49705$:
        ld b,#0
        ld hl,#0xdac0
        add hl,bc
        ld a,(hl)
        jr 49702$
49706$:
        xor a
        ret
    __endasm;
}

static uint8_t monster_destination(const Thing *o, uint16_t x, uint16_t y, uint8_t from) {
    uint8_t to=sector_at(x,y);
    if (to==NO_SECTOR || (((uint8_t *)0xb400)[to]&8)) return 0;
    if (to!=from && (uint16_t)(SECT[to].floor-SECT[from].floor+3)>6) return 0;
    uint8_t own=solid_radius(o), bound=own+15;
    if ((uint16_t)(x-G.x+bound)<=2u*bound && (uint16_t)(y-G.y+bound)<=2u*bound) return 0;
    if (HAS_GRID) {
        LEFT_LIMIT=x-59;
        TOP_LIMIT=y-59;
        WALKER=o;
        if (grid_blocked(grid_cell(x-59,y-59)|((uint16_t)grid_cell(x+59,y+59)<<8))) return 0;
    } else {
        for (uint16_t j=0; j<G.active_count; ++j)
            if (blocked_by(o,&THINGS[ACTIVE[j]],x,y,own)) return 0;
    }
    SWITCH_RAM(3);
    uint8_t ok=monster_footing(x,y,own,o->kind==4 ? 8 : 7,to,to);
    SWITCH_RAM(0);
    return ok;
}
static uint8_t try_chase(Thing *o, int8_t dx, int8_t dy, uint8_t sector) {
    if ((!dx && !dy) || !monster_destination(o, o->x + dx, o->y + dy, sector)) return 0;
    if (((o->x^(o->x+dx))&128 || (o->y^(o->y+dy))&128) && HAS_GRID) {
        uint8_t from=grid_cell(o->x,o->y), to=grid_cell(o->x+dx,o->y+dy);
        if (from!=to) {
            /* Commit before the next thinker, including within a queued tic. */
            uint8_t *link=GRID_HEAD+from;
            while (*link!=255 && &THINGS[SOLID_IDS[*link]]!=o) link=GRID_LINK+*link;
            uint8_t node=*link;
            if (node!=255) {
                *link=GRID_LINK[node];
                GRID_LINK[node]=GRID_HEAD[to];
                GRID_HEAD[to]=node;
            }
        }
    }
    o->x += dx;
    o->y += dy;
    return 1;
}

uint8_t chase(Thing *o,uint8_t wanted,uint8_t sector) BANKED {
    static const int8_t step[]={8,6,0,-6,-8,-6,0,6};
    uint8_t direction=wanted;
    int8_t hand=(wanted&2) ? -1 : 1;
    uint8_t tries=CACHED_VIEW(view_mode) ? 2 : 8;
    for (uint8_t attempt=0;attempt<tries;++attempt) {
        int8_t dx=step[direction],dy=step[(direction+6)&7];
        if (o->kind==3) { dx+=dx/4; dy+=dy/4; }
        if (try_chase(o,dx,dy,sector)) return direction;
        direction=(direction+hand*(attempt+1))&7;
        hand=-hand;
    }
    return 255;
}
