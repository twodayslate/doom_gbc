/* Run in WRAM while the upper MBC5 banks are mapped. D6D4 is the
   four-byte descriptor, D6D8 the panorama pointer, D6E0 the override. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld de,#0xd700
02100$:
    ld a,e
    rrca
    rrca
    add #0xc0
    ld l,a
    ld h,#0xd6
    ld a,(#0xc197)
    add (hl)
#if REPROJECT
    ; D6DA selects a corrected bearing table in bank 306.
    ld l,a
    di
    ld a,#1
    ld (#0x3000),a
    ld a,(#0xd6da)
    or a
    jr z,02107$
#if !CENTERED
    srl a
    rr l
#endif
    ld h,a
    ld a,#50
    ld (#0x2000),a
    ld c,(hl)
    jr 02108$
02107$:
    ld a,l
    and #252
    rrca
    rrca
    ld c,a
02108$:
#else
    and #252
    rrca
    rrca
    ld c,a
    di
    ld a,#1
    ld (#0x3000),a
#endif
    ld a,(#0xd6d4)
    ld (#0x2000),a
    ld a,(#0xd6e0)
    ld b,a
    ld a,c
    sub b
    and #63
    ld b,a
    ld a,(#0xd6e1)
    cp b
    jr c,02102$
    jr z,02102$
    ; Within the replacement arc, read an unpacked little-endian ID.
    ld a,(#0xd6e2)
    ld l,a
    ld a,(#0xd6e3)
    ld h,a
    ld c,b
    ld b,#0
    add hl,bc
    add hl,bc
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    jr 02105$
02102$:
    ; The first 64 bytes store low bytes. The next 32 store two
    ; high nibbles apiece. Use the low bit of the bearing to select.
    ld a,(#0xd6d8)
    ld l,a
    ld a,(#0xd6d9)
    ld h,a
    push hl
    ld b,#0
    add hl,bc
    ld a,(hl)
    pop hl
    push af
    srl c
    push af
    set 6,c
    add hl,bc
    pop af
    ld a,(hl)
    jr nc,02104$
    swap a
02104$:
    and #15
    ld h,a
    pop af
    ld l,a
02105$:
    add hl,hl
    add hl,hl
    set 6,h
    ld a,#49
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
    ld a,e
    cp #80
    jp nz,0xd603
    ret
__endasm;
}
