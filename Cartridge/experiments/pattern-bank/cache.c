/* Each column nominates one mixed tile. Resolve conflicting requests
   deterministically before touching VRAM. The two display pages own
   disjoint sets of four slots. Tile 119 stores eight little-endian tags
   and is invalidated by the normal level-art upload. */
#pragma bank 255
void detail(void) __naked {
__asm
    ld hl,#0xd6e0
    xor a
    .rept 8
        ld (hl+),a
    .endm
    ld de,#0xd704
    ld h,#0xd6
02300$:
    ld a,(de)
    or a
    jr z,02301$
    ld b,a
    inc e
    ld a,(de)
    dec e
    and #3
    add a
    add #0xe0
    ld l,a
    ld a,(hl)
    cp b
    jr nc,02301$
    ld a,b
    ld (hl+),a
    ld (hl),e
02301$:
    ld a,e
    add #8
    ld e,a
    cp #164
    jr nz,02300$

    ldh a,(#0x4f)
    push af
    ld a,#1
    ldh (#0x4f),a
    ldh a,(#0x40)
    and #8
    rrca
    add #120
    ld (#0xd6ed),a
    ld de,#0xd6e0
02302$:
    ld a,(de)
    inc e
    or a
    jr z,02306$
    ld a,(de)
    inc a
    ld l,a
    ld h,#0xd7
    ld a,(hl+)
    ld c,a
    ld b,(hl)
    push de
    ld a,e
    sub #0xe1
    rrca
    ld e,a
    ld a,(#0xd6ed)
    add e
    ld d,a
#if REUSE
    add a
    sub #128
    ld l,a
    ld h,#0x97
    ; This access uses mode 0 or 1. Even if HBlank is about to end,
    ; the following OAM search still permits CPU access to VRAM.
    di
02303$:
    ldh a,(#0x41)
    and #2
    jr nz,02303$
    ld a,(hl+)
    cp c
    jr nz,02304$
    ld a,(hl)
    cp b
    jr z,02305$
02304$:
    ld (hl),b
    dec l
    ld (hl),c
    ei
#endif
    ld a,d
    call UPLOAD
02305$:
    ei
    pop de
02306$:
    inc e
    ld a,e
    cp #0xe8
    jr nz,02302$
    pop af
    ldh (#0x4f),a

    ; Repeated uses of the same ID reuse the winning slot. Losing tiles
    ; retain the ordinary span output, including its palette and flips.
    ld de,#0xd704
02307$:
    ld a,(de)
    or a
    jr z,02309$
    push de
    inc e
    ld a,(de)
    ld c,a
    inc e
    ld a,(de)
    ld b,a
    ld a,c
    and #3
    add a
    add #0xe1
    ld l,a
    ld h,#0xd6
    ld l,(hl)
    ld h,#0xd7
    inc l
    ld a,(hl+)
    cp c
    jr nz,02308$
    ld a,(hl)
    cp b
    jr nz,02308$
    ld a,e
    rrca
    rrca
    rrca
    and #31
    ld l,a
    inc e
    ld a,(de)
    ld b,a
    and #0xf0
    add a
    ld h,#0xd0
    jr nc,02310$
    inc h
02310$:
    or l
    ld l,a
    ld a,c
    and #3
    ld c,a
    ld a,(#0xd6ed)
    add c
    ld (hl),a
    set 1,h
    ld a,b
    and #15
    ld (hl),a
02308$:
    pop de
02309$:
    ld a,e
    add #8
    ld e,a
    cp #164
    jr nz,02307$
    ret
__endasm;
}
