/* CGB GDMA from a 16-byte aligned address in banks 405..412.
   BC holds the pattern ID. A holds the tile slot. VBK is already 1. */
#pragma bank 255
void upload(void) __naked {
__asm
    swap a
    and #0xf0
    ldh (#0x54),a
    ld a,#0x17
    ldh (#0x53),a
    ld a,c
    swap a
    and #0xf0
    ldh (#0x52),a
    ld a,c
    swap a
    and #15
    ld e,a
    ld a,b
    swap a
    and #48
    or e
    or #0x40
    ldh (#0x51),a
    ld a,b
    srl a
    srl a
    add #149
    ld e,a
    di
    ld a,#1
    ld (#0x3000),a
    ld a,e
    ld (#0x2000),a
02110$:
    ldh a,(#0x41)
    and #2
    jr nz,02110$
    xor a
    ldh (#0x55),a
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    ret
__endasm;
}
