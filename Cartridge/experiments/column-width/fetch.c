/* Execute in WRAM while mapping 9-bit ROM banks. The original record
   decoder handles 12-bit packed indices and door patches for both runs. */
#pragma bank 255
void fetch(void) __naked {
__asm
    ld de,#0xd700
02100$:
    ld a,e
    di
    ld a,#1
    ld (#0x3000),a
    ld a,#228
    ld (#0x2000),a
    call 0x5e00
    push bc
    call 02111$
    pop bc
    ld a,b
    cp c
    jr z,02112$
    ld c,b
    ld a,e
    add #76
    ld e,a
    di
    ld a,#1
    ld (#0x3000),a
    call 02111$
    ld a,e
    sub #80
    ld e,a
02112$:
    ld a,e
    cp #80
    jp nz,02100$
    ret
02111$:
    RECORD_DECODE
    ret
__endasm;
}
