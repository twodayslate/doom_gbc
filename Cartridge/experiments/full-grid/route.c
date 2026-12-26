#pragma bank 255
void route(void) __naked {
__asm
    ; Other missions, map mode and moving or moved floors render live.
    GUARDS
    ld a,(#0xd525)
    cp #128
    jr nz,02481$
    PREPARE
02481$:
    ; The live renderer replaces this kernel in the same WRAM buffer.
    ld hl,#0xd600
    ld a,(hl+)
    cp #0x11
    jr nz,02487$
    ld a,(hl+)
    or a
    jr nz,02487$
    ld a,(hl+)
    cp #0xd7
    jr nz,02487$
    ld a,(hl)
    cp #0x7b
    jr z,02488$
02487$:
    ld hl,#0x5b00
    ld de,#0xd600
    ld b,#KERNEL
02482$:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,02482$
    ld hl,#0x67c0
    ld e,#0xc0
    ld b,#20
02483$:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,02483$
02488$:
    ; 37 by 23 directory of 8 by 8 cell blocks.
    ld a,(#0xc184)
    add a
    ld a,(#0xc185)
    rla
    cp #23
    jp nc,02499$
    ld l,a
    ld h,#0
    ld c,l
    ld b,h
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,bc
    add hl,hl
    add hl,hl
    add hl,bc
    ld a,(#0xc182)
    add a
    ld a,(#0xc183)
    rla
    cp #37
    jp nc,02499$
    ld c,a
    add hl,bc
    add hl,hl
    ld bc,#0x5c00
    add hl,bc
    ld a,(hl+)
    or a
    jp z,02499$
    ld b,a
    ld h,(hl)
    ld a,(#0xc184)
    add a
    and #224
    ld l,a
    ld a,(#0xc182)
    rrca
    rrca
    and #28
    or l
    ld l,a
    ld de,#0xd6d4
    call READ
    ld a,(#0xd6d4)
    or a
    jp z,02499$
    ld a,(#0xd6d7)
    ld b,a
    ld a,(#0xd6d5)
    ld l,a
    ld a,(#0xd6d6)
    ld h,a
    bit 7,b
    jr z,02442$
    ; Choose one of four subcells. Stride includes door metadata.
    ld de,#96
    ld a,b
    and #15
    jr z,02440$
    ld e,#100
    bit 4,b
    jr z,02439$
    ld e,#104
02439$:
    bit 6,b
    jr z,02440$
    ld e,#128
02440$:
    ld a,(#0xc182)
    and #8
    jr z,02441$
    add hl,de
02441$:
    ld a,(#0xc184)
    and #8
    jr z,02442$
    add hl,de
    add hl,de
02442$:
    ld a,l
    ld (#0xd6d8),a
    ld a,h
    ld (#0xd6d9),a
    xor a
    ld (#0xd6e1),a
    ld a,b
    and #15
    jp z,02445$
    ; C is the header offset, D is 255 until a changed sector is found.
    ld c,#96
    ld d,#255
    SHUTTERS
    ld a,d
    cp #255
    jp z,02445$
    ; An open door may reveal another door hidden in the base view.
    ld e,#0
    MULTIPLE
    ld a,e
    cp #2
    jp nc,02499$
    ld c,d
    ld b,#0
    add hl,bc
    ld a,(#0xd6d4)
    ld b,a
    ld de,#0xd6e0
    call READ
02445$:
    call 0xd600
    jp 0x6400
02499$:
    FALLBACK
__endasm;
}
