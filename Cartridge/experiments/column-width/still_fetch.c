/* Single-position high-resolution experiment. Each turn reads its own
   full 1024-direction panorama. Interrupts run between hardware cells. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld de,#0xd700
02000$:
    ld a,e
    di
    ld a,#1
    ld (#0x3000),a
    ld a,#228
    ld (#0x2000),a
    call 0x5e00
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    ld a,e
    cp #80
    jr nz,02000$
    ret
__endasm;
}
