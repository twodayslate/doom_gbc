"""Hand-authored four-ink material tiles for the narrow panorama."""

import sys
import numpy as np
from geometry import (
    OUT,
    FLOOR,
    CEIL,
    WATER,
    POST,
    SHADOW_POST,
    STEEL,
    OVER,
    STEP,
    DOOR,
    LAMP,
    SIDE,
    DARK,
    ACID,
)
import build
import paint
import framing
import compile_views as link

# The eighteen spare GBC patterns in the Fast Play bank. The existing
# game palettes and all tiles used by other rooms remain unchanged.
TILES = [
    # 110,111  ceiling plates and distant grooves
    "10111111 10111111 10111111 11011111 11011111 11011111 11011111 00000000",
    "11101111 11101111 11101111 11101111 11110111 11110111 11110111 11110111",
    # 112,113  deck, transition at far edge
    "11111100 11110011 11001111 00111111 11111111 11111111 11111111 11111111",
    "00000000 00000111 11111111 11111111 00111111 11001111 11110011 11111100",
    # 114,115  basin and rear trim
    "11111111 11111111 11111111 11111111 11111111 11111111 11112111 11111111",
    "00000000 11111111 11111111 00000000 11111111 11111111 11111111 11111111",
    # 116,117  inward light and side shadow on ribbed columns
    "11222223 11222222 11221222 11222222 11222223 11222222 11222222 11222222",
    "01111222 01111222 01111222 01111222 01111222 01111212 01111222 01111222",
    # 118,119  concrete foot and split at mid-height
    "11222222 11222222 11222222 11222222 11222222 11111111 01111111 00000000",
    "11222222 11222222 11222222 11111111 01221121 11222222 11221222 11222222",
    # 120,121  warm walls with dark recesses, narrow terminal housing
    "22222221 22222221 22222221 22222221 22222221 22222221 11111110 00000000",
    "00000000 11111110 00000000 00000000 01110110 00000000 11111111 00000000",
    # 122,123  equipment lights and deep wall
    "00000000 01111110 00000000 00200000 00000000 11111111 00000000 00000000",
    "00000000 11111110 11111110 11111110 01111110 01111110 01111110 00000000",
    # 124,125  door facing and light strips
    "22222221 22222221 22222222 22222222 22222222 22222221 22222221 22222221",
    "11111111 11111111 22222222 22222222 33333333 33333333 33333333 33333333",
    # 126,127  illuminated panel inserts and a strip of shallow water
    "01111110 02222220 02232220 02222220 02222220 02222220 01111110 00000000",
    "11111111 11111111 11111111 11111111 11111111 11111111 00000000 00000000",
]


def install(img):
    assert len(TILES) == 18 and all(
        len(p.split()) == 8 and all(len(r) == 8 for r in p.split()) for p in TILES
    )
    p = img.index(paint.colors())
    art = bytes(
        sum((int(v) >> plane & 1) << (7 - i) for i, v in enumerate(row))
        for t in TILES
        for row in t.split()
        for plane in (0, 1)
    )
    img[p : p + 288] = art


WARM, GRAY, BLUE, SLATE = 9, 10, 11, 13


