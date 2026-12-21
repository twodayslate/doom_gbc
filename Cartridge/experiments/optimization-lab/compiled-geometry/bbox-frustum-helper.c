#pragma bank 255
#include "doom.h"
#include "source_bsp.h"
static int32_t shore_multiply16(int16_t value, int16_t factor) NAKED {
    value; factor;
    __asm
        ld a,d
        xor b
        and #0x80
        ld (#0xafef),a
        bit 7,d
        jr z,52500$
        ld a,e
        cpl
        add a,#1
        ld e,a
        ld a,d
        cpl
        adc a,#0
        ld d,a
52500$:
        bit 7,b
        jr z,52501$
        ld a,c
        cpl
        add a,#1
        ld c,a
        ld a,b
        cpl
        adc a,#0
        ld b,a
52501$:
        ld hl,#0
        ld a,#16
52502$:
        bit 0,c
        jr z,52503$
        add hl,de
        jr 52504$
52503$:
        or a
52504$:
        rr h
        rr l
        rr b
        rr c
        dec a
        jr nz,52502$
        ld d,h
        ld e,l
        ld a,(#0xafef)
        or a
        ret z
        xor a
        sub c
        ld c,a
        ld a,#0
        sbc a,b
        ld b,a
        ld a,#0
        sbc a,e
        ld e,a
        ld a,#0
        sbc a,d
        ld d,a
        ret
    __endasm;
}


#define NODE ((SourceBspNode*)0xa400u)
uint8_t lab_bbox_visible(uint8_t side) BANKED {
    const uint16_t *box=NODE->bounds[side];
    int16_t cx=(*(int16_t*)0xa4aeu)-(*(int16_t*)0xa4b0u),cy=(*(int16_t*)0xa4b0u)+(*(int16_t*)0xa4aeu);
    int16_t x=(int16_t)((cx<0 ? box[0] : box[1])-G.x);
    int16_t y=(int16_t)((cy<0 ? box[2] : box[3])-G.y);
    if (shore_multiply16(cx,x)+shore_multiply16(cy,y)<0) return 0;
    cx=(*(int16_t*)0xa4aeu)+(*(int16_t*)0xa4b0u);cy=(*(int16_t*)0xa4b0u)-(*(int16_t*)0xa4aeu);
    x=(int16_t)((cx<0 ? box[0] : box[1])-G.x);
    y=(int16_t)((cy<0 ? box[2] : box[3])-G.y);
    return shore_multiply16(cx,x)+shore_multiply16(cy,y)>=0;
}