/* Restore one visible column in the selected MBC5 data bank.
   Each link gives a 14-cell pattern pointer, range / 4 and floor records.
   WRAM bank 7 holds occlusion data. Preserve the caller's page and index. */
#pragma bank 255
void decode(void) __naked {
__asm
    ; On the first column HL points at the view link vector.
    ld a,c
    or a
    jr nz,01001$
    ld a,(hl+)
    ld h,(hl)
    ld l,a
01001$:
    ld a,(hl+)
    ld d,(hl)
    inc hl
    push hl
    ld l,a
    ld h,d
    ld a,(hl+)
    ld b,(hl)
    inc hl
    push hl
    ld l,a
    ld h,b
    ld d,#0xd0
    ld e,c
    ; Each code is an index into parallel tile and attribute tables.
    push bc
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
    pop hl
    ld a,c
    add a
    add a
    add #0xb8
    ld e,a
    adc #0xc1
    sub e
    ld d,a
    ld a,(hl+)
    ld b,a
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
    ld a,(hl+)
    or a
    jr z,01003$
    push bc
    ld b,a
    ldh a,(#0x70)
    push af
    ld a,#7
    ldh (#0x70),a
    ld a,c
    add #0xc0
    ld e,a
    ld d,#0xd3
    ld a,b
    ld (de),a
    ld a,#1
    ld (#0xce04),a
    ld a,c
    add a
    add a
    add a
    ld c,a
    add a
    add #0x80
    ld e,a
    ; The offset is 16*x+128 and wraps at x=8.
    ld d,#0xd2
    ld a,c
    cp #64
    jr c,01008$
    inc d
01008$:
    ld a,c
    add #0x40
    ld c,a
01002$:
    push de
    ld e,c
    ld d,#0xd5
    ld a,(hl+)
    ld (de),a
    pop de
    inc c
    ld a,(hl+)
    ld (de),a
    inc de
    ld a,(hl+)
    ld (de),a
    inc de
    dec b
    jr nz,01002$
    pop af
    ldh (#0x70),a
    pop bc
01003$:
    pop hl
    ret
__endasm;
}