def surface(raw, y):
    a, b = raw[y]
    if a == b == CEIL:
        return (110 if y == 0 else 111 if y == 1 else 16 if y == 2 else 14 if y == 3 else 0, SLATE)
    if a == b == FLOOR:
        if y > 0 and raw[y - 1, 1] == WATER and raw[y - 1, 0] != WATER:
            return 127, BLUE
        return (0 if y < 10 else 1 if y == 10 else 113 if y == 11 else 112, SLATE)
    if a == b == WATER:
        if y < 13 and raw[y + 1, 0] == FLOOR:
            return 127, BLUE
        return (114 if y % 2 == 0 else 16, BLUE)
    if a == WATER and b == FLOOR:
        return 127, BLUE
    if b == WATER:
        return (16 if a == STEP else 2, BLUE)
    if a == WATER:
        return 127, BLUE
    if a == STEP or b == STEP:
        return (115, WARM)
    if b == CEIL:
        return (14, SLATE)
    if a == CEIL:
        if b == OVER and y == 5:
            return 122, 8
        return (
            4 if b == POST else 2 if b in (SHADOW_POST, SIDE, DOOR, LAMP, STEEL) else 0,
            WARM if b in (POST, SHADOW_POST) else SLATE,
        )
    if b == FLOOR:
        return (
            28 if a in (POST, SIDE, LAMP) else 14,
            WARM if a in (POST, SHADOW_POST) else GRAY if a in (SIDE, LAMP) else SLATE,
        )
    if a in (POST, SHADOW_POST) or b in (POST, SHADOW_POST):
        if a == SHADOW_POST or b == SHADOW_POST:
            return (118 if y < 13 and raw[y + 1, 0] == FLOOR else 117), WARM
        return (
            118 if y < 13 and raw[y + 1, 0] not in (POST, SHADOW_POST) else 119 if y == 6 else 116,
            WARM,
        )
    if a == OVER or b == OVER:
        if y == 5:
            return 122, 8
        return (121 if y >= 4 else 123, SLATE)
    if a == DOOR:
        # Expose wide illuminated jambs when the gate fills the view.
        if (raw == DOOR).all():
            if y in (0, 13):
                return 84, GRAY
            if y in (1, 12):
                return 18, GRAY + (64 if y == 12 else 0)
            if y in (2, 11):
                return 83, GRAY
            if y in (6, 7):
                return 48, GRAY
        return 124, GRAY
    if a == LAMP:
        return 125, GRAY + (64 if y % 2 else 0)
    if a == DARK:
        return 0, SLATE
    if a == ACID:
        return 85, 8
    if a == STEEL:
        return (66 if y == 6 else 123, SLATE)
    if a == SIDE:
        return (126 if y in (5, 6) else 120, GRAY)
    return (120 if y % 4 == 0 else 66 if y in (6, 7) else 65, WARM)


# Mirror the ceiling and middle floor in pairs. Four consecutive bearings
# form a 32x16 diamond on the nearest two rows. Only the exact matching
# floor tiles are flipped. Leave walls, liquid, and hidden map cells alone.
def overlay(put):
    src = link.work / "mirror.c"
    layer = []
    for y, tile in [(0, 110), (1, 111), (11, 113), (12, 112), (13, 112)]:
        addr = 0xD000 + 32 * y
        label = f"{1220 + y:05d}$"
        apply = (
            "set 5,(hl)"
            if y < 12
            else (
                "ld a,(de)\n        ld (hl),a"
                if y == 12
                else "ld a,(de)\n        xor #64\n        ld (hl),a"
            )
        )
        layer.append(f"""
        ld h,#{addr >> 8}
        ld a,c
        add #{addr & 255}
        ld l,a
        ld a,(hl)
        cp #{tile}
        jr nz,{label}
        inc h
        inc h
        {apply}
{label}:
""")
        if y == 11:
            layer.append("01218$:\n")
    src.write_text(
        """
#pragma bank 255
void mirror(void) __naked {
__asm
    ld a,(#0xc197)
    ld b,a
    add a
    add a
    add b
    and #48
    swap a
    xor #2
    add #232
    ld e,a
    ld d,#0x59
    ld c,#0
01219$:
    ld a,e
    and #3
    dec a
    cp #2
    jr nc,01216$
    ld h,#0xd0
    ld l,c
    ld a,(hl)
    cp #110
    jr nz,01215$
    ld (hl),#81
01215$:
    ld a,c
    add #32
    ld l,a
    ld a,(hl)
    cp #111
    jr nz,01216$
    ld (hl),#16
01216$:
    bit 0,e
    jr z,01218$
    """
        + "".join(layer)
        + """
    inc e
    inc c
    ld a,c
    cp #21
    jp c,01219$
    xor a
    ret
__endasm;
}
"""
    )
    obj = link.compile_code(src, 0x5920)
    assert len(obj) <= 200
    put(255, 0x5920, obj)
    put(255, 0x59E8, bytes([109, 13, 45, 77]) * 6)
    return len(obj) + 24


if __name__ == "__main__":
    if "--bake" in sys.argv:
        framing.sample(True)
    framing.prepare(surface)
    build.build(
        "shaded",
        80,
        False,
        np.load(OUT / "shaded-source.npz"),
        scroll=True,
        full=True,
        art=sys.modules[__name__],
    )
