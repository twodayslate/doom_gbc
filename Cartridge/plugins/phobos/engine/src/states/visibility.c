#pragma bank 255
#include "doom.h"
#include "actor_visibility.inc"

/* WRAM 4 DC00..DCBF holds up to 96 active IDs for this simulation tick.
   Keep the normal list for splash damage, projectiles and dense rooms. */
static uint16_t select_candidates(const uint16_t *start) NAKED {
    start;
    __asm
        ld h,d
        ld l,e
        ld de,#0xdc00
49400$:
        ld a,(#0xddc0)
        cp l
        jr nz,49401$
        ld a,(#0xddc1)
        cp h
        jp z,49409$
49401$:
        ld a,(hl+)
        ld c,a
        ld a,(hl+)
        ld b,a
        push hl
        push bc
        ld h,b
        ld l,c
        add hl,hl
        add hl,bc
        add hl,hl
        ld bc,#0xd000
        add hl,bc
        ld a,(#0xc182)
        ld c,a
        ld a,(hl+)
        sub c
        ld b,a
        ld a,(#0xc183)
        ld c,a
        ld a,(hl+)
        sbc c
        add #4
        cp #8
        jp nc,49408$
        ld c,a
        ld a,b
        add a
        ld a,c
        rla
        push af
        ld a,(#0xc184)
        ld c,a
        ld a,(hl+)
        sub c
        ld b,a
        ld a,(#0xc185)
        ld c,a
        ld a,(hl+)
        sbc c
        add #4
        cp #8
        jp nc,49407$
        ld c,a
        ld a,b
        add a
        ld a,c
        rla
        swap a
        ld c,a
        pop af
        or c
        ; A is the cell within a 16 x 16 page. Reject hidden cells
        ; before loading kind/state. The link address need not be aligned.
        ld c,l
        ld b,h
        ld hl,#0xddc2
        add (hl)
        ld l,a
        ld a,(#0xddc3)
        adc #0
        ld h,a
        ld a,(hl)
        or a
        jr z,49408$
        ld h,b
        ld l,c
        ld c,a
        ld a,(#0xc2ff)
        cp #5                   ; CACHED_VIEW, including Textured Play
        jr c,49405$
        ld a,(hl+)
        cp #6
        jr nc,49414$
        ld a,(hl)
        or a
        jr nz,49405$
        jr 49415$
49414$:
        cp #20
        jr z,49416$
        sub #10
        cp #3
        jr c,49405$
49415$:
        bit 1,c
        jr z,49408$
        jr 49405$
49416$:
        bit 7,(hl)
        jr nz,49408$
        bit 2,c
        jr z,49408$
49405$:
        ; The output limit applies to visible candidates, not input IDs.
        ; Fall back to the complete list before touching shot state at DCC0.
        ld a,e
        cp #192
        jr c,49406$
        pop bc
        pop hl
        ld bc,#97
        ret
49406$:
        pop bc
        ld a,c
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        inc de
        pop hl
        jp 49400$
49407$:
        pop af
49408$:
        pop bc
        pop hl
        jp 49400$
49409$:
        ld a,d
        sub #0xdc
        ld b,a
        ld c,e
        srl b
        rr c
        ret
    __endasm;
}
#include "actor_scale_x.inc"
#include "sin128.inc"
#include "flat_margin.inc"
#include "sector_lookup.h"
#include "camera_actor.h"

/* Only the 96-entry Fast Play list reaches this loop. Select has finished
   with DDC0..3 in WRAM4, so reuse those four bytes for sin, cos, count
   and byte offset. Preserve the exact signed camera products, inclusive
   class radii, and reverse insertion of equal depths from camera_actor.h. */
typedef char ProjectionLayout[(offsetof(Game,priority_objects)==0x1f0 &&
    offsetof(Game,x)==0x82 && offsetof(Game,y)==0x84 &&
    sizeof(Thing)==6 && offsetof(Thing,kind)==4) ? 1 : -1];
static const uint8_t far_scales[]={32,31,30,29,29,28,28,27,26,26,25,25,24,24,23,23,23};
static void project_candidates(uint8_t count) NAKED {
    count;
    __asm
        .globl __mulint
        ld (#0xddc2),a
        xor a
        ld (#0xddc3),a
        ld a,(#0xc197)
        ld c,a
        ld b,#0
        ld hl,#_sin128
        add hl,bc
        ld a,(hl)
        ld (#0xddc0),a
        ld a,c
        add #64
        ld c,a
        ld hl,#_sin128
        add hl,bc
        ld a,(hl)
        ld (#0xddc1),a
48800$:
        ld hl,#0xddc2
        ld a,(hl)
        or a
        ret z
        dec (hl)
        ld a,(hl)
        and #3
        call z,_poll_frame
        ld hl,#0xddc3
        ld a,(hl)
        inc (hl)
        inc (hl)
        ld l,a
        ld h,#0xdc
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        ld l,c
        ld h,b
        add hl,hl
        add hl,bc
        add hl,hl
        ld de,#0xd004
        add hl,de
        ld a,(hl+)
        cp #255
        jr z,48800$
        cp #26
        jr z,48800$
        push bc                 ; object ID
        push af                 ; kind
        ld de,#900
        cp #6
        jr nc,48801$
        ld a,(hl)
        or a
        jr nz,48804$
        ld de,#224
        jr 48804$
48801$:
        cp #20
        jr nz,48802$
        ld de,#352
        jr 48804$
48802$:
        sub #10
        cp #3
        jr c,48804$
        ld de,#176
48804$:
        ; Walk back through y then x. Keep the original signed offsets
        ; for both dot products. Reject an axis as soon as it fails.
        dec hl
        dec hl
        dec hl
        ld a,(#0xc184)
        ld c,a
        ld a,(hl+)
        sub c
        ld c,a
        ld a,(#0xc185)
        ld b,a
        ld a,(hl-)
        sbc b
        ld b,a
        call 48820$
        jp c,48817$
        push bc                 ; dy
        dec hl
        dec hl
        ld a,(#0xc182)
        ld c,a
        ld a,(hl+)
        sub c
        ld c,a
        ld a,(#0xc183)
        ld b,a
        ld a,(hl)
        sbc b
        ld b,a
        call 48820$
        jp c,48816$
        pop hl                  ; dy
        push bc                 ; dx
        push hl                 ; dy
        ld d,b
        ld e,c
        ld a,(#0xddc0)
        push af
        inc sp
        push hl
        ld a,(#0xddc1)
        call _rotated           ; BC = z
        ld a,c
        sub #9
        ld a,b
        sbc #0
        jp c,48815$
        ld a,#0x84
        sub c
        ld a,#3
        sbc b
        jp c,48815$             ; z > 900
        ld a,(#0xc23e)
        cp #6
        jr nz,48805$
        ld hl,#0xc237
        ld a,(hl+)
        sub c
        ld a,(hl)
        sbc b
        jp c,48815$             ; equal depth may still displace slot 6
48805$:
        pop de                  ; dy
        pop hl                  ; dx
        push bc                 ; z
        ld a,(#0xddc0)
        push af
        inc sp
        xor a
        sub l
        ld l,a
        ld a,#0
        sbc h
        ld h,a
        push hl
        ld a,(#0xddc1)
        call _rotated           ; BC = lateral
        pop de                  ; z
        pop af                  ; kind
        push af
        push de
        push bc
        ld hl,#_patch_margin
        add l
        ld l,a
        jr nc,48806$
        inc h
48806$:
        ld l,(hl)
        ld h,#0
        inc hl
        inc hl
        add hl,de
        bit 7,b
        jr z,48807$
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc b
        ld b,a
48807$:
        ld a,l
        sub c
        ld a,h
        sbc b
        jp c,48815$             ; |lat| > depth + patch margin + 2
        ld a,e
        sub #128
        ld a,d
        sbc #2
        jr nc,48809$            ; depth >= 640
        ld h,d
        ld l,e
        srl h
        rr l
        add hl,de
        ld a,l
        sub c
        ld a,h
        sbc b
        jp c,48815$             ; |lat| > depth + floor(depth/2)
        ld a,d
        or a
        jr nz,48808$
        bit 7,e
        jr z,48810$
48808$:
        srl d
        rr e
        srl d
        rr e
        ld a,e
        add #96
        ld e,a
48810$:
        ld hl,#_actor_scale_x
        add hl,de
        add hl,de
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        jr 48811$
48809$:
        ld a,e
        swap a
        and #15
        ld e,a
        ld a,d
        swap a
        or e
        sub #40
        ld c,a
        ld b,#0
        ld hl,#_far_scales
        add hl,bc
        ld c,(hl)
48811$:
        pop de
        call __mulint
        ; B is the signed pixel offset. [-112,111] corresponds to
        ; the [-32,191] draw margin around the physical screen.
        ld a,b
        add #112
        cp #224
        jr nc,48816$
        sub #32
        pop de                  ; z
        push af                 ; screen x
        push de
        call _reserve_seen
        ld h,b
        ld l,c
        pop de
        pop af
        ld c,a
        pop af
        ld b,a                  ; kind
        inc l
        inc l
        ld a,e
        ld (hl+),a
        ld a,d
        ld (hl+),a
        ld a,c
        ld (hl+),a
        cp #224                 ; only 224..255 represent negative x
        ccf
        sbc a,a
        ld (hl+),a
        ld (hl),b
        pop de                  ; id
        ld a,l
        sub #6
        ld l,a
        ld a,e
        ld (hl+),a
        ld (hl),d
        ld a,b
        cp #6
        jr c,48812$
        cp #33
        jr z,48812$
        sub #10
        cp #3
        jp nc,48800$
48812$:
        ld hl,#0xc2f0
        inc (hl)
        jp 48800$
48815$:
        pop bc
48816$:
        pop bc
48817$:
        pop af
        pop bc
        jp 48800$
48820$:
        ; Carry if |BC| > DE, leaving both pairs intact.
        bit 7,b
        jr nz,48821$
        ld a,e
        sub c
        ld a,d
        sbc b
        ret
48821$:
        ld a,e
        add c
        ld a,d
        adc b
        ccf
        ret
    __endasm;
}
static void project_shortlist(uint8_t count) {
    project_candidates(count);

    for (uint8_t j=0;j<G.seen_count;++j) {
        Seen *v=&G.seen[j];
        Thing *o=&THINGS[v->id];
        v->pose=v->kind<6 ? actor_pose(v->id,o->state) : 0;
        uint8_t s=sector_at(o->x,o->y);
        v->floor=SECT[s==255 ? G.zone : s].floor;
    }
}
uint16_t filter_actors(void) BANKED {
    const uint16_t *start=ACTIVE;
    uint16_t count=G.active_count;
    if (CACHED_VIEW(view_mode) && *(uint8_t *)0xd8ffu!=255) {
        start+=count;
        count=*(uint8_t *)0xd8ffu;
    }
    *(uint16_t *)0xddc0 = (uint16_t)(start + count);
    *(const uint8_t **)0xddc2 = actor_bins + ((uint16_t)((uint8_t)(G.yaw+8) >> 4) << 8);
    uint16_t n=select_candidates(start);
    if (CACHED_VIEW(view_mode) && n && n<=96) {
        project_shortlist(n);
        return 0; /* The common pass still merges live projectiles and fog. */
    }
    return n;
}

/* The tile match table ends at B880. Keep a sorted permutation so each
   projection stays in place and both aiming and drawing keep the same ties. */
#define SPILL_ORDER ((uint8_t *)0xb880u)
void sort_spill(uint8_t count) BANKED {
    SWITCH_RAM(3);
    for (uint8_t i = 0; i < count; ++i) {
        uint16_t depth = SPILL_CACHE[i].depth;
        uint8_t lo = 0, hi = i;
        while (lo < hi) {
            uint8_t mid = (lo + hi) >> 1;
            if (SPILL_CACHE[SPILL_ORDER[mid]].depth < depth) lo = mid + 1;
            else hi = mid;
        }
        for (uint8_t j = i; j > lo; --j) SPILL_ORDER[j] = SPILL_ORDER[j - 1];
        SPILL_ORDER[lo] = i;
    }
    SWITCH_RAM(0);
}
uint8_t read_spill_batch(SpriteCursor *cursor) BANKED {
    uint8_t offset = cursor->offset, count = cursor->length - offset;
    if (count > 6) count = 6;
    SWITCH_RAM(3);
    for (uint8_t i = 0; i < count; ++i)
        G.seen[i] = SPILL_CACHE[SPILL_ORDER[offset + i]];
    SWITCH_RAM(0);
    G.seen_count = count;
    cursor->offset = offset + count;
    return cursor->offset < cursor->length;
}

/* The fourth page in each SRAM 2 ray-address block is unused after
   the first two blocks. Retain the projection that actually qualified
   the spill candidate, including when a nearer actor displaces it. */
void save_spill_projection(uint8_t index, uint16_t depth, int16_t x) BANKED {
    SWITCH_RAM(2);
    ((uint16_t *)0xab00u)[index] = depth;
    ((int16_t *)0xaf00u)[index] = x;
    SWITCH_RAM(0);
}
