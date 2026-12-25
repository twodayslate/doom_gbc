"""Compressed floor layer in the router's own bank, independent of columns."""

SIZE = 28
PERIOD = SIZE * 2
START = 0x6340


def assembly():
    # 33 orientations, plus 56 positions in the translation period. Store
    # right-reflected views in reverse order with the hardware X flip toggled.
    loop = []
    for flip in (0, 32):
        if flip:
            loop.append("01895$:")
        for row in range(4):
            label = 2000 + flip + 2 * row
            addr = 0xD140 + row * 32 + (19 if flip else 0)
            loop.append(f"""
        ld de,#{addr}
        ld b,#20
{label:05d}$:
        ld a,(de)
        inc a
        jr nz,{label + 1:05d}$
        ld a,(hl)
        or #96
        ld (de),a
        inc d
        inc d
        ld a,(hl)
        and #96
        xor #{flip + 13}
        ld (de),a
        dec d
        dec d
{label + 1:05d}$:
        inc hl
        {"dec" if flip else "inc"} e
        dec b
        jr nz,{label:05d}$""")
        loop.append("        xor a\n        ret")
    return f"""
        call 0xd600
        ld a,(#0xc197)
        cp #192
        jr nz,01891$
        ld a,(#0xc182)
        cp #64
        jr nz,01891$
        ld a,(#0xc183)
        cp #7
        jr nz,01891$
        ; 1408..1647 map onto a repeating longitudinal ground texture.
        ld a,(#0xc184)
        sub #128
01892$:
        cp #{PERIOD}
        jr c,01893$
        sub #{PERIOD}
        jr 01892$
01893$:
        add #33
        ld c,#0
        jr 01894$
01891$:
        ld a,(#0xc197)
        and #63
        ld c,#0
        cp #33
        jr c,01894$
        ld c,#1
        cpl
        add #65
01894$:
        ld l,a
        ld h,#0
        add hl,hl
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        ld de,#{START}
        add hl,de
        ld a,c
        or a
        jp nz,01895$
""" + "\n".join(loop)
