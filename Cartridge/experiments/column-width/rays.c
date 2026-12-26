/* At most two stored bearings can contribute to an eight-pixel tile.
   Sample every subcolumn first, then reduce the run to an ordered pair.
   E = tile index * 4. D400 holds 20 rows of up to 8 sampled bearings. */
#pragma bank 255
void rays(void) __naked {
__asm
    push de
    ld h,#0
    ld l,e
#if SUB > 2
    add hl,hl
#endif
#if SUB > 4
    add hl,hl
#endif
    ld bc,#0x5c00
    add hl,bc
    ld c,l
    ld b,h
    sla e
    ld d,#0xd4
    ld a,(#0xd6da)
    or a
    jr nz,02801$
    ld a,#0x44
02801$:
    add a
    sub #0x36
    ld h,a
    ; BC points at (whole angle, fractional part) for each ray.
    ; The fractional table is biased by 128 so ADD sets carry at the
    ; next panorama bin. ADC handles wraparound before masking.
    .rept SUB
        ld a,(#0xc197)
        ld l,a
        ld a,(bc)
        inc bc
        add l
        ld l,a
        ld a,(bc)
        inc bc
        add (hl)
        inc h
        ld a,(hl)
        adc #0
        and #63
        dec h
        ld (de),a
        inc e
    .endm
    ld a,e
    sub #SUB
    ld l,a
    ld h,d
    ld a,(hl+)
    ld b,a
    ld c,#8
    .macro count_right ?left
        ld a,(hl+)
        cp b
        jr z,left
        .rept STEP
            dec c
        .endm
left:
    .endm
    .rept REST
        count_right
    .endm
    ; A = right, B = left, C = left width. Keep the majority record
    ; first for the existing sprite depth, clip and material logic.
    pop de
    ld h,d
    ld l,e
    set 7,l
    push af
    ld a,l
    add #32
    ld l,a
    ld (hl),c
    ld a,c
    cp #5
    jr c,02802$
    pop af
    ld c,b
    ld b,a
    ret
02802$:
    pop af
    ld c,a
    ret
__endasm;
}
