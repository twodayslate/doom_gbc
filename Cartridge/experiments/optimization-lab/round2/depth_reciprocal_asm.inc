uint16_t reciprocal_asm(void) NAKED {
 __asm
        ld hl,#0xc120
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        ld h,b
        ld l,c
        add hl,hl
        add hl,hl
        add hl,bc
        ld d,h
        ld e,l
        ld b,h
        ld c,l
        srl b
        rr c
        srl b
        rr c
        srl b
        rr c
        ld hl,#0xc122
        ld a,c
        sub (hl)
        inc hl
        ld a,b
        sbc (hl)
        jr c,58101$
        ld bc,#0x8000
        ret
58101$:
        ; N=P5<<12. Its low byte is zero; store the other three.
        ld a,e
        swap a
        and #0xf0
        ld (#0xaf29),a
        ld a,e
        swap a
        and #0x0f
        ld c,a
        ld a,d
        swap a
        and #0xf0
        or c
        ld (#0xaf2a),a
        ld a,d
        swap a
        and #0x0f
        ld (#0xaf2b),a
        ld hl,#0xc124
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        call _multiply_u16
        ld a,(#0xc126)
        cp #16
        jr c,58102$
        ld b,d
        ld c,e
        ld de,#0
        sub #16
        jr 58103$
58102$:
        cp #8
        jr c,58103$
        ld c,b
        ld b,e
        ld e,d
        ld d,#0
        sub #8
58103$:
        or a
        jr z,58105$
58104$:
        srl d
        rr e
        rr b
        rr c
        dec a
        jr nz,58104$
58105$:
        push bc
        ld d,b
        ld e,c
        inc de
        ld hl,#0xc122
        ld a,(hl+)
        ld c,a
        ld b,(hl)
        call _multiply_u16
        ; q is an underestimate by at most one. Increment exactly when
        ; (q+1)*D <= N, including the equality case.
        xor a
        sub c
        ld a,(#0xaf29)
        sbc b
        ld a,(#0xaf2a)
        sbc e
        ld a,(#0xaf2b)
        sbc d
        pop bc
        jr c,58106$
        inc bc
58106$:
        ld a,b
        or c
        ret nz
        inc bc
        ret
 __endasm;
}
