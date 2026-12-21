#pragma bank 255
#include "doom.h"
extern const uint8_t perf_row[];
#define LAST_FLOOR (*(int16_t *)0xd524u)
/* The ray loop reads heights in biased unsigned order. Build both projected
   row pointers directly from the same two bytes when the eye or a door moves. */
static void refresh_sector(uint8_t index, uint8_t eye) NAKED {
    index; eye;
    __asm
        ld c,a
        ld a,e
        ldh (#0xfff7),a
        ld l,c
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#0xc500
        add hl,de
        ld a,(hl+)
        xor #128
        ld b,a
        ld a,(hl+)
        xor #128
        ld d,a
        inc hl
        ld a,(hl+)
        and #2
        ld e,a
        inc hl
        ld a,(hl)
        swap a
        or e
        ld e,a
        ; The plane key combines paving with the light actually drawn.
        ; Only dry floors use per-sector light in the dithered modes.
        ld a,(#_view_mode)
        or a
        jr z,48107$
        ld a,(hl)
        cp #5
        ld a,#0
        jr nz,48107$
        inc hl
        inc hl
        ld a,(hl)
        and #3
48107$:
        ld h,a
        ld a,e
        and #0x70
        or h
        ld h,#0xb6
        ld l,c
        ld (hl),a
        ld h,#0xd8
        ld l,c
        ld (hl),b
        inc h
        ld (hl),d
        ld h,#0xb4
        ld a,b
        cp d
        sbc a,a
        inc a
        or e
        ld (hl),a
        ; Cache the same five- and seven-step clearance tests used for line
        ; of sight and movement. Ray floor palettes occupy bits four to six.
        ld a,d
        sub b
        jr c,48104$
        cp #7
        jr nc,48106$
        cp #5
        jr nc,48105$
48104$:
        set 2,(hl)
48105$:
        set 3,(hl)
48106$:
        ld l,c
        ld h,#0xda
        ld a,b
        call 48101$
        inc h
        ld a,d
48101$:
        ld e,a
        ldh a,(#0xfff7)
        ld b,a
        ld a,e
        sub b
        jr c,48102$
        cp #32
        jr c,48103$
        ld a,#31
        jr 48103$
48102$:
        cp #224
        jr nc,48103$
        ld a,#224
48103$:
        add #32
        srl a
        ld b,a
        ld a,#0
        rra
        add #<(_perf_row)
        ld (hl),a
        inc h
        ld a,b
        adc #>(_perf_row)
        ld (hl),a
        ret
    __endasm;
}
void refresh_door(uint8_t sector) BANKED {
    if (*(uint8_t *)0xcd39u!=255) *(uint8_t *)0xcd39u=254; /* Invalidate cached noise propagation. */
    for (uint8_t bank = 2; bank <= 3; ++bank) {
        SVBK_REG = bank;
        if (LAST_FLOOR != -32768)
            refresh_sector(sector, (uint8_t)LAST_FLOOR + 128u);
    }
    SVBK_REG = 6;
}
static void move_eye(void) NAKED {
    __asm
        ; D400..D403 are scratch between frames. Address the 511-entry row
        ; table starting at (255-eye), then add the sector height at runtime.
        ld hl,#_projection_low
        ld a,(#0xd400)
        ld e,a
        ld d,#0
        add hl,de
        ld a,l
        ldh (#0xff98),a
        ld a,h
        ldh (#0xff99),a
        ld de,#0xd800
        ld bc,#0xda00
        call 49460$
        ld de,#0xd900
        ld bc,#0xdc00
49460$:
        ld a,(de)
        ld l,a
        ldh a,(#0xff98)
        add l
        ld l,a
        ldh a,(#0xff99)
        adc #0
        ld h,a
        ld a,(hl)
        ld (bc),a
        inc b
        inc h
        inc h
        ld a,(hl)
        ld (bc),a
        dec b
        inc c
        inc e
        ld a,(#0xd401)
        cp e
        jr nz,49460$
        ret
_projection_low::
#include "projection_addresses.inc"
    __endasm;
}
void update_projection(int8_t floor, uint8_t rebuild) BANKED {
    if (rebuild) {
        for (uint8_t i=0; i<G.level.sectors; ++i) {
            if (!(i&15)) poll_frame();
            refresh_sector(i,(uint8_t)floor+128u);
        }
    } else {
        *(uint8_t *)0xd400 = 127 - floor;
        *(uint8_t *)0xd401 = G.level.sectors;
        move_eye();
    }
}
