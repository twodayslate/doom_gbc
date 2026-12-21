#pragma bank 255
#include "doom.h"
#include "opaque_memory.h"

/* Native-column-only helpers. Caller maps SRAM3, checks the complete count
   before stamping, and owns ACTIVE. Return with SRAM3 and WRAM unchanged.
   A400..A5FF maps the SRAM0 A000..AFFF grid in row-major, low-bit-first
   order. Saved bytes retain the existing A660..A7FF/B300..B38F/B400..B5FF
   layout. D41C rotated mask and D41E byte bridge are the same temporary
   working-hit bytes used by the previous C loops; no ray is live here. */
const uint8_t opaque_popcount_table[256]={
0,1,1,2,1,2,2,3,1,2,2,3,2,3,3,4,
1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5,
1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7,
1,2,2,3,2,3,3,4,2,3,3,4,3,4,4,5,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7,
2,3,3,4,3,4,4,5,3,4,4,5,4,5,5,6,
3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7,
3,4,4,5,4,5,5,6,4,5,5,6,5,6,6,7,
4,5,5,6,5,6,6,7,5,6,6,7,6,7,7,8
};

/* Prefixes remain valid for original-marker rank lookup. Each four-row
   group has a 16-bit total, while a row's in-group prefix is at most192.
   The sole explicit push is a two-byte bitmap-pointer save at setup time. */
