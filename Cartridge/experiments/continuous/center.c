/* Offsets on a 3 x 3 grid. A short axis always uses the center.
   B retains the original door flags. D6DA selects a 256-byte page. */
#pragma bank 255
void phase(void) __naked {
__asm
    ld a,(#0xd6d6)
    ld d,a
    and #63
    or #64
    ld h,a
    xor a
    bit 5,b
    jr z,02612$
    ld e,#68
    bit 7,d
    jr z,02611$
    ld a,(#0xc182)
    and #31
    cp #10
    jr nc,02610$
    dec e
    jr 02611$
02610$:
    cp #22
    jr c,02611$
    inc e
02611$:
    ld a,e
    bit 6,d
    jr z,02612$
    ld a,(#0xc184)
    and #31
    cp #10
    jr nc,02613$
    ld a,e
    sub #3
    jr 02612$
02613$:
    cp #22
    ld a,e
    jr c,02612$
    add #3
02612$:
    ld (#0xd6da),a
    ret
__endasm;
}
