/* Four short, interrupt-bounded reads. Each group contains three pairs
   of bearings. Decode the range index during the copy so the column
   loop can read both profile and range without switchable ROM access. */
#pragma bank 255
void pair_fetch(void) __naked {
__asm
    ld a,l
    and #128
    ld c,a
    ld a,l
    and #127
    srl a
    ld e,#0x80
    jr nc,01100$
    ld e,#0x7e
01100$:
    ld d,a
    add a
    add d
    or c
    ld l,a
    ld d,#0xd6
01101$:
    di
    ld a,#1
    ld (#0x3000),a
    ld a,b
    ld (#0x2000),a
    push bc
    ld b,#3
01102$:
    ld a,(hl+)
    ld (de),a
    inc e
    and #240
    ld c,a
    ld a,(hl)
    and #15
    or c
    ld (de),a
    inc e
    ld a,(hl+)
    swap a
    and #15
    ld c,a
    ld a,(hl+)
    ld (de),a
    inc e
    and #240
    or c
    ld (de),a
    inc e
    ld a,l
    and #127
    cp #120
    jr nz,01103$
    ld a,l
    sub #120
    ld l,a
01103$:
    dec b
    jr nz,01102$
    pop bc
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    ld a,e
    cp #0xaa
    jr c,01101$
    ret
__endasm;
}
