/* One profile ID per direction, with a separate occlusion byte. Use
   representative end profiles when more than two meet inside a tile. */
#pragma bank 255
void sweep(void) __naked {
__asm
    push de
    ld h,#0
    ld l,e
#if SUB == 1
    srl l
#endif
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
    ld h,#0
    ld a,(#0xc197)
    add a
    rl h
    add a
    rl h
    ld (#0xd4a4),a
    ld a,h
    ld (#0xd4a5),a
    .macro ray
        ld a,(#0xd4a4)
        ld l,a
        ld a,(bc)
        inc bc
        add l
        ld l,a
        ld a,(#0xd4a5)
        ld h,a
        ld a,(bc)
        inc bc
        adc h
        and #3
        or #0x4c
        ld h,a
        ld a,(hl)
        ld (de),a
        inc e
    .endm
    .rept HALF
        ray
    .endm
    ray
    ld a,h
    add #4
    ld h,a
    ld a,(hl)
    ld (#0xd4a6),a
    .rept AFTER
        ray
    .endm
    ld a,e
    sub #SUB
    ld h,d
    ld l,a
    ld b,(hl)
    dec e
    ld a,(de)
    ld c,a
    cp b
    jr nz,03010$
    ; In the uniform case, keep the center even for a thin occluder
    ; between two matching end profiles.
    ld a,l
    add #HALF
    ld l,a
    ld b,(hl)
    ld c,b
    ld a,#8
    jr 03012$
03010$:
    ; Each endpoint vote counts twice. Third profiles divide their
    ; width between the two sides. Round a half pixel to the left.
    ld d,#0
    .macro vote ?other,?next
        ld a,(hl+)
        cp b
        jr nz,other
        inc d
        inc d
        jr next
other:
        cp c
        jr z,next
        inc d
next:
    .endm
    .rept SUB
        vote
    .endm
    ld a,d
#if SUB == 1
    add a
    add a
#endif
#if SUB == 2
    add a
#endif
#if SUB == 8
    inc a
    srl a
#endif
03012$:
    pop de
    ld h,d
    ld l,e
    ; E may already have bit 5 set. Add the offset arithmetically.
    push af
    ld a,e
    add #160
    ld l,a
    pop af
    ld (hl),a
    cp #5
    jr nc,03014$
    ld a,b
    ld b,c
    ld c,a
03014$:
    ld a,e
    add #80
    ld l,a
    ld a,c
    ld (hl+),a
    ld (hl+),a
    ld (hl),a
    ld a,b
    .rept 3
        ld (de),a
        inc e
    .endm
    ld a,(#0xd4a6)
    ld (de),a
    inc e
    ret
__endasm;
}