uint8_t prefix_opaque_overlay(void) BANKED NAKED {
    __asm
        ld hl,#0xa400
        ld bc,#0
        ld d,#64
56000$:
        ld a,#64
        sub d
        and #3
        jr nz,56001$
        push hl
        ld a,#64
        sub d
        srl a
        ld l,a
        ld h,#0xa6
        ld (hl),c
        inc l
        ld (hl),b
        pop hl
        ld a,c
        ld (#0xd41e),a
56001$:
        push hl
        ld a,#64
        sub d
        add #0x20
        ld l,a
        ld h,#0xa6
        ld a,(#0xd41e)
        cpl
        inc a
        add c
        ld (hl),a
        pop hl
        ld e,#8
56002$:
        ld a,(hl+)
        push hl
        add #<(_opaque_popcount_table)
        ld l,a
        ld a,#>(_opaque_popcount_table)
        adc #0
        ld h,a
        ld a,(hl)
        pop hl
        add c
        ld c,a
        jr nc,56003$
        inc b
56003$:
        dec e
        jr nz,56002$
        dec d
        jr nz,56000$
        ld hl,#0xaf92
        ld (hl),c
        inc l
        ld (hl),b
        ld a,b
        cp #4
        jr c,56004$
        jr nz,56005$
        ld a,c
        cp #0x31
        jr nc,56005$
56004$:
        ld a,#1
        ret
56005$:
        xor a
        ld (hl-),a
        ld (hl),a
        ret
    __endasm;
}

void stamp_opaque_overlay(void) BANKED NAKED {
    __asm
        ld hl,#0xa400
        ld de,#0xa000
        ld bc,#0xa660
56300$:
        ld a,(hl+)
        or a
        jp z,56301$
        rrca
        jr nc,56100$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56101$
        cp #0xb3
        jr nz,56102$
        ld a,c
        cp #0x90
        jr nz,56102$
        ld bc,#0xb400
        jr 56102$
56101$:
        ld bc,#0xb300
56102$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56100$:
        inc de
        rrca
        jr nc,56110$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56111$
        cp #0xb3
        jr nz,56112$
        ld a,c
        cp #0x90
        jr nz,56112$
        ld bc,#0xb400
        jr 56112$
56111$:
        ld bc,#0xb300
56112$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56110$:
        inc de
        rrca
        jr nc,56120$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56121$
        cp #0xb3
        jr nz,56122$
        ld a,c
        cp #0x90
        jr nz,56122$
        ld bc,#0xb400
        jr 56122$
56121$:
        ld bc,#0xb300
56122$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56120$:
        inc de
        rrca
        jr nc,56130$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56131$
        cp #0xb3
        jr nz,56132$
        ld a,c
        cp #0x90
        jr nz,56132$
        ld bc,#0xb400
        jr 56132$
56131$:
        ld bc,#0xb300
56132$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56130$:
        inc de
        rrca
        jr nc,56140$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56141$
        cp #0xb3
        jr nz,56142$
        ld a,c
        cp #0x90
        jr nz,56142$
        ld bc,#0xb400
        jr 56142$
56141$:
        ld bc,#0xb300
56142$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56140$:
        inc de
        rrca
        jr nc,56150$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56151$
        cp #0xb3
        jr nz,56152$
        ld a,c
        cp #0x90
        jr nz,56152$
        ld bc,#0xb400
        jr 56152$
56151$:
        ld bc,#0xb300
56152$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56150$:
        inc de
        rrca
        jr nc,56160$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56161$
        cp #0xb3
        jr nz,56162$
        ld a,c
        cp #0x90
        jr nz,56162$
        ld bc,#0xb400
        jr 56162$
56161$:
        ld bc,#0xb300
56162$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56160$:
        inc de
        rrca
        jr nc,56170$
        ld (#0xd41c),a
        xor a
        ld (#0x4000),a
        ld a,(de)
        ld (#0xd41e),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (bc),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56171$
        cp #0xb3
        jr nz,56172$
        ld a,c
        cp #0x90
        jr nz,56172$
        ld bc,#0xb400
        jr 56172$
56171$:
        ld bc,#0xb300
56172$:
        ; The original byte is saved before 253 becomes visible.
        xor a
        ld (#0x4000),a
        ld a,#253
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56170$:
        inc de

        jr 56302$
56301$:
        ld a,e
        add #8
        ld e,a
        jr nc,56302$
        inc d
56302$:
        ld a,h
        cp #0xa6
        jp nz,56300$
        ld a,(#0xaf92)
        ld (#0xaf68),a
        ld a,(#0xaf93)
        ld (#0xaf69),a
        ret
    __endasm;
}

void unstamp_opaque_overlay(void) BANKED NAKED {
    __asm
        ld hl,#0xa400
        ld de,#0xa000
        ld bc,#0xa660
56400$:
        ld a,(hl+)
        or a
        jp z,56401$
        rrca
        jr nc,56200$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56201$
        cp #0xb3
        jr nz,56202$
        ld a,c
        cp #0x90
        jr nz,56202$
        ld bc,#0xb400
        jr 56202$
56201$:
        ld bc,#0xb300
56202$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56200$:
        inc de
        rrca
        jr nc,56210$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56211$
        cp #0xb3
        jr nz,56212$
        ld a,c
        cp #0x90
        jr nz,56212$
        ld bc,#0xb400
        jr 56212$
56211$:
        ld bc,#0xb300
56212$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56210$:
        inc de
        rrca
        jr nc,56220$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56221$
        cp #0xb3
        jr nz,56222$
        ld a,c
        cp #0x90
        jr nz,56222$
        ld bc,#0xb400
        jr 56222$
56221$:
        ld bc,#0xb300
56222$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56220$:
        inc de
        rrca
        jr nc,56230$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56231$
        cp #0xb3
        jr nz,56232$
        ld a,c
        cp #0x90
        jr nz,56232$
        ld bc,#0xb400
        jr 56232$
56231$:
        ld bc,#0xb300
56232$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56230$:
        inc de
        rrca
        jr nc,56240$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56241$
        cp #0xb3
        jr nz,56242$
        ld a,c
        cp #0x90
        jr nz,56242$
        ld bc,#0xb400
        jr 56242$
56241$:
        ld bc,#0xb300
56242$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56240$:
        inc de
        rrca
        jr nc,56250$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56251$
        cp #0xb3
        jr nz,56252$
        ld a,c
        cp #0x90
        jr nz,56252$
        ld bc,#0xb400
        jr 56252$
56251$:
        ld bc,#0xb300
56252$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56250$:
        inc de
        rrca
        jr nc,56260$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56261$
        cp #0xb3
        jr nz,56262$
        ld a,c
        cp #0x90
        jr nz,56262$
        ld bc,#0xb400
        jr 56262$
56261$:
        ld bc,#0xb300
56262$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56260$:
        inc de
        rrca
        jr nc,56270$
        ld (#0xd41c),a
        ld a,(bc)
        ld (#0xd41e),a
        inc bc
        ld a,b
        cp #0xa8
        jr z,56271$
        cp #0xb3
        jr nz,56272$
        ld a,c
        cp #0x90
        jr nz,56272$
        ld bc,#0xb400
        jr 56272$
56271$:
        ld bc,#0xb300
56272$:
        xor a
        ld (#0x4000),a
        ld a,(#0xd41e)
        ld (de),a
        ld a,#3
        ld (#0x4000),a
        ld a,(#0xd41c)
56270$:
        inc de

        jr 56402$
56401$:
        ld a,e
        add #8
        ld e,a
        jr nc,56402$
        inc d
56402$:
        ld a,h
        cp #0xa6
        jp nz,56400$
        ld a,(#0xaf92)
        ld (#0xaf68),a
        ld a,(#0xaf93)
        ld (#0xaf69),a
        ret
    __endasm;
}


