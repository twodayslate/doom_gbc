/* Run in WRAM with the inactive background page selected. Each panorama
   occupies 128 bytes. Keys reserve 11 bits for 8-byte records or 12 bits for 4-byte records. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld de,#0xd700
02100$:
    ld a,e
    rrca
    rrca
#if DETAIL
    rrca
#endif
    add #0xc0
    ld l,a
    ld h,#0xd6
    ld a,(#0xc197)
    add (hl)
    and #252
    rrca
    ld l,a
    ld a,(#0xc182)
    swap a
    and #128
    or l
    ld l,a
    ld h,c
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
    ld a,(hl+)
    push af
    ld a,(hl)
    ld h,a
    rrca
    rrca
#if DETAIL
    rrca
    and #31
#else
    rrca
    rrca
    and #15
#endif
    add #49
    ld (#0x2000),a
    pop af
    ld l,a
    add hl,hl
    add hl,hl
#if DETAIL
    add hl,hl
#endif
    ld a,h
    and #63
    or #64
    ld h,a
#if DETAIL
    .rept 8
#else
    .rept 4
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
#if DETAIL
    cp #160
#else
    cp #80
#endif
    jr nz,02100$
    ret
__endasm;
}
