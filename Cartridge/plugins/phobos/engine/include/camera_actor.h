#ifndef CAMERA_ACTOR_H
#define CAMERA_ACTOR_H
#include "doom.h"
typedef char CameraRecordLayout[(sizeof(Seen)==9 && offsetof(Game,seen)==0x108 &&
    offsetof(Game,seen_count)==0x13e) ? 1 : -1];
/* Quarter-square products use the two lookup pages in SRAM bank zero.
   Keep the exact signed sum until the final arithmetic shift. */
static int16_t rotated(int16_t x, int8_t c, int16_t y, int8_t sn) NAKED {
    x; c; y; sn;
    __asm
        ; GBDK passes DE=x, A=c for a nonbanked four-argument function.
        call 46500$
        push bc
        ldhl sp,#4
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl)
        call 46500$
        pop hl
        add hl,bc
        ld a,h
        rlca
        rlca
        rlca
        and #7
        bit 7,h
        jr z,46501$
        or #0xf8
46501$:
        ld b,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld c,h
        pop hl
        inc sp
        inc sp
        inc sp
        jp (hl)
46500$:
        sra d
        rr e
        ; n=floor(delta/2) reaches +/-450, and |coefficient| can
        ; reach 64. Keep both quarter-square addresses in [-512,511].
        ; For the outer two pages, split n into a signed correction
        ; of 256 plus an inner value. Add the correction to B only.
        ld c,a
        ld a,d
        inc a
        cp #2
        ld a,c
        jr c,46503$
        bit 7,d
        jr nz,46502$
        dec d
        jr 46504$
46502$:
        inc d
        xor a
        sub c
46504$:
        push af
        ld a,c
        call 46503$
        pop af
        add b
        ld b,a
        ret
46503$:
        ld l,a
        add a
        sbc a,a
        ld h,a
        push hl
        add hl,de
        ld a,h
        add #0xba
        ld h,a
        ld c,(hl)
        inc h
        inc h
        inc h
        inc h
        ld b,(hl)
        pop hl
        ld a,e
        sub l
        ld l,a
        ld a,d
        sbc h
        add #0xba
        ld h,a
        ld a,c
        sub (hl)
        ld c,a
        inc h
        inc h
        inc h
        inc h
        ld a,b
        sbc (hl)
        ld b,a
        ret
    __endasm;
}
/* Reserve one of six nine-byte records, nearest first. Equal
   depths put the most recent ID first, matching reverse insertion. */
static Seen *reserve_seen(uint16_t depth) NAKED {
    depth;
    __asm
        ld hl,#0xc20a
        ld a,(#0xc23e)
        ld b,a
        ld c,a
49500$:
        ld a,c
        or a
        jr z,49502$
        ld a,(hl+)
        sub e
        ld a,(hl-)
        sbc d
        jr nc,49502$
        ld a,l
        add #9
        ld l,a
        dec c
        jr 49500$
49502$:
        dec l
        dec l
        ld a,b
        cp #6
        jr c,49503$
        ld a,c
        or a
        jr nz,49501$
        ld bc,#0
        ret
49501$:
        dec c
        jr 49504$
49503$:
        inc a
        ld (#0xc23e),a
49504$:
        ld a,c
        or a
        jr z,49506$
        push hl
        add a
        add a
        add a
        add c
        add l
        dec a
        ld l,a
        add #9
        ld e,a
        ld d,h
49505$:
        ; Copy a whole Seen at once. C counts records, not bytes.
        .rept 9
        ld a,(hl-)
        ld (de),a
        dec e
        .endm
        dec c
        jr nz,49505$
        pop hl
49506$:
        ld b,h
        ld c,l
        ret
    __endasm;
}
static uint8_t actor_pose(uint16_t id, uint8_t alive) {
    if (!alive) return G.struck_ticks && id == G.struck_id ? 5 : 3;
    return monster_pose(id);
}

#endif
