/* Fetch a cell descriptor or door patch header. B selects the upper
   ROM bank and HL points to its first byte. */
#pragma bank 255
void read_four(void) __naked {
__asm
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
    .rept 4
        ld a,(hl+)
        ld (de),a
        inc e
    .endm
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    ret
__endasm;
}
