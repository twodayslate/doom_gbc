/* Linked for the WRAM copy at D600. HL is a byte pair on a 128-byte ring.
   Each burst restores bank 255 for interrupt handlers before the next. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld a,l
    and #128
    ldh (#0xffde),a
    ld de,#0xd680
    ld c,#5
01000$:
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
    .rept 4
        ld a,(hl)
        ld (de),a
        inc e
        inc l
        ld a,(hl)
        ld (de),a
        inc e
        inc l
        res 7,l
        ldh a,(#0xffde)
        or l
        ld l,a
    .endm
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    dec c
    jr nz,01000$
    ld a,#255
    ldh (#0xffde),a
    ret
__endasm;
}
