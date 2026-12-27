"""Procedural pressure doors. U runs along the face. Height starts at the seal."""

import numpy as np


def shutter():
    """A fixed service panel has a recessed pull and no activation lights."""
    y, x = np.indices((128, 128))
    x %= 64
    h = 127 - y
    ramp = np.maximum(0.0, 1.0 - abs(h - 34) / 36)
    grey = 85 + 70 * ramp + 9 * np.sin(x * np.pi / 4)
    grey[x % 8 == 0] -= 16
    grey[(h == 12) | (x == 2) | (x == 61)] = 54
    grey[(h == 11) | (x == 3)] = 158
    grey[(x >= 46) & (x < 54) & (h >= 18) & (h <= 37)] *= 0.72
    grey[(x == 52) & (h >= 18) & (h <= 37)] = 172
    rgb = np.repeat(grey[..., None], 3, axis=2)
    rgb[(x >= 47) & (x <= 50) & (h >= 23) & (h <= 29)] = (108, 78, 45)
    return rgb.astype("u1")


def reveal():
    """Recessed wall with a rolled steel lip at the end of each 64-unit panel."""
    y, x = np.indices((128, 128))
    s = x % 64
    finish = np.where((s >= 48)[..., None], (157, 156, 154), (125, 94, 63))
    # Anchor the channel to the end of the sidedef. The two facing walls
    # have opposite tangents, so their channel and shell must stay distinct.
    light = 1.0 + 0.055 * np.sin(s * 0.55)
    light[(y % 32 < 2) | (s == 47) | (s == 62)] *= 0.67
    light[(y % 32 == 2) | (s == 48) | (s == 61)] *= 1.19
    return (finish * light[..., None]).astype("u1")


def panel(narrow=False):
    """Make the metalwork and coverage channels for the offline projector."""
    row, u = np.indices((128, 128))
    h = 127 - row
    width = 64 if narrow else 128
    x = u % width
    edge = np.minimum(x, width - 1 - x)
    # Brushed steel outer shell, a raised rail at either end, and an
    # inset service hatch. Use asymmetric sections to make the face legible.
    luma = 108 + 5 * np.cos(x * 0.31) + 2 * np.sin(row * 2.3)
    luma += np.where(x < width // 2, -5, 3)
    luma[edge < 8] = 75
    luma[(edge == 1) | (edge == 7)] = 46
    luma[(edge == 2) | (edge == 8)] = 157

    def bevel(left, right, low, high, shade):
        inside = (x >= left) & (x <= right) & (h >= low) & (h <= high)
        luma[inside] += shade
        luma[inside & ((x == left) | (h == high))] = 53
        luma[inside & ((x == right) | (h == low))] = 148

    bevel(11, width - 12, 14, 81, -6)
    lamp_x = 20 if narrow else 36
    bevel(lamp_x - 7, lamp_x + 7, 39, 74, -24)
    if not narrow:
        bevel(58, 101, 24, 71, -12)
        for i in (28, 49):
            bevel(65, 94, i, i + 14, 11)
            luma[(x >= 70) & (x < 90) & (h == i + 4)] = 51
        luma[(x == 53) | (x == 105)] = 69
        luma[(x == 54) | (x == 106)] = 135
    else:
        bevel(31, 49, 23, 64, -16)
    # The lower flange travels with the door. Render one continuous band,
    # even when the neighboring sector has a different floor or ceiling.
    luma[h < 14] = 90
    luma[h == 13] = 154
    luma[(h == 12) | (h == 0)] = 42
    luma[h == 1] = 128
    rgb = np.repeat(luma[..., None], 3, axis=2)
    lamp = ((abs(x - lamp_x) <= 3) & (h >= 48) & (h < 68)) | (
        (abs(edge - 7) <= 2) & (h >= 4) & (h <= 9)
    )
    warning = (edge >= 16) & (h >= 4) & (h < 10)
    rgb[lamp] = (165, 26, 22)
    rgb[lamp & (h % 6 == 0)] = (86, 22, 20)
    rgb[warning] = (38, 35, 31)
    rgb[warning & ((x - h) % 9 < 5)] = (188, 128, 43)
    mask = np.stack((np.ones_like(lamp), lamp, warning), axis=-1)
    return rgb.astype("u1"), mask.astype("u1") * 255


# GB Color tile id and attributes. Keep lighted lenses on bank zero so
# they cannot alias the control overlays in bank one. No palette uploads.
STRIPE = (236, 8 | 7)
FLANGE = (239, 8 | 2)
GROOVE = (237, 8 | 2)
LAMP = (220, 4)
STEEL = (3, 2)
RIB = (247, 8 | 2)
INSET = (245, 8 | 2)
SEAM = (248, 8 | 2)


def select(u, v, narrow=False):
    """Select a pre-drawn 8×8 cell by position on the moving panel."""
    x = int(u) // 8 % (8 if narrow else 16)
    y = int(v) // 8
    edge = min(x, (7 if narrow else 15) - x)
    if y == 0:
        return LAMP if edge <= 1 else STRIPE
    if y == 1:
        return FLANGE
    if edge == 0:
        return GROOVE if x == 0 else (GROOVE[0], GROOVE[1] | 32)
    if x == (2 if narrow else 4) and 5 <= y <= 8:
        return LAMP if y in (6, 7) else FLANGE
    if x in ((4, 5) if narrow else (8, 9, 10, 11)):
        if y in (3, 6):
            return FLANGE
        if y in (5, 8):
            return SEAM
    if x in ((3, 6) if narrow else (6, 13)):
        return INSET
    if x in ((1,) if narrow else (2, 7, 12)):
        return RIB
    return STEEL


def apply(data):
    """Reuse only two door slots. Retire references in the old strip fallback."""
    from finish116 import BASE, load91, pack, pattern

    masks = {
        236: "00002222 00022220 00222200 02222000 22220000 11111111 11111111 11111111",
        239: "11111111 11111111 22222222 00000000 01111110 11111111 11111111 11111111",
    }
    for slot, mask in masks.items():
        pos = load91.OFFSET + (slot - 227) * 16
        data[pos : pos + 16] = pack(pattern(mask))
    for addr in range(BASE + 0x4C00, BASE + 0x5400, 2):
        t, a = data[addr : addr + 2]
        if a & 8 and t in masks:
            assert (addr % 256) // 2 in (44, 45, 46, 47)
            data[addr : addr + 2] = bytes(STEEL if t == 236 else GROOVE)
