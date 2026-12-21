#ifndef COMBAT_DOT_H
#define COMBAT_DOT_H
/* SRAM0 BA00/BE00: existing quarter squares indexed from -511 to 511.
   Split each signed coordinate into 64*high + low. Add the low products
   before shifting to preserve the final bit, including negative slopes.
   No SRAM or WRAM bank changes within this routine. */
static int16_t combat_dot(int16_t x,int8_t c,int16_t y,int8_t sn) NAKED {
    x; c; y; sn;
    __asm
        ; Two deltas in [-256,255] and two coefficients in [-64,64].
        ; The actual camera pair has |cos|+|sin| <= 91. Products and
        ; their sum fit signed 16 bits, even across the 255/256 seam.
        ld c,a
        ld a,d
        inc a
        cp #2
        jr nc,49803$
        ldhl sp,#3
        ld a,(hl)
        inc a
        cp #2
        jr nc,49803$
        ld a,c
        call 49801$
        push bc
        ldhl sp,#4
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl)
        call 49801$
        pop hl
        add hl,bc
        ; BC = signed HL >> 6. Shift the high byte arithmetically
        ; before retaining bits 6..13 of the full accumulator.
        ld a,h
        rlca
        rlca
        and #3
        bit 7,h
        jr z,49804$
        or #0xfc
49804$:
        ld b,a
        add hl,hl
        add hl,hl
        ld c,h
        pop hl
        add sp,#3
        jp (hl)
49803$:
        ld a,c
        call 49800$
        push bc
        push de
        ldhl sp,#6
        ld a,(hl+)
        ld e,a
        ld a,(hl+)
        ld d,a
        ld a,(hl)
        call 49800$
        pop hl
        add hl,de
        ; Arithmetic right shift of the signed low sum by six.
        add hl,hl
        add hl,hl
        ld l,h
        ld a,h
        add a
        sbc a,a
        ld h,a
        add hl,bc
        pop bc
        add hl,bc
        ld b,h
        ld c,l
        pop hl
        add sp,#3
        jp (hl)
49800$:
        ; DE = signed coordinate, A = coefficient in -64..64.
        push af
        push de
        ld h,d
        ld l,e
        add hl,hl
        add hl,hl
        ld e,h
        ld b,a
        ld a,h
        add a
        sbc a,a
        ld d,a
        ld a,b
        call 49801$
        pop de
        pop af
        push bc
        ld b,a
        ld a,e
        and #63
        ld e,a
        ld d,#0
        ld a,b
        call 49801$
        ld e,c
        ld d,b
        pop bc
        ret
49801$:
        ld l,a
        add a
        sbc a,a
        ld h,a
        push hl
        add hl,de
        ld a,h
        add #0xba
        ld h,a
        ld c,(hl)
        .rept 4
            inc h
        .endm
        ld b,(hl)
        pop hl
        ld a,e
        sub l
        ld l,a
        ld a,d
        sbc h
        add #0xba
        ld h,a
        ld a,c
        sub (hl)
        ld c,a
        .rept 4
            inc h
        .endm
        ld a,b
        sbc (hl)
        ld b,a
        ret
    __endasm;
}
#endif
