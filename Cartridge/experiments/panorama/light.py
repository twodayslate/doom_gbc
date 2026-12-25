"""Decorate only full grey ceiling and deck tiles. The repeating panel strips
are addressed in panoramic space so their azimuth remains fixed on turns."""

import compile_views as link
from paint import colors
import numpy as np


def shapes(img, trim=False):
    p = img.index(colors())

    def tile(k, grid):
        addr = p + 16 * (k - 110)
        b = bytes(
            sum(((int(x) >> n) & 1) << (7 - i) for i, x in enumerate(row))
            for row in grid
            for n in (0, 1)
        )
        img[addr : addr + 16] = b

    tile(
        112,
        [
            "00000000",
            "22222222",
            "33333333",
            "33333333",
            "33333333",
            "22222222",
            "00000000",
            "11111111",
        ],
    )
    tile(
        122,
        [
            "11111111",
            "11111111",
            "11111111",
            "00000000",
            "33333333",
            "22222222",
            "00000000",
            "11111111",
        ],
    )
    if trim:
        # Keep the deck texture low contrast and break up the solid overhead grille.
        tile(
            115,
            [
                "00000000",
                "21111111",
                "21111111",
                "21111111",
                "21111111",
                "21111111",
                "21111111",
                "11111111",
            ],
        )
        tile(
            112,
            [
                "11111111",
                "00000000",
                "22222222",
                "33333333",
                "22222222",
                "00000000",
                "11111111",
                "11111111",
            ],
        )
        tile(
            122,
            [
                "11111111",
                "11111111",
                "11111111",
                "11111111",
                "20000000",
                "12222222",
                "11111111",
                "11111111",
            ],
        )
        for n in range(5):
            src = np.ones((8, 8), int)
            if n == 1:
                src[2, ::4] = 2
            if n == 3:
                src[6] = 0
                src[7] = 2
            if n in (0, 2, 4):
                y = (n + 3) % 7
                src[y, 1 : 2 + n // 2] = 2
                if n == 4:
                    src[y - 1, 1:4] = 0
            tile(123 + n, src)
        return
    # One signed slope, three phases and their hardware reflections.
    for idx in range(5):
        src = np.ones((8, 8), int)
        if idx == 2:
            src[6] = 0
            src[7] = 2
        for y in range(8):
            x = (y + idx * 8) // 2 % 8
            src[y, x] = 0
            if idx < 4 and x > 0 and y % 2 == 0:
                src[y, x - 1] = 2
        tile(123 + idx, src)


def table():
    # Index 0 means retain the requested source pattern.
    slots = []
    for y in [2, 4, 9, 10, 11, 12, 13]:
        row = [0] * 8
        if y == 2:
            row = [112, 0, 0, 0, 0, 0, 0, 112]
        elif y == 4:
            row = [0, 0, 122, 0, 0, 122, 0, 0]
        else:
            j = y - 9
            row[j // 2] = 123 + j
            row[7 - j // 2] = 128 + 123 + j
        slots.extend(row)
    return bytes(slots)


def asm():
    lines = [
        "#pragma bank 255",
        "void light(void) __naked {",
        "__asm",
        """
        ld a,(#0xc197)
        rrca
        rrca
        sub #10
        and #7
        ld c,a
        ld b,#0
01200$:
        ld h,#0x59
        ld a,c
        add #128
        ld l,a""",
    ]
    for i, (y, orig) in enumerate(
        [(2, 110), (4, 16), (9, 16), (10, 17), (11, 16), (12, 119), (13, 16)]
    ):
        addr = 0xD000 + y * 32
        skip = f"{1201 + i:05d}$"
        lines.append(f"""
        ld a,(hl)
        or a
        jr z,{skip}
        ld d,#{addr >> 8}
        ld a,b
        add #{addr & 255}
        ld e,a
        ld a,(de)
        cp #{orig}
        jr nz,{skip}
        inc d
        inc d
        ld a,(de)
        cp #13
        jr nz,{skip}
        ld a,(hl)
        and #128
        rrca
        rrca
        or #{10 if y < 5 else 13}
        ld (de),a
        dec d
        dec d
        ld a,(hl)
        and #127
        ld (de),a
{skip}:
        ld a,l
        add #8
        ld l,a""")
    lines.append("""
        inc c
        ld a,c
        and #7
        ld c,a
        inc b
        ld a,b
        cp #21
        jp nz,01200$
        xor a
        ret
__endasm;
}""")
    return "\n".join(lines) + "\n"


def add(put, img):
    src = link.work / "lamps.c"
    src.write_text(asm())
    data = link.compile_code(src, 0x5A70)
    assert len(data) <= 400
    put(255, 0x5A70, data)
    put(255, 0x5980, table())
    return len(data) + len(table())
