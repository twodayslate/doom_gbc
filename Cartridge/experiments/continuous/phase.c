/* Called with B = flags and L = low byte of panorama address.
   High two bits of the address indicate a shared X and/or Y axis.
   D6DA is zero for exact 8-unit samples and irregular cells. */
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
    ld a,(#0xc182)
    bit 7,d
    jr nz,02610$
    and #8
    add #8
02610$:
    and #24
    rrca
    rrca
    rrca
    ld e,a
    ld a,(#0xc184)
    bit 6,d
    jr nz,02611$
    and #8
    add #8
02611$:
    and #24
    rrca
    or e
    add #128
02612$:
    ld (#0xd6da),a
    ret
__endasm;
}
