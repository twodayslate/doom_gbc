#pragma bank 255
#include "billboard.h"
#include "actor_scale_y.inc"
#include "masked_view.h"
#include "flat_faces.h"
#include "close_actor.h"
#include "plane_flat_tiles.h"
#include "object_dma.h"
void stationary_background(void) BANKED;

#define LINE_LOAD ((uint8_t *)0xdb00u) /* WRAM 5, outside the texture upload and HUD scratch */
static const uint8_t sprite_base[4] = {48, 88, 0, 48};
static uint8_t reserve_lines(uint8_t first, uint8_t end) NAKED {
    first; end;
    __asm
        ld l,a
        ld c,a
        ld h,#0xdb
        ld a,e
        sub l
        cp #16
        jr nz,46400$
        ; Most 8x16 strips lie entirely below the top screen edge.
        ; Check four rows per branch and keep the original rollback point.
        .rept 4
        ld a,(hl)
        cp #10
        jr nc,46402$
        inc (hl)
        inc l
        ld a,(hl)
        cp #10
        jr nc,46402$
        inc (hl)
        inc l
        ld a,(hl)
        cp #10
        jr nc,46402$
        inc (hl)
        inc l
        ld a,(hl)
        cp #10
        jr nc,46402$
        inc (hl)
        inc l
        .endm
        ld a,#1
        ret
46400$:
        ld a,(hl)
        cp #10
        jr nc,46402$
        inc (hl)
        inc l
        ld a,l
        cp e
        jr c,46400$
        ld a,#1
        ret
46402$:
        ld a,l
        cp c
        jr z,46403$
        dec l
        dec (hl)
        jr 46402$
46403$:
        xor a
        ret
    __endasm;
}
/* A cached pose contains only its nontransparent 8x16 strips. Offsets already
   include the PPU's +8/+16 origin. The four lists fit in WRAM 5 DC00..DD3F. */
