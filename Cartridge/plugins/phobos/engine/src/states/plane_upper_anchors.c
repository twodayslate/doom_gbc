#pragma bank 255
#include "doom.h"
#include "plane_memory.h"
#include "plane_upper_anchors.inc"
#include "plane_lower_anchors.inc"
#include "plane_surfaces.inc"

/* Only original sidedefs selected by the accepted finite crossing enter this
   stage. All temporary bytes belong to this working portal; no SRAM bank or
   WRAM page is changed. Controls resolve vertical pegging from live planes,
   including doors and lifts. Horizontal U remains the grid approximation. */
void stage_source_plane_surface(uint16_t source_id,uint8_t near,uint8_t far) BANKED NAKED {
    source_id;near;far;
    __asm
        ; BANKED source ID is SP+6/+7, near/far are SP+8/+9. Keep only
        ; the ROM offset across the atomic reader; no compiler stack frame.
        ; D41D..F stage the header. D41B/C become the selected uint16 ID
        ; only during drawing, after the marcher/opaque bridge has finished.
        ld a,(#0xc196)
        cp #9
        ret nc
        ld l,a
        ld h,#0
        add hl,hl
        ld de,#_plane_surface_counts
        add hl,de
        ld c,(hl)
        inc hl
        ld b,(hl)
        ldhl sp,#6
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        cp b
        jr c,54710$
        ret nz
        ld a,e
        cp c
        ret nc
54710$:
        ld c,e
        ld b,d
        ld l,c
        ld h,b
        add hl,hl
        add hl,bc
        add hl,hl
        add hl,bc
        add hl,hl
        add hl,bc
        ld c,l
        ld b,h
        push bc
        ld hl,#3
        push hl
        ld hl,#0xd41d
        push hl
        ld a,(#0xc196)
        ld e,a
        add a
        add e
        ld e,a
        ld d,#0
        ld hl,#_plane_surface_maps
        add hl,de
        ld d,h
        ld e,l
        call _copy_rom
        pop bc
        ld a,(#0xd41d)
        ldhl sp,#8
        cp (hl)
        jr nz,54700$
        ld a,(#0xd41e)
        inc hl
        cp (hl)
        ret nz
        ld hl,#3
        jr 54701$
54700$:
        ld a,(#0xd41d)
        ldhl sp,#9
        cp (hl)
        ret nz
        ld a,(#0xd41e)
        dec hl
        cp (hl)
        ret nz
        ld a,(#0xd41f)
        xor #2
        ld (#0xd41f),a
        ld hl,#9
54701$:
        add hl,bc
        ld c,l
        ld b,h
        ld hl,#6
        push hl
        ld hl,#0xd415
        push hl
        ld a,(#0xc196)
        ld e,a
        add a
        add e
        ld e,a
        ld d,#0
        ld hl,#_plane_surface_maps
        add hl,de
        ld d,h
        ld e,l
        call _copy_rom
        ld a,(#0xd415)
        cp #255
        jr z,54702$
        ld a,(#0xd416)
        ld c,a
        ld a,(#0xd417)
        call 54704$
        ld (#0xd416),a
        ld hl,#0xd414
        set 5,(hl)
54702$:
        ld a,(#0xd418)
        ld (#0xd417),a
        cp #255
        jr z,54703$
        ld a,(#0xd419)
        ld c,a
        ld a,(#0xd41a)
        call 54704$
        ld (#0xd418),a
        ld hl,#0xd414
        set 4,(hl)
54703$:
        ld a,(#0xd41f)
        ld (#0xd419),a
        xor a
        ld (#0xd41a),a
        ld a,(#0xd414)
        and #0x30
        ret z
        ldhl sp,#6
        ld a,(hl+)
        ld (#0xd41b),a
        ld a,(hl)
        ld (#0xd41c),a
        .globl _plane_source_surface_staged
_plane_source_surface_staged = .
        ret
54704$:
        ; A=live-height control, C=authored offset/shade. The local call
        ; return address moves the original near/far arguments to SP+10/+11.
        or a
        ld b,#0xd8
        jr z,54705$
        inc b
54705$:
        cp #1
        jr nz,54706$
        ldhl sp,#10
        jr 54707$
54706$:
        ldhl sp,#11
54707$:
        ld l,(hl)
        ld h,b
        ld a,(hl)
        add a
        add a
        add a
        add c
        and #127
        ld b,a
        ld a,c
        and #128
        or b
        ret
    __endasm;
}

/* Shared finishes can have different pegging or authored face shading on
   their incoming sides. Only unambiguous source-pair anchors are retained. */
uint8_t source_upper_anchor(uint8_t near,uint8_t far) BANKED {
    for (uint8_t i=0;i<PLANE_UPPER_ANCHOR_COUNT;++i) {
        const uint8_t *row=plane_upper_anchors[i];
        if (row[0]==G.mission && row[1]==near && row[2]==far) {
            *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR|=128;
            return row[3];
        }
    }
    return 0;
}

uint8_t source_lower_anchor(uint8_t near,uint8_t far) BANKED {
    for (uint8_t i=0;i<PLANE_LOWER_ANCHOR_COUNT;++i) {
        const uint8_t *row=plane_lower_anchors[i];
        if (row[0]==G.mission && row[1]==near && row[2]==far) {
            *(uint8_t *)PLANE_SOURCE_ANCHOR_VALID_ADDR|=64;
            return row[3];
        }
    }
    return 0;
}

/* Working-hit annotations hold the complete source anchor/shade and its
   validity marker. A zero anchor remains a valid source texture origin. */
void apply_source_upper_anchor(void) BANKED NAKED {
    __asm
        ld a,(#0xd41a)
        or a
        ret z
        cp #2
        jr nz,54605$
        xor a
        ld (#0xd41a),a
        ld a,(#0xd414)
        bit 2,a
        ret z
        ld a,(#0xd415)
        cp #255
        ret z
        ld hl,#0xd415
        jr 54602$
54605$:
        xor a
        ld (#0xd41a),a
        ld a,(#0xd414)
        ld b,a
        ldh a,(#0xffd5)
        or a
        jr z,54600$
        bit 5,b
        jr z,54603$
        ld hl,#0xd415
        jr 54602$
54603$:
        bit 6,b
        jr 54601$
54600$:
        bit 4,b
        jr z,54604$
        ld hl,#0xd417
        jr 54602$
54604$:
        bit 7,b
54601$:
        ret z
        ld a,(#0xd40d)
        ldh (#0xffbb),a
        ld a,#255
        ldh (#0xffdb),a
        ret
54602$:
        ld a,(hl+)
        ldh (#0xffb8),a
        ld a,(hl)
        ldh (#0xffbb),a
        ldh a,(#0xffba)
        and #0xfc
        ld b,a
        ld a,(#0xd419)
        or b
        ldh (#0xffba),a
        ld a,#255
        ldh (#0xffdb),a
        .globl _plane_source_surface_applied
        _plane_source_surface_applied::
        ret
    __endasm;
}
