/* Execute at D600 in the back buffer's WRAM bank. This is the live ray
   kernel's scratch area. Its signature check reloads that kernel on a miss.
   Keep interrupts masked for just one column at a time, restoring both
   MBC5 registers before letting the PCM interrupt run. HL is the index.
   B contains the low byte of the upper data bank, C the column number. */
#pragma bank 255
void window(void) __naked {
__asm
    ld c,#0
02001$:
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
    push bc
    call 0x7c00
    pop bc
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    nop
    inc c
    ld a,c
    cp #20
    jr nz,02001$
    ld a,#1
    ld (#0xd1bc),a
    xor a
    ret
__endasm;
}
