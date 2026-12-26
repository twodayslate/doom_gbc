"""Keep resident art and avoid repeated vertical strokes in screen columns."""

import numpy as np
from build import build
from surfaces import artwork
from dictionary import encode, pattern


def finish(src):
    tile = artwork()

    def paint(i, rows):
        tile[i - 110] = pattern(*rows.split())

    # Closely spaced values give the ground some texture between joints.
    paint(
        110, "11111111 11111111 11111111 11101111 11111111 11111111 12111111 11111111"
    )
    for j in range(1, 6):
        a = tile[j]
        y, x = np.nonzero(a == 0)
        # Thin the seam at alternate points to avoid heavy black spokes.
        a[y[1::2], x[1::2]] = 1
        a[1, 4] = 1
    paint(
        116, "00000000 11111111 11111111 11111111 11011111 11111111 11111111 11111111"
    )
    paint(
        117, "11111111 11111111 11111111 11111111 11111111 11111111 22122222 00000000"
    )
    # Bevels are confined to a single part of the panel.
    paint(
        118, "00000000 12222221 11111111 11111111 11111111 11111111 01111110 11111111"
    )
    paint(
        119, "11111111 11111111 11111111 11111111 11110111 11111111 11111111 11111111"
    )
    paint(
        120, "00000000 00000000 11111111 00000000 00000000 00000000 00000000 00000000"
    )
    paint(
        121, "00000000 01000000 00000000 00000000 00000000 00000010 00000000 00000000"
    )
    paint(
        122, "00000000 00000000 00000000 00000010 00000000 00000000 00000000 00000000"
    )
    paint(
        123, "00000000 01111110 01301110 01111110 00000000 01100110 00000000 00000000"
    )
    paint(
        124, "00000000 11111110 11111110 11101110 11111110 11111110 00000000 00300000"
    )
    paint(
        125, "11111111 11101111 11111111 11111111 11111211 11111111 11111111 01111111"
    )
    paint(
        127, "22222222 11111111 11111111 11111111 11011111 11111111 11111111 00000000"
    )
    src["atlas"] = np.frombuffer(b"".join(map(encode, tile)), "u1")
    nums, attrs = src["nums"], src["attrs"]

    def strip(j, values, p):
        nums[j : j + 4] = values
        attrs[j : j + 4] = np.array(p) + 8

    # Only the trims and recessed panels have an uninterrupted horizontal
    # shadow. The same logic applies to all distances and all areas.
    strip(128, [119, 125, 110, 119], 2)
    strip(132, [124, 123, 124, 124], 3)
    strip(136, [119, 125, 119, 119], 2)
    strip(140, [121, 122, 122, 121], 0)
    strip(144, [121, 122, 122, 121], 5)
    strip(148, [119, 125, 110, 119], 5)
    strip(156, [118, 118, 118, 118], 2)
    strip(160, [120, 123, 120, 120], 3)
    strip(164, [117, 117, 117, 117], 2)
    strip(168, [120] * 4, 0)
    strip(172, [117] * 4, 2)
    strip(176, [126, 126, 126, 126], 1)
    strip(180, [90, 85, 90, 90], 0)
    strip(196, [110, 119, 125, 119], 2)
    strip(200, [119, 125, 110, 119], 5)
    strip(204, [124, 123, 124, 124], 3)
    strip(208, [119, 125, 125, 119], 0)

    # A cabinet's frame belongs between screen banks, not down every other
    # tile. Use a smaller contrast step between seam and fill.
    def ink(*colors):
        return [r + (g << 5) + (b << 10) for r, g, b in colors]

    src["ink"][0] = ink((3, 4, 2), (6, 7, 4), (6, 11, 2), (10, 15, 2))
    src["ink"][1] = ink((4, 3, 2), (10, 7, 4), (15, 11, 7), (25, 20, 12))
    src["ink"][2] = ink((4, 4, 4), (10, 10, 10), (15, 15, 15), (26, 26, 26))
    src["ink"][3] = ink((1, 1, 4), (1, 1, 10), (10, 7, 5), (4, 7, 19))
    src["ink"][4] = ink((3, 3, 3), (5, 5, 5), (8, 8, 8), (13, 13, 12))


if __name__ == "__main__":
    build("Finish", finish)
