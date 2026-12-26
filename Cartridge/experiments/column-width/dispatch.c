#pragma bank 255
void dispatch(void) __naked {
__asm
    ld de,#0xd7a0
02910$:
    ld a,(de)
    cp #8
    jr z,02915$
    push de
    di
    ld a,#1
    ld (#0x3000),a
    ld a,#3
    ld (#0x2000),a
    call 0x6800
    xor a
    ld (#0x3000),a
    dec a
    ld (#0x2000),a
    ei
    pop de
02915$:
    inc e
    inc e
    inc e
    inc e
    ld a,e
    cp #0xf0
    jr nz,02910$
    ret
__endasm;
}
