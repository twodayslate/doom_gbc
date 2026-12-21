#pragma bank 255
#include "doom.h"
#include "ceiling_regions.h"

/* Remember actual horizontal ceiling ownership, before tile rounding.
   A later nearer ceiling replaces the same pixels even when its native
   shade happens to equal the old one. Split intervals are refused. */
void record_feature_ceiling_span(uint16_t rows,uint8_t sector) BANKED NAKED {
    rows;sector;
    __asm
        ; No automatic frame: native ceiling calls share the PCM stack.
        ldhl sp,#6
        ld b,(hl)
        inc hl
        ld c,(hl)
        ld a,b
        cp c
        ret nc
        ld a,c
        cp #57
        ret nc
        ldh a,(#0xffa8)
        cp #20
        ret nc
        ld a,#1
        ld (#0x4000),a
        ld a,(#0xa0ff)
        bit 6,a
        jp nz,58790$
        and #7
        ld d,a
        ldh a,(#0xff70)
        and #7
        cp d
        jp nz,58790$
        ; Check the irreversible ambiguity bit for this column.
        ldh a,(#0xffa8)
        and #7
        ld e,a
        ld d,#1
        inc e
58700$:
        dec e
        jr z,58701$
        sla d
        jr 58700$
58701$:
        ldh a,(#0xffa8)
        srl a
        srl a
        srl a
        add #0xfb
        ld l,a
        ld h,#0xa0
        ld a,(hl)
        and d
        jp nz,58790$
        ; Sector properties are fixed WRAM; SRAM1 stays selected.
        ldhl sp,#8
        ld a,(hl)
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,#0xc507
        add hl,de
        bit 5,(hl)
        jp z,58720$
        ld a,#1
        ld (#0xd5fc),a
        ld de,#-6
        add hl,de
        ld e,(hl)
        ld a,(#0xa0ff)
        bit 7,a
        jr nz,58702$
        ld a,e
        ld (#0xa0fe),a
        ld a,(#0xa0ff)
        or #128
        ld (#0xa0ff),a
        jr 58703$
58702$:
        ld a,(#0xa0fe)
        cp e
        jr z,58703$
        ld a,(#0xa0ff)
        or #64
        ld (#0xa0ff),a
        jp 58790$
58703$:
        ldh a,(#0xffa8)
        add a
        add #0xd3
        ld l,a
        ld h,#0xa0
        ld e,(hl)
        inc l
        ld d,(hl)
        dec l
        ld a,e
        cp d
        jr nc,58705$
        ld a,c
        cp e
        jp c,58780$
        ld a,d
        cp b
        jp c,58780$
        ld a,b
        cp e
        jr nc,58704$
        ld (hl),b
58704$:
        inc l
        ld a,c
        cp d
        jp c,58790$
        ld (hl),c
        jp 58790$
58705$:
        ld (hl),b
        inc l
        ld (hl),c
        jp 58790$
58720$:
        ldh a,(#0xffa8)
        add a
        add #0xd3
        ld l,a
        ld h,#0xa0
        ld e,(hl)
        inc l
        ld d,(hl)
        dec l
        ld a,e
        cp d
        jp nc,58790$
        ld a,b
        cp d
        jp nc,58790$
        ld a,e
        cp c
        jp nc,58790$
        ld a,e
        cp b
        jr c,58723$
        ld a,c
        cp d
        jr c,58722$
        xor a
        ld (hl+),a
        ld (hl),a
        jr 58790$
58722$:
        ld (hl),c
        jr 58790$
58723$:
        ld a,c
        cp d
        jr c,58780$
        inc l
        ld (hl),b
        jr 58790$
58780$:
        ldh a,(#0xffa8)
        and #7
        ld e,a
        ld d,#1
        inc e
58781$:
        dec e
        jr z,58782$
        sla d
        jr 58781$
58782$:
        ldh a,(#0xffa8)
        srl a
        srl a
        srl a
        add #0xfb
        ld l,a
        ld h,#0xa0
        ld a,(hl)
        or d
        ld (hl),a
58790$:
        xor a
        ld (#0x4000),a
        ret
    __endasm;
}

uint16_t read_feature_ceiling_bounds(uint8_t col) BANKED {
    uint16_t result=65535u;
    /* expand_post_maps publishes the same native ownership interval in
       every lane of a shared ray; the fine feature still samples4px. */
    if (POST_WIDTH==2) col&=254u;
    else if (POST_WIDTH==4) col&=252u;
    SWITCH_RAM(1);
    if (col<20 && (FEATURE_CEILING_STATE&7)==(SVBK_REG&7) &&
        (FEATURE_CEILING_STATE&192)==FEATURE_CEILING_PRESENT &&
        !(FEATURE_CEILING_INVALID[col>>3]&(1u<<(col&7)))) {
        uint8_t *bounds=FEATURE_CEILING_BOUNDS+2u*col;
        if (bounds[0]<bounds[1]) result=(uint16_t)bounds[0]|((uint16_t)bounds[1]<<8);
    }
    SWITCH_RAM(3);
    return result;
}

uint8_t feature_ceiling_height(void) BANKED {
    SWITCH_RAM(1);
    uint8_t height=(FEATURE_CEILING_STATE&7)==(SVBK_REG&7) &&
        (FEATURE_CEILING_STATE&192)==FEATURE_CEILING_PRESENT ? FEATURE_CEILING_HEIGHT : 255;
    SWITCH_RAM(3);
    return height;
}