typedef struct { int8_t x, y; uint8_t tile, attr; } Strip;
#define STRIP_COUNT ((uint8_t *)0xdd40u)
#define OBJ_X (*(uint8_t *)0xdd50u)
#define OBJ_Y (*(uint8_t *)0xdd51u)
#define OBJ_END (*(uint8_t *)0xdd54u)
#define OBJ_LEFT (*(uint8_t *)0xdd55u)
#define OBJ_FULL (*(uint8_t *)0xdd56u)
#define REJECTED_STRIP (*(uint8_t *)0xdd44u) /* after STRIP_COUNT[4] */
#define CHECK_LINES (*(uint8_t *)0xdd57u)
typedef struct {
    uint8_t cols[4], width, reserved[3]; /* Keep the image directory at DD60. */
    Rom image[4];
    uint8_t rows[4], valid[4], clip[4], mixed[4], mask[4][8], accepted;
} SpriteBudget;
#define BUDGET (*(SpriteBudget *)0xdd58u)
static void emit_strips(const Strip *list) NAKED {
    list;
    __asm
        ld h,d
        ld l,e
47000$:
        ld a,(#0xdd55)
        or a
        ret z
        dec a
        ld (#0xdd55),a
        ld a,(#0xdd50)
        add (hl)
        inc hl
        ld c,a
        dec a
        cp #167
        jp nc,47005$
        ld a,(#0xdd51)
        add (hl)
        ld b,a
        dec a
        cp #127
        jp nc,47005$
        ld a,(#0xce09)
        add #15
        cp b
        jp c,47005$
        ld a,(#0xdd54)
        cp #160
        jr nc,47008$
        ld a,(#0xdd57)
        or a
        jr z,47009$
        push hl
        push bc
        ld e,b
        ld a,b
        sub #16
        jr nc,47003$
        xor a
47003$:
        call _reserve_lines
        pop bc
        pop hl
        or a
        jr nz,47009$
        ; Later strips may occupy entirely different scanlines.
        ld a,#1
        ld (#0xdd56),a
        ld (#0xdd44),a
        jr 47005$
47009$:
        ld a,(#0xdd54)
        ld e,a
        ld d,#0xc0
        ld a,b
        ld (de),a
        inc e
        ld a,c
        ld (de),a
        inc e
        inc hl
        ld a,(hl+)
        ld (de),a
        inc e
        ld a,(hl+)
        ld (de),a
        inc e
        ld a,e
        ld (#0xdd54),a
        jp 47000$
47005$:
        inc hl
        inc hl
        inc hl
        jp 47000$
47008$:
        ld a,#1
        ld (#0xdd56),a
        ld (#0xdd44),a
        ret
    __endasm;
}
/* Keep OAM at the projected position and blank only the tile rows over the
   HUD. Adjacent strips then never compete for the same hardware scanline. */
static void clip_sprite_row(uint8_t slot, uint8_t cols, uint8_t rows, uint8_t cut) {
    uint8_t skip = (cut & 15) * 2;
    if (!skip || (cut >> 4) >= rows) return;
    uint16_t stride = (uint16_t)rows << 5;
    uint8_t *strip = (uint8_t *)(0xd000u + ((uint16_t)slot << 10) +
                                 ((uint16_t)(rows-1-(cut >> 4)) << 5));
    strip += 32-skip;
    for (; cols; --cols, strip += stride) memset(strip, 0, skip);
}
/* Classify the actual onscreen footprint against the same four-pixel depth
   lanes that drew this page. Only silhouettes crossing a wall edge need
   individual column masks. Pixels outside the LCD are clipped by the PPU. */
static uint8_t classify_lanes(uint16_t depth, uint16_t span) NAKED {
    depth; span;
    __asm
        ; DE = sprite depth, C = first four-pixel lane, B = lane count.
        ld a,c
        add a
        add #0xb8
        ld l,a
        ld a,#0xc1
        adc #0
        ld h,a
        ld a,(hl+)
        sub e
        ld a,(hl+)
        sbc d
        jr c,47021$
47020$:
        dec b
        jr z,47023$
        ld a,(hl+)
        sub e
        ld a,(hl+)
        sbc d
        jr nc,47020$
        jr 47022$
47021$:
        dec b
        jr z,47024$
        ld a,(hl+)
        sub e
        ld a,(hl+)
        sbc d
        jr c,47021$
47022$:
        ld a,#2
        ret
47023$:
        ld a,#1
        ret
47024$:
        xor a
        ret
    __endasm;
}
static uint8_t wall_cover(int16_t left, uint8_t cols, uint16_t depth, uint8_t *mask) {
    int16_t right = left + cols*8;
    if (right <= 0 || left >= 160) return 0;
    uint8_t first = left < 0 ? 0 : (uint8_t)left >> 2;
    uint8_t last = right >= 160 ? 39 : (uint8_t)(right-1) >> 2;
    uint8_t coverage = classify_lanes(depth, ((uint16_t)(last-first+1) << 8) | first);
    if (coverage != 2) return coverage;
    static const uint8_t lead[] = {0xf0,0xe0,0xc0,0x80};
    static const uint8_t middle[] = {0x0f,0x1e,0x3c,0x78};
    uint8_t offset = (uint8_t)left & 3;
    uint8_t a = lead[offset], b = middle[offset], c = ~(a|b);
    int8_t lane = left >> 2;
    /* Extend the two edge depths beyond the LCD, where the PPU clips.
       Only partially occluded actors ever touch this short scratch row. */
    uint8_t *visible = (uint8_t *)0xdbc0u; /* DBB8..DBEF including padding */
    for (uint8_t i=first; i<=last; ++i) visible[i] = G.depth[i] >= depth;
    if (!first) memset(visible-8, visible[0], 8);
    if (last==39) memset(visible+40, visible[39], 8);
    for (uint8_t col=0; col<cols; ++col, lane+=2) {
        if (lane < -2 || lane >= 40) { mask[col] = 0; continue; }
        mask[col] = (visible[lane] ? a : 0) | (visible[lane+1] ? b : 0);
        if (c && visible[lane+2]) mask[col] |= c;
    }
    return 2;
}
/* Gun tiles are tightly packed. Each 8x16 strip has its own vertical
   origin, so clip it independently against the top of the status bar. */
/* Convert packed gun offsets in-place. DE holds the two cursors in
   the OAM page, B the count, C the PPU Y. Skip whole strips below
   the playfield and erase only the hidden rows of the last strip. */
static uint8_t gun_layout(uint8_t n, uint8_t origin) NAKED {
    n; origin;
    __asm
        ld b,a
        ld a,e
        ld (#0xce0a),a
        xor a
        ld (#0xce0b),a
        ld (#0xce0c),a
        ld de,#0xc000
        ld h,d
        ld l,e
        ld a,b
        or a
        ret z
46110$:
        ld a,(hl+)
        add #80
        ld c,a
        ld a,(#0xce0a)
        add (hl)
        inc l
        cp #128
        jr nc,46115$
        ld (de),a
        inc e
        push af
        ld a,c
        ld (de),a
        inc e
        ld a,(#0xce0b)
        cp c
        jr z,46111$
        ld a,c
        ld (#0xce0b),a
        ld a,(#0xce0c)
        inc a
        ld (#0xce0c),a
46111$:
        pop af
        sub #113
        jr c,46114$
        inc a
        add a
        ld c,a
        push hl
        ld a,(hl)
        add #2
        swap a
        ld l,a
        and #15
        add #0xd0
        ld h,a
        ld a,l
        and #0xf0
        ld l,a
        xor a
46113$:
        dec hl
        ld (hl),a
        dec c
        jr nz,46113$
        pop hl
46114$:
        ld a,(#0xce0d)
        add (hl)
        inc l
        ld (de),a
        inc e
        ld a,(hl+)
        ld (de),a
        inc e
        jr 46116$
46115$:
        inc l
        inc l
46116$:
        dec b
        jr nz,46110$
        ld c,e
        xor a
46117$:
        ld a,e
        cp l
        jr z,46118$
        xor a
        ld (de),a
        .rept 4
            inc e
        .endm
        jr 46117$
46118$:
        ld a,c
        rrca
        rrca
        ret
    __endasm;
}
static uint8_t put_weapon(uint8_t drop) {
    uint8_t n, used, width;
    copy_rom(&G.gun, 0, &n, 1);
    copy_rom(&G.gun, 3u+33u*n, OAM_BUF, 4u*n);
    SVBK_REG = 1;
    /* The compact directory encodes MBC5 bank 256 as bank zero. */
    copy_rom(&G.gun, 2u+n, (void *)0xd000, (uint16_t)n << 5);
    *(uint8_t *)0xce0d=G.gun_dest;
    used=gun_layout(n,112+drop);
    width=*(uint8_t *)0xce0c;
    G.sprite_tiles[0] = used ? n*2 : 0;
    SVBK_REG = 5;
    BUDGET.cols[0] = width;
    return used;
}
/* Up to ten columns always fit, regardless of their vertical positions.
   Defer the exact scanline table until an eleventh column is possible.
   Earlier strips have already passed clipping and cannot exceed the
   limit, so seed all of them directly from the final OAM coordinates. */
static void seed_lines(uint8_t count) NAKED {
    count;
    __asm
        ld b,a
        ld hl,#0xdb00
        xor a
49110$:
        .rept 8
        ld (hl+),a
        .endm
        bit 7,l
        jr z,49110$
        ld a,b
        or a
        ret z
        ld de,#0xc000
49111$:
        ld a,(de)
        sub #16
        jr c,49113$
        ld l,a
        .rept 16
        inc (hl)
        inc l
        .endm
49112$:
        ld a,e
        add #4
        ld e,a
        dec b
        jr nz,49111$
        ret
49113$:
        ; A partial strip above the top occupies rows zero through Y-1.
        ld a,(de)
        or a
        jr z,49112$
        ld l,#0
49114$:
        inc (hl)
        inc l
        cp l
        jr nz,49114$
        jr 49112$
    __endasm;
}
static void budget_lines(uint8_t cols, uint8_t first) {
    if (BUDGET.width != 255) {
        BUDGET.width += cols;
        CHECK_LINES = BUDGET.width > 10;
        if (CHECK_LINES) {
            seed_lines(first);
            BUDGET.width = 255;
        }
    }
}

/* Bank one has forty free OBJ tiles above the three large actor slots.
   Keep five independent small poses there. A slot remains pinned until its
   last OAM page retires, even if a different actor wants it on the next page. */
typedef struct { Rom image; uint8_t count; Strip strips[4]; } SmallPose;
typedef char SmallPoseSize[(sizeof(SmallPose)==20) ? 1 : -1];
typedef char SmallPosesBeforeLineLoad[(0xda90u+5u*sizeof(SmallPose)<=0xdb00u) ? 1 : -1];
typedef char SmallCropsBeforeGunArt[(0xd5d0u+5u*8u<=0xd600u) ? 1 : -1];
#define SMALL_POSES ((SmallPose *)0xda90u)
#define OBJ_LIMIT (*(uint8_t *)0xce09u)
static uint8_t put_small(const Billboard *p, uint8_t first, uint8_t *base) {
    uint8_t n = p->cols * p->rows;
    if (n > 4 || p->foot > 112 || (p->clipped && p->cols != 1)) return 0;
    uint8_t crop[8] = {0};
    if (p->clipped) {
        /* An unaligned eight-pixel sprite can cross two different floor
           crests. Crop each pixel column in its OBJ art, retaining the exact
           world origin and the independent sprite palette. */
        int16_t left=p->x-4, top=p->foot-(int16_t)(p->rows*16u);
        uint8_t last=255, cap=112;
        for (uint8_t x=0;x<8;++x) {
            int16_t screen=left+x;
            uint8_t column=screen<0 ? 0 : screen>=160 ? 19 : screen>>3;
            if (column!=last) { cap=floor_clip_row(column,p->depth); last=column; }
            int16_t keep=(int16_t)cap-top;
            crop[x]=keep<=0 ? 0 : keep>=p->rows*16u ? p->rows*16u : keep;
        }
    }
    uint8_t mask[8];
    uint8_t cover = wall_cover(p->x - p->cols * 4, p->cols, p->depth - 2, mask);
    if (cover == 2) return 0;
    OBJ_FULL = 0;
    OBJ_END = first * 4;
    if (!cover) return 1;
    uint8_t free_slot = 5, slot, bit = 1;
    for (slot = 0; slot < 5; ++slot, bit <<= 1) {
        SmallPose *entry = &SMALL_POSES[slot];
        if (entry->count && entry->image.bank == p->image.bank && entry->image.ptr == p->image.ptr &&
            !memcmp(SMALL_CROPS+slot*8u,crop,sizeof(crop)))
            break;
        if (free_slot == 5 && !((SMALL_FRONT | SMALL_NEXT) & bit)) free_slot = slot;
    }
    if (slot == 5) {
        if (free_slot == 5) return 0;
        slot = free_slot;
        bit = 1u << slot;
        SmallPose *entry = &SMALL_POSES[slot];
        uint16_t offset = 2u + n + (uint16_t)n * 32;
        copy_rom(&p->image, offset, &entry->count, 1);
        copy_rom(&p->image, offset + 1, entry->strips, entry->count * 4);
        uint8_t tile = 88 + slot * 8;
        for (uint8_t i = 0; i < entry->count; ++i) {
            entry->strips[i].tile += tile;
            entry->strips[i].attr |= 8;
        }
        SWITCH_RAM(3);
        copy_rom(&p->image, 2u + n, (void *)0xa400, (uint16_t)n * 32);
        if (p->clipped) {
            uint8_t *pixels=(uint8_t *)0xa400;
            for (uint8_t y=0;y<p->rows*16u;++y) {
                uint8_t bits=0;
                for (uint8_t x=0;x<8;++x) if (y<crop[x]) bits |= 128u>>x;
                *pixels++ &= bits;
                *pixels++ &= bits;
            }
        }
        VBK_REG = 1;
        dma((void *)0xa400, 0x8000u + (uint16_t)tile * 16, n * 2);
        VBK_REG = 0;
        SWITCH_RAM(0);
        entry->image = p->image;
        memcpy(SMALL_CROPS+slot*8u,crop,sizeof(crop));
    }
    budget_lines(p->cols, first);
    OBJ_X = p->x;
    OBJ_Y = p->foot;
    OBJ_LEFT = SMALL_POSES[slot].count;
    emit_strips(SMALL_POSES[slot].strips);
    if (OBJ_END != first * 4) SMALL_NEXT |= bit;
    *base = 88 + slot * 8;
    return 1;
}
/* Keep the same per-pixel depth mask on both bitplanes of a strip. */
static uint8_t mask_strip(uint8_t bits, uint8_t *pixels) NAKED {
    bits; pixels;
    __asm
        ld b,a
        ld h,d
        ld l,e
        ld c,#0
        ld d,#4
46100$:
        .rept 8
            ld a,(hl)
            and b
            ld (hl+),a
            or c
            ld c,a
        .endm
        dec d
        jr nz,46100$
        ld a,c
        ret
    __endasm;
}
static uint8_t put_object(Rom *image, int16_t center, int16_t foot, uint8_t slot,
                          uint8_t first, uint8_t shape, uint16_t depth) {
    Strip *list = (Strip *)(0xdc00u + slot * 80u);
    uint8_t mask[8], keep[18], cols, rows, coverage, cut;
    uint8_t shared = shape == 255;
    if (shared) shape = 0;
    OBJ_FULL = 0;
    BUDGET.accepted = 0;
    if (shape) {
        cols = shape >> 4;
        rows = shape & 15;
    } else {
        cols = BUDGET.cols[slot]; rows = BUDGET.rows[slot];
    }
    if (foot <= 0 || foot >= OBJ_LIMIT + rows*16) return first;
    cut = foot > OBJ_LIMIT ? foot - OBJ_LIMIT : 0;
    coverage = wall_cover(center - cols*4, cols, depth - 2, mask);
    if (!coverage) return first;
    /* A hidden candidate must leave the current slot resident. */
    if (shape) {
        BUDGET.cols[slot] = cols; BUDGET.rows[slot] = rows;
        BUDGET.image[slot] = *image;
        BUDGET.valid[slot] = 0;
    }
    uint8_t mixed = coverage == 2;
    uint8_t changed = !BUDGET.valid[slot] || BUDGET.clip[slot] != cut || BUDGET.mixed[slot] != mixed ||
                      (mixed && memcmp(mask, BUDGET.mask[slot], cols));
    if (shared && changed) {
        /* Earlier strips on this page already reference this exact tile mask. */
        OBJ_FULL = 1;
        return first;
    }
    BUDGET.accepted = 1;
    if (changed) {
        uint8_t n = cols * rows, i, count, kept = 0;
        uint8_t base = sprite_base[slot];
        uint16_t layout;
        /* ROM descriptor and masks must survive switching away from WRAM 5. */
        Rom source = BUDGET.image[slot];
        SVBK_REG = 1;
        if (!source.bank || ((uint16_t)source.ptr & 0x8000))
            copy_rom(&source, 2u+n, (void *)(0xd000u + ((uint16_t)slot << 10)), (uint16_t)n << 5);
        else stage_sprite_tiles(&source, ((uint16_t)slot << 8) | n);
        if (cut) clip_sprite_row(slot, cols, rows, cut);
        if (mixed) {
            uint8_t *pixels = (uint8_t *)(0xd000u + ((uint16_t)slot << 10));
            uint8_t tile = 0;
            for (uint8_t col=0; col<cols; ++col) {
                uint8_t bits = mask[col];
                for (uint8_t row=0; row<rows; ++row, ++tile, pixels+=32) {
                    uint8_t ink = bits;
                    if (bits && bits != 255) {
                        ink=mask_strip(bits,pixels);
                    }
                    keep[tile] = ink;
                }
            }
        }
        G.sprite_tiles[slot] = n * 2;
        SVBK_REG = 5;
        BUDGET.valid[slot] = 1;
        BUDGET.clip[slot] = cut;
        BUDGET.mixed[slot] = mixed;
        if (mixed) memcpy(BUDGET.mask[slot], mask, cols);
        layout = 2u+n+((uint16_t)n << 5);
        copy_rom(&source, layout, &count, 1);
        copy_rom(&source, layout+1, list, count*sizeof(Strip));
        if (mixed) {
            for (i=0; i<count; ++i) {
                if (!keep[list[i].tile >> 1]) continue;
                if (i != kept) list[kept] = list[i];
                ++kept;
            }
            count = kept;
        }
        for (i=0; i<count; ++i) {
            list[i].tile += base;
            if (slot >= 2) list[i].attr |= 8;
        }
        STRIP_COUNT[slot] = count;
    }
    budget_lines(cols, first);
    OBJ_X = center; OBJ_Y = foot;
    OBJ_END = first*4; OBJ_LEFT = STRIP_COUNT[slot];
    emit_strips(list);
    first = OBJ_END >> 2;
    return first;
}
/* Fast Play uses the existing hardware pose atlas. Keep true depth for
   walls and ledges. Only the picture and its anchor stop growing once a
   closer pose would need the software compositor. */
/* Fast Play consumes only the upper clipping row from floor_clip_span.
   Reduce all covered columns directly to that minimum in one bank visit. */
static uint8_t rapid_clip(uint8_t first, uint8_t last, uint8_t z) {
    uint8_t row=112, support=CLIP_SUPPORT;
    SVBK_REG=7;
    do {
        uint8_t n=((uint8_t *)0xd3c0)[first];
        if (!n) continue;
        const uint8_t *floor=(uint8_t *)0xd540 + 8u*first;
        const uint8_t *edge=(uint8_t *)0xd280 + 16u*first;
        do {
            if (edge[0]<z && edge[1]<row && support<*floor) row=edge[1];
            ++floor;
            edge+=2;
        } while (--n);
    } while (++first<=last);
    SVBK_REG=5;
    return row;
}
/* WRAM5. DB80..DBEF holds detailed views' overflow snapshot. Fast
   Play has no spill pass, so a still camera can reuse those 28 strips.
   Recheck the entire projected list, line budget and hardware capacity.
   A new world page invalidates clipping, even at the same coordinates. */
typedef struct {
    Seen actors[6];
    uint8_t count, strips, width, small;
} StillList;
#define STILL (*(StillList *)0xdda0u)
#define STILL_OAM ((uint8_t *)0xdb80u)
typedef char BudgetBeforeStill[(0xdd58u+sizeof(SpriteBudget)<=0xdda0u)?1:-1];
typedef char StillBeforeCommands[(0xdda0u+sizeof(StillList)<=0xdddcu)?1:-1];
/* A rejected strip must be reconsidered against the next gun pose.
   Cache only projection and floor clipping in that case. Re-run wall
   masks, hardware slot arbitration and all scanline limits each time.
   DBB8..DBEF is still available for mixed wall coverage. */
typedef struct {
    Rom image;
    uint8_t x, foot, cols, rows, key, limit;
} Projection;
#define PROJECTIONS ((Projection *)0xdb80u)
#define PROJECTED (*(uint8_t *)0xdddau)
typedef char PoseBeforeMask[(6*sizeof(Projection)<=0x38)?1:-1];
typedef char PoseFlagAfterStill[(0xdda0u+sizeof(StillList)<=0xdddau)?1:-1];
static void rapid_objects(uint8_t used, uint8_t cache) {
    uint8_t slot=0, previous=PROJECTED;
    PROJECTED=0;
    for (uint8_t i=0; i<G.seen_count && used<40; ++i) {
        Seen *v=G.seen+i;
        int16_t x=v->screen;
        if (x==-128 || x < -32 || x>=192) continue;
        uint16_t depth=v->depth;
        uint8_t kind=v->kind;
        Billboard p;
        Projection *q=&PROJECTIONS[i];
        if (cache && (previous&(1u<<i)) && !memcmp(STILL.actors+i,v,sizeof(Seen))) {
            p.image=q->image;
            p.x=(int16_t)q->x-32;
            p.foot=q->foot;
            p.cols=q->cols;
            p.rows=q->rows;
            p.key=q->key;
            OBJ_LIMIT=q->limit;
            p.clipped=OBJ_LIMIT<112;
            p.depth=depth;
            CLIP_SUPPORT=128+v->floor;
            PROJECTED|=1u<<i;
            goto projected;
        }
        if (x>=0 && x<160) {
            uint8_t mid=(uint8_t)x>>2;
            if (G.depth[mid]<depth-2 && depth>=128) {
                uint8_t extent=depth>=320 ? 4 : 7;
                uint8_t first=mid>extent ? mid-extent : 0;
                uint8_t last=mid+extent<40 ? mid+extent : 39;
                if (!classify_lanes(depth-2, ((uint16_t)(last-first+1)<<8)|first)) continue;
            }
        }
        uint8_t precise=kind==20 || kind==TECH_PILLAR || kind==33;
        uint8_t nearest=kind==20 ? 56 : kind==33 ? 80 :
            kind==TECH_PILLAR || kind==4 || kind>=32 ? 160 :
            kind<6 ? 132 : 112;
        uint16_t z=depth<nearest ? nearest : depth;
        int16_t eye=(G.view_floor-v->floor)*8+41;
        if (kind>=29 && kind<=31) eye-=8;
        p.x=x;
        p.depth=z;
        p.raw=0;
        p.clipped=0;
        if (eye==41 && z<640) p.foot=((uint8_t *)0xd800)[ACTOR_BIN(z)];
        else if (z<640) p.foot=56+((int32_t)eye*actor_scale_y[ACTOR_BIN(z)]>>8);
        else p.foot=56+(int32_t)eye*107/(int16_t)z;
        if (precise) project_patch(&p,kind,z);
        else project_flat_actor(&p,kind,v->pose);
        if (p.raw) continue;
        p.depth=depth;
        int16_t left=p.x-(int16_t)(p.width/2), right=left+p.width;
        int16_t top=p.foot-(int16_t)p.height;
        if (p.foot<=0 || top>=112 || left>=160 || right<=0) continue;
        OBJ_LIMIT=112;
        if (FLOOR_CLIP_ACTIVE) {
            uint8_t first=left<0 ? 0 : left>>3;
            uint8_t last=right>=160 ? 19 : (right-1)>>3;
            CLIP_SUPPORT=p.support=128+v->floor;
            uint8_t limit=rapid_clip(first,last,(depth-2)>>2);
            if (!limit || top>=limit) continue;
            if (limit<112 && limit<p.foot) {
                if (limit<=top+16 && !patch_above_crest(v,eye,limit)) continue;
                OBJ_LIMIT=limit;
                p.clipped=1;
            }
        }
        if (MASK_ACTIVE && behind_mask(left,right,top,p.foot,depth)) continue;
        if (cache && (uint16_t)(p.x+32)<256 && (uint16_t)p.foot<256) {
            q->image=p.image;
            q->x=p.x+32;
            q->foot=p.foot;
            q->cols=p.cols;
            q->rows=p.rows;
            q->key=p.key;
            q->limit=OBJ_LIMIT;
            PROJECTED|=1u<<i;
        }
projected:;
        uint8_t base;
        if (slot && p.cols==1 && put_small(&p,used,&base)) {
            used=OBJ_END>>2;
            continue;
        }
        uint8_t shared=0;
        for (;shared<slot;++shared) {
            if (BUDGET.image[shared+1].ptr!=p.image.ptr ||
                BUDGET.image[shared+1].bank!=p.image.bank) continue;
            used=put_object(&p.image,p.x,p.foot,shared+1,used,255,depth);
            if (!OBJ_FULL || BUDGET.accepted) break;
        }
        if (shared<slot || slot==3) continue;
        uint8_t k=slot+1;
        uint8_t same=G.object_cache[slot]==kind && BUDGET.image[k].ptr==p.image.ptr &&
            BUDGET.image[k].bank==p.image.bank;
        uint8_t next=put_object(&p.image,p.x,p.foot,k,used,same ? 0 : (p.cols<<4)|p.rows,depth);
        if (BUDGET.accepted) {
            G.object_cache[slot]=kind;
            G.pose_cache[slot]=v->pose;
            G.size_cache[slot]=p.key;
        }
        if (next>used) { ++slot; used=next; }
    }
    for (uint8_t i=used; i<G.last_object_count; ++i) OAM_BUF[i*4]=0;
    G.last_object_count=used;
}

/* Keep the visible overflow in the compositor's SRAM bank, before its tile
   ownership tables at A400. Descriptors persist for stationary-frame reuse. */
#define SOFTWARE ((Billboard *)0xa000u)
#define SOFTWARE_CAPACITY (0x400u / sizeof(Billboard))
#define LAST_SOFTWARE_COUNT (*(uint8_t *)0xd6ff)
/* Remember exactly which native 8x16 strips reached hardware. A crowded
   scanline can spill the rest of the pose into the world page. */
static void hardware_strips(Billboard *pic, uint8_t base, uint8_t first, uint8_t end) {
    while (first < end) {
        uint8_t strip = (OAM_BUF[4u * first++ + 2] - base) >> 1;
        pic->hardware[strip >> 3] |= 1u << (strip & 7);
    }
}
static void present_rapid(uint8_t fresh, uint8_t used) {
    if (fresh || !G.seen_count) {
        STILL.count=0;
        PROJECTED=0;
        rapid_objects(used,0);
        return;
    }
    uint8_t bytes=G.seen_count*sizeof(Seen);
    uint8_t width=BUDGET.width;
    if (STILL.count==G.seen_count &&
        STILL.strips<=40-used && !memcmp(STILL.actors,G.seen,bytes)) {
        SMALL_NEXT=STILL.small;
        if (STILL.width<=10-width) {
            memcpy(OAM_BUF+4u*used,STILL_OAM,4u*STILL.strips);
            used+=STILL.strips;
        } else {
            /* The weapon may cover different rows this frame. Retest the
               complete cached strips in depth order against the new pose. */
            seed_lines(used);
            const Strip *src=(const Strip *)STILL_OAM;
            for (uint8_t i=0;i<STILL.strips;++i) {
                uint8_t end=STILL_OAM[4u*i];
                if (reserve_lines(end<16 ? 0 : end-16,end))
                    ((Strip *)OAM_BUF)[used++]=src[i];
            }
        }
        for (uint8_t i=used;i<G.last_object_count;++i) OAM_BUF[i*4]=0;
        G.last_object_count=used;
        return;
    }
    REJECTED_STRIP=0;
    uint8_t cache=G.seen_count>=3;
    if (!cache) PROJECTED=0;
    rapid_objects(used,cache);
    STILL.count=0;
    uint8_t strips=G.last_object_count-used;
    /* A clipped layout could omit a strip that fits on a different pose. */
    if (REJECTED_STRIP || strips>28 || G.last_object_count>=40) {
        if (cache) memcpy(STILL.actors,G.seen,bytes);
        return;
    }
    PROJECTED=0;
    STILL.width=BUDGET.width>10 ? 255 : BUDGET.width-width;
    STILL.small=SMALL_NEXT;
    STILL.strips=strips;
    STILL.count=G.seen_count;
    memcpy(STILL.actors,G.seen,bytes);
    memcpy(STILL_OAM,OAM_BUF+4u*used,4u*strips);
}

uint8_t video_objects(uint8_t fresh) BANKED {
    uint8_t soft_count=0, changed=fresh;
    /* In a slow view an entire flash can pass between two draws. Show the
       shot once, without postponing the next attack or its recovery. */
    uint8_t pose = G.firing;
    if (WEAPON.flash && WEAPON.mode == WEAPON_ATTACK && (pose == 0 || pose > 2)) pose = WEAPON.flash;
    uint8_t weapon = (G.weapon << 3) + pose, used, slot = 0, i;
    uint8_t drop = WEAPON.drop;
    int8_t sway = 0;
    if (G.walk && WEAPON.mode == WEAPON_READY) {
        static const int8_t side[8] = {0,1,2,1,0,-1,-2,-1};
        uint8_t step = (WEAPON.clock >> 3) & 7;
        sway = side[step];
        drop = step & 1;
    }
    /* Ease the pistol back into the resting position during its existing
       six-tic flash and three-tic recovery. Firing actions stay on their
       original 35 Hz clock. The normal pose uploader clips the HUD edge. */
    if (CACHED_VIEW(view_mode) && G.weapon==1 && WEAPON.mode==WEAPON_ATTACK && !drop) {
        if (pose==1 && G.delay<=4) drop=G.delay<=2 ? 2 : 1;
        else if (pose==2) drop=3;
        else if (pose==3 && G.delay) drop=G.delay-1;
    }
    /* Ease the existing pump animation down and back over its five
       tics. Never extend an attack state or delay a follow-up shot. */
    if (CACHED_VIEW(view_mode) && G.weapon==2 && WEAPON.mode==WEAPON_ATTACK && !drop) {
        if (pose==1) drop=G.delay<=2 ? 1 : 0;
        else if (pose==2) drop=3;
        else if (pose==3) drop=WEAPON.index==3 ? (G.delay+1)>>1 : (5-G.delay)>>1;
        else if (pose==4) drop=WEAPON.index==4 ? (5-G.delay)>>1 : (G.delay+1)>>1;
        else if (pose==5) drop=3;
    }
    sample_aim();
    SVBK_REG = 5;
    {
        /* Keep the currently displayed tiles intact until the next OAM DMA.
           Each VRAM slot retains its pose, lower-edge clip and width. */
        uint8_t *poses = (uint8_t *)0xda85;
        uint8_t *drops = (uint8_t *)0xda88;
        uint8_t page = G.gun_dest == 0;
        if (poses[page] != weapon || drops[page] != drop) page ^= 1;
        uint8_t *layout = (uint8_t *)(page ? 0xd600 : 0xd900);
        uint8_t *metrics = (uint8_t *)(page ? 0xd780 : 0xda80);
        uint8_t switched = G.gun_dest != (page ? 0 : 48);
        G.gun_dest = page ? 0 : 48;
        int8_t last_sway = *(int8_t *)0xda87;
        *(int8_t *)0xda87 = sway;
        if (poses[page] != weapon || drops[page] != drop) {
            get_gun(weapon, &G.gun);
            used = put_weapon(drop);
            memcpy(layout, OAM_BUF, used*4u);
            metrics[0] = used;
            metrics[1] = used ? BUDGET.cols[0] : 0;
            poses[page] = weapon;
            drops[page] = drop;
        } else {
            used = metrics[0];
            if (switched || last_sway != sway)
                memcpy(OAM_BUF, layout, used*4u);
            else sway = 0;  /* The previous OAM already contains this offset. */
        }
        BUDGET.width = metrics[1];
        G.gun_cache = weapon;
    }
    if (sway)
        for (i = 0; i < used; ++i) OAM_BUF[4*i+1] += sway;
    SMALL_NEXT = 0;
    if (CACHED_VIEW(view_mode)) {
        present_rapid(fresh,used);
        if (MASK_ACTIVE && fresh) paint_billboards(SOFTWARE,0);
        return fresh;
    }
    SpriteCursor cursor;
    cursor.active = 0;
    uint8_t scenery = 0, remaining = G.priority_objects;
    for (i = 0; soft_count < SOFTWARE_CAPACITY; ++i) {
        if (scenery == 3 && !remaining) break;
        if (IF_REG & 1) poll_controls();
        if (i == G.seen_count) {
            if (i != 6 || (!cursor.active && !SPRITE_OVERFLOW) || !next_sprite_batch(&cursor))
                break;
            i = 0;
        }
        Seen *v = &G.seen[i];
        static const uint16_t cutoffs[3][4] = {
            {1030, 303, 177, 119}, {883, 259, 152, 102}, {441, 129, 76, 51}};
        uint8_t kind = v->kind, pose = v->pose;
        uint8_t priority = PRIORITY_OBJECT(kind, v->id) != 0;
        if (priority) {
            if (remaining && remaining != 255) --remaining;
        } else if (scenery == 3) continue;
        uint8_t precise = kind == 20 || kind == TECH_PILLAR || kind == 33;
        uint8_t family = kind < 6 ? 0 : kind == 21 ? 1 : 2;
        const uint16_t *cut = cutoffs[family];
        if ((!view_mode && !precise && v->depth > cut[0]) || v->screen == -128)
            continue;
        if (view_mode && v->depth>=96) {
            /* Every source patch extends at most 46 world units from its
               origin. Include alignment padding before rejecting a whole
               silhouette against the opaque wall lanes. */
            int16_t radius=v->depth>=400 ? 16 : v->depth>=200 ? 26 : 46;
            int16_t left=v->screen-radius, right=v->screen+radius;
            if (left>=160 || right<0) continue;
            uint8_t lo=left<=0 ? 0 : left>>2, hi=right>=159 ? 39 : right>>2;
            if (!classify_lanes(v->depth-2, ((uint16_t)(hi-lo+1)<<8)|lo)) continue;
        }
        Billboard pic;
        uint8_t shape, size;
        int16_t eye = (G.view_floor - v->floor) * 8 + 41;
        /* Flying Things spawn 32 units above the floor. Doom anchors MISLA
           at topoffset 13 on its 14-pixel canvas, placing its foot at 31. */
        if (view_mode && kind >= 29 && kind <= 31) eye -= 8;
        else if (kind == 31) eye -= 7;
        if (eye == 41 && !VIEW_PITCH_NEG && v->depth >= 29 && v->depth < 640)
            pic.foot = ((uint8_t *)0xd800)[ACTOR_BIN(v->depth)];
        else if (v->depth < 640)
            pic.foot = 56 + (((int32_t)eye * actor_scale_y[ACTOR_BIN(v->depth)]) >> 8);
        else
            pic.foot = 56 + (int32_t)eye * 107 / (int16_t)v->depth;
        pic.foot += (int8_t)VIEW_PITCH_NEG;
        pic.x = v->screen;
        pic.depth = v->depth;
        pic.raw = 0;
        /* Monsters and pickups use their WAD dimensions in every mode.
           Legacy size bands also made small elevated enemies too large for
           the OBJ path in textured rooms. */
        if (precise || kind < 6 || view_mode || (kind >= 6 && kind <= 19) || (kind >= 34 && kind <= 37)) {
            if (precise) project_patch(&pic, kind, v->depth);
            else project_flat_actor(&pic, kind, pose);
            size = pic.key;
            shape = (pic.cols << 4) | pic.rows;
        } else {
            size = v->depth > cut[1] ? 0 : v->depth > cut[2] ? 1 : v->depth > cut[3] ? 2 : 3;
            uint8_t index = ((30 + kind) << 2) + size;
            if (kind >= 38) shape = effect_picture(kind,size,&pic.image);
            else { pic.image = SPRITE_IMAGES[index]; shape = SPRITE_SHAPES[index]; }
            pic.cols = shape >> 4;
            pic.rows = shape & 15;
            pic.width = pic.cols * 8;
            pic.height = pic.rows * 16;
            /* Matches the whole-pose palettes in cartridge_art.soldier_palette. */
            pic.palette = kind == 0 ? 1 : (kind == 1 || kind == 5) ? 6 : 0;
            pic.source_width = pic.source_height = pic.key = 0;
        }
        CloseActor batch;
        batch.count=0;
        if (pic.raw && (kind < 6 || kind == 20) && pic.depth >= 32 && pic.depth < 112) {
            uint8_t frame = kind == 20 ? 36 : 6*kind+pose;
            close_actor_begin(&batch,&pic,frame,SOFTWARE_CAPACITY-soft_count);
        }
        /* All pieces of a visible decoration consume one scenery slot together. */
        uint8_t scenery_after = scenery + 1;
        do {
            if (batch.count) {
                close_actor_piece(&batch,&pic);
                shape=(pic.cols<<4)|pic.rows;
            }
            int16_t left = pic.x - (int16_t)(pic.width / 2), right = left + pic.width;
            if (pic.foot <= 0 || pic.foot - (int16_t)pic.height >= 112 || left >= 160 || right <= 0)
                continue;
            pic.clipped = 0;
            OBJ_LIMIT = 112;
            pic.support = 128 + v->floor;
            if (FLOOR_CLIP_ACTIVE) {
                uint8_t first = left < 0 ? 0 : left >> 3;
                uint8_t last = right >= 160 ? 19 : (right - 1) >> 3;
                CLIP_SUPPORT = pic.support;
                uint16_t limits = floor_clip_span(((uint16_t)last << 8) | first, pic.depth);
                uint8_t lowest = limits >> 8, highest = limits;
                int16_t top = pic.foot - (int16_t)pic.height;
                if (lowest <= top || !lowest) continue;
                if (highest < 112 && highest < pic.foot) {
                    if (lowest < 112 && lowest <= top + 16 && !patch_above_crest(v, eye, lowest)) continue;
                    /* A straight crest crops native OBJ strips in VRAM. An
                       oblique edge needs the individual column silhouettes. */
                    pic.clipped = highest == lowest ? 1 : 2;
                    if (pic.clipped == 1) OBJ_LIMIT = highest;
                }
            }
            uint8_t small_floor = !pic.raw && pic.cols == 1 && pic.rows <= 4 && pic.clipped;
            uint8_t force = pic.raw || (pic.clipped == 2 && !small_floor);
            if (!force && MASK_ACTIVE)
                force = behind_mask(left, right, pic.foot-(int16_t)pic.height, pic.foot, pic.depth);
            if (!pic.raw) memset(pic.hardware, 0, sizeof(pic.hardware));
            /* Hardware OBJ pixels precede the background. Keep intersecting
               farther objects in the same back-to-front composition pass. */
            if (soft_count) SWITCH_RAM(3);
            for (uint8_t j = 0; j < soft_count && !force; ++j) {
                Billboard *near = &SOFTWARE[j];
                int16_t edge = near->x - (int16_t)(near->width / 2);
                force = left < edge + (int16_t)near->width && right > edge &&
                        pic.foot > near->foot - (int16_t)near->height &&
                        pic.foot - (int16_t)pic.height < near->foot;
            }
            if (soft_count) SWITCH_RAM(0);
            uint8_t base, first_small = used;
            if (!force && (slot || small_floor) && put_small(&pic, used, &base)) {
                used = OBJ_END >> 2;
                if (!OBJ_FULL) {
                    if (used > first_small && !priority) scenery = scenery_after;
                    continue;
                }
                hardware_strips(&pic, base, first_small, used);
            } else if (!force && !small_floor) {
                /* Several actors may reference the same VRAM pose. Each still
                   reserves its own scanlines and keeps its depth-ordered OAM. */
                uint8_t resident = 0, first = used;
                while (resident < slot) {
                    if (G.object_cache[resident] == kind && G.pose_cache[resident] == pose &&
                        G.size_cache[resident] == size &&
                        BUDGET.image[resident+1].bank == pic.image.bank && BUDGET.image[resident+1].ptr == pic.image.ptr) {
                        used = put_object(&pic.image, pic.x, pic.foot, resident+1, used, 255, pic.depth);
                        if (!OBJ_FULL || BUDGET.accepted) break;
                    }
                    ++resident;
                }
                if (resident < slot) {
                    if (!OBJ_FULL) {
                        if (used > first && !priority) scenery = scenery_after;
                        continue;
                    }
                    hardware_strips(&pic, sprite_base[resident + 1], first, used);
                } else if (slot < 3) {
                    uint8_t upload = G.object_cache[slot] != kind || G.pose_cache[slot] != pose ||
                                     G.size_cache[slot] != size || BUDGET.image[slot+1].bank != pic.image.bank ||
                                     BUDGET.image[slot+1].ptr != pic.image.ptr;
                    uint8_t next = put_object(&pic.image, pic.x, pic.foot, slot+1, used, upload ? shape : 0, pic.depth);
                    if (upload && BUDGET.accepted) {
                        G.object_cache[slot] = kind;
                        G.pose_cache[slot] = pose;
                        G.size_cache[slot] = size;
                    }
                    if (next > used) {
                        used = next;
                        ++slot;
                        if (!OBJ_FULL && !priority) scenery = scenery_after;
                    }
                    if (!OBJ_FULL) continue;
                    hardware_strips(&pic, sprite_base[slot], first, used);
                }
            }
            uint8_t lo = left < 0 ? 0 : left / 4, hi = right >= 160 ? 39 : (right - 1) / 4;
            if (classify_lanes(pic.depth - 2, ((uint16_t)(hi - lo + 1) << 8) | lo)) {
                SWITCH_RAM(3);
                Billboard *entry = &SOFTWARE[soft_count++];
                if (changed || memcmp(entry, &pic, sizeof(pic))) {
                    *entry = pic;
                    changed = 1;
                }
                SWITCH_RAM(0);
                if (!priority) scenery = scenery_after;
            }
        } while (batch.count);
    }
    if (cursor.active)
        restore_sprite_batch();
    /* OAM only needs the Y byte cleared when an old strip disappears. */
    for (i = used; i < G.last_object_count; ++i)
        OAM_BUF[i * 4] = 0;
    G.last_object_count = used;
    uint8_t flat_pending=flat_faces_active();
    if (soft_count || G.sprite_bg || MASK_ACTIVE || plane_contours_active() || flat_pending) {
        if (!changed && G.sprite_bg && LAST_SOFTWARE_COUNT == soft_count && !flat_pending)
            return 0;
        LAST_SOFTWARE_COUNT = soft_count;
        if (!fresh) stationary_background();
        paint_billboards(SOFTWARE, soft_count);
        return 1;
    }
    return fresh;
}
