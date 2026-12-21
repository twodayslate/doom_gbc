"""Legacy shoreline tile table generator, retained for reference."""
import numpy as np
from cartridge_art import bpp


def shore_table():
    """LCD pixel coverage of an eight-pixel span, including the adjacent tile rows."""
    y, x = np.indices((8, 8))
    lines = []
    for rise in range(1, 17):
        shapes = []
        for height in range(-7, 25):
            edge = height + np.floor((x - 3.5) * rise / 8 + .5)
            mask = np.where(y < edge-1, 2, np.where(y < edge, 1, 3))
            shapes.append("{" + ",".join(map(str, bpp(mask))) + "}")
        lines.append("{\n" + ",\n".join(shapes) + "\n}")
    return "const uint8_t shore_tiles[16][32][16]={\n" + ",\n".join(lines) + "\n};\n"
