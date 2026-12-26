/* Input DE points at the cut position (1..7) in D7A0+4*x.
   Look up the original material pair only when the two span IDs differ.
   The fallback is the center pass, including its texture phase and flips. */
#pragma bank 255
void compose(void) __naked {
__asm
    ld a,(de)
    add #0x5e
    ld (#0xd4a0),a
    ld a,e
    sub #160
    ld l,a
    rrca
    rrca
    ld e,a
    ld d,#0xd0
    ld a,l
    ld (#0xd4a1),a
    ld a,(#0xd4a0)
    cp #0x63
    jr nc,02921$
    ld a,#1
    jr 02922$
02921$:
    xor a
02922$:
    ld (#0xd4a2),a

    .macro span offset, page, count, ?next, ?skip, ?loop, ?same
        ld a,(#0xd4a1)
        add #offset
        ld l,a
        ld h,#0xd7
        ld b,(hl)
        add #80
        ld l,a
        ld c,(hl)
        ld a,b
        cp c
        jr nz,next
        ld a,e
        add #(32*count)
        ld e,a
        jr skip
next:
        ld a,(#0xd4a2)
        or a
        jr z,same
        ld a,b
        ld b,c
        ld c,a
same:
        ld h,#page
loop:
        ld l,b
        ld a,(hl)
        ld l,c
        cp (hl)
        call nz,choose
        inc h
        ld a,e
        add #32
        ld e,a
        ld a,h
        cp #(page+count)
        jr nz,loop
skip:
    .endm
    span 0, 0x50, 5
    ; The second span crosses the 256-byte screen page. Split it.
    span 1, 0x55, 3
    inc d
    span 1, 0x58, 1
    span 2, 0x59, 5
    ret
choose:
    push hl
    push bc
    ld b,(hl)
    ld l,a
    ld h,#0x5e
    ld a,(hl)
    swap a
    ld l,b
    or (hl)
    ld l,a
    ld a,(#0xd4a0)
    ld h,a
    ld a,(hl)
    or a
    jr z,02924$
    ld l,a
    ld h,#0x66
    ld a,(hl)
    ld (de),a
    inc h
    ld a,(hl)
    set 1,d
    ld (de),a
    res 1,d
02924$:
    pop bc
    pop hl
    ret
__endasm;
}
