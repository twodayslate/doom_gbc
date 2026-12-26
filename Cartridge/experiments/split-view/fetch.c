/* Run in the inactive renderer's page at D600. B is the low bank byte,
   C the record page. Give the audio ISR a chance between column reads. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld de,#0xd700
02100$:
    ld a,e
    rrca
    rrca
#if !DENSE
    rrca
#endif
    add #0xc0
    ld l,a
    ld h,#0xd6
    ld a,(#0xc197)
    add (hl)
#if DENSE
    ld h,c
    and #252
#else
    ld l,a
    rlca
    rlca
    and #3
    add c
    ld h,a
    ld a,l
    add a
    add a
    and #248
#endif
    ld l,a
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
#if DENSE
    .rept 4
#else
    .rept 8
#endif
        ld a,(hl+)
        ld (de),a
        inc e
    .endm
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    ld a,e
#if DENSE
    cp #80
#else
    cp #160
#endif
    jr nz,02100$
    ret
__endasm;
}
