"""Preserve distinctive source-flat colors in the native plane classes.

Classification happens at import time. Geometry never depends on a material
name, map number, sector number, or an assumed decorative shape.
"""

import numpy as np


# Native classes 4 and 7 encode alternate metal treads. Class 2 is separate:
# the plane painter maps it to the existing red hardware ramp, palette 4.
RED_FLAT = 2
# Sector.light_ramp keeps its five-bit lighting profile; the next bit
# preserves a distinctive ceiling material without growing the live table.
RED_CEILING = 32


def red_flat(wad, material):
    raw = wad.data.get(material, b"")
    if len(raw) != 4096:
        return False
    palette = np.frombuffer(wad.palette, np.uint8).reshape(256, 3)
    rgb = palette[np.frombuffer(raw, np.uint8)].astype(np.uint16)
    red = ((rgb[:, 0] >= 48) & (rgb[:, 0] * 5 >= rgb[:, 1] * 9)
           & (rgb[:, 0] * 5 >= rgb[:, 2] * 9))
    return int(red.sum()) * 4 >= len(raw) * 3
