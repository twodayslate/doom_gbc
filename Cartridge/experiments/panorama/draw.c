/* HL runs across twenty (profile, range/4) pairs at D680. The last two
   bytes of each profile encode a near lip for live sprite clipping. */
#pragma bank 255
void columns(void) __naked {
__asm
    ld hl,#0xd680
    ld c,#0
01000$:
    ld a,(hl+)
    ld b,(hl)
    inc hl
    push hl
    push bc
    swap a
    ld e,a
    and #15
    add #0x6c
    ld h,a
    ld a,e
    and #240
    ld l,a
    ld d,#0xd0
    ld e,c
    ld b,#0x7e
    .macro two_rows
    ld a,(hl+)
    ld c,a
    ld a,(bc)
    ld (de),a
    inc d
    inc d
    inc b
    ld a,(bc)
    ld (de),a
    set 5,e
    ld a,(hl+)
    ld c,a
    ld a,(bc)
    ld (de),a
    dec d
    dec d
    dec b
    ld a,(bc)
    ld (de),a
    .endm
    .macro next_rows
    ld a,e
    add #32
    ld e,a
    .endm
    two_rows
    next_rows
    two_rows
    next_rows
    two_rows
    next_rows
    two_rows
    next_rows
    inc d
    two_rows
    next_rows
    two_rows
    next_rows
    two_rows
    pop bc
    ; Approximate cos(angle) in four bands for depth-tested objects.
    ld a,c
    cp #10
    jr c,01001$
    cpl
    add #20
01001$:
    cp #7
    jr nc,01004$
    cp #4
    jr nc,01002$
    cp #2
    jr nc,01003$
    ld a,b
    srl a
    ld e,a
    srl a
    srl a
    add e
    ld b,a
    jr 01004$
01002$:
    ld a,b
    srl a
    srl a
    srl a
    ld e,a
    ld a,b
    sub e
    ld b,a
    jr 01004$
01003$:
    ld a,b
    srl a
    srl a
    ld e,a
    ld a,b
    sub e
    ld b,a
01004$:
    ld a,c
    add a
    add a
    add #0xb8
    ld e,a
    adc #0xc1
    sub e
    ld d,a
    .rept 2
        ld a,b
        add a
        add a
        ld (de),a
        inc de
        ld a,b
        rlca
        rlca
        and #3
        ld (de),a
        inc de
    .endm
    ld a,(hl+)
    or a
    jr z,01007$
    ld b,a
    ld a,(hl)
    ld l,a
    ldh a,(#0x70)
    push af
    ld a,#7
    ldh (#0x70),a
    ld a,c
    add #0xc0
    ld e,a
    ld d,#0xd3
    ld a,#1
    ld (de),a
    ld (#0xce04),a
    ld a,c
    add a
    add a
    add a
    ld h,a
    add #0x40
    ld e,a
    ld d,#0xd5
    ld a,b
    and #128
    rlca
    add #127
    ld (de),a
    ld a,h
    add a
    add #0x80
    ld e,a
    ld d,#0xd2
    ld a,h
    cp #64
    jr c,01006$
    inc d
01006$:
    ld a,l
    ld (de),a
    inc e
    ld a,b
    and #127
    ld (de),a
    pop af
    ldh (#0x70),a
01007$:
    pop hl
    inc c
    ld a,c
    cp #20
    jp nz,01000$
    ld a,#1
    ld (#0xd1bc),a
    xor a
    ret
__endasm;
}
