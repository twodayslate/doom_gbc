"""Keep contour slopes on walkable surfaces and use relief on complete panels."""

from build import build
from soft import soft
import numpy as np
import dictionary as lib


def relief(src):
    original = src["book"].copy()
    soft(src)
    book = src["book"]
    # Keep the original ceiling silhouette at the top of the view.
    book[:6] = original[:6]
    # A near-horizontal shoreline can share the same cell across a long
    # run. Repeating a sloping tile there produces a serrated waterline.
    for y in range(6, 14):
        ids = book[y]
        water = ((src["attrs"][ids] & 7) == 3) & (ids >= 90) & (ids < 128)
        book[y, water] = original[y, water]
    tile = src["atlas"].reshape(18, 16)

    def art(k, pattern):
        tile[k - 110] = np.frombuffer(lib.encode(lib.pattern(*pattern.split())), "u1")

    # Distinguish an inset wall, a rail and a door without repeating a
    # continuous strip of bright pixels down the height of a wall.
    art(118, "00000000 11111111 22222222 11111111 11111111 11111111 11111111 00000000")
    art(119, "22222222 22222222 22222222 22222222 22222222 22222222 22222122 22222222")
    art(120, "00000000 00000000 00000000 00000000 00000000 00000000 11111111 00000000")
    art(121, "00000000 00000000 01000000 00000000 00000000 00000000 00000000 00000000")
    art(122, "00000000 00000000 00000000 00000000 00000000 01000000 00000000 00000000")
    art(124, "11111111 11111111 11111111 11111111 11111111 11111111 11101111 00000000")
    art(125, "01122110 01122110 01112110 01122110 01122110 01122110 01121110 01122110")
    art(127, "11111111 11111111 11111111 22222222 00000000 11111111 11111111 11111111")
    nums, attrs = src["nums"], src["attrs"]
    nums[(nums == 119) & ((attrs & 8) > 0)] = 110

    def strip(i, *tiles):
        nums[i : i + 4] = tiles

    strip(136, 119, 119, 119, 119)
    strip(140, 121, 122, 122, 122)
    strip(144, 122, 121, 122, 122)
    strip(148, 110, 110, 110, 110)
    strip(156, 118, 118, 118, 118)
    strip(164, 119, 119, 118, 119)
    strip(168, 120, 120, 120, 120)
    strip(172, 117, 118, 117, 117)
    strip(176, 126, 126, 126, 120)
    strip(184, 110, 110, 110, 110)
    # Confine the bevel to upright supports. Ground and step fragments
    # share the warm palette but must stay flat.
    nums[(nums == 125) & ((attrs & 8) != 0)] = 110
    nums[29] = 125
    # A projected tread can occupy part of a plane cell between two
    # risers. Carry the tread through that hole within the same span.
    warm = np.isin(book, [58, 152])
    for y in (10, 11, 12):
        bridge = (
            (book[y] == 255)
            & warm[y - 1]
            & warm[y + 1]
            & ((book[y - 1] == 58) | (book[y + 1] == 58))
        )
        book[y, bridge] = 58
    foot = (book[8] == 29) & (book[7] != 29)
    book[8, foot] = 67
    for y in range(14):
        if y >= 9:
            book[y, book[y] == 29] = 67
        else:
            book[y, book[y] == 152] = 29
    strip(160, 120, 123, 120, 123)
    strip(132, 123, 124, 124, 120)
    strip(204, 123, 124, 124, 120)
    # Use short bands of panel light. They never run the height of the wall.
    book[7, original[7] == 140] = 168
    for y in (3, 7, 11):
        book[y, original[y] == 144] = 53

    def ink(*colors):
        return [r + (g << 5) + (b << 10) for r, g, b in colors]

    src["ink"][0] = ink((3, 4, 3), (6, 8, 4), (6, 11, 2), (10, 15, 2))
    src["ink"][2] = ink((4, 4, 4), (9, 9, 9), (14, 14, 14), (26, 26, 25))
    src["ink"][1] = ink((4, 3, 2), (9, 6, 4), (12, 9, 6), (25, 20, 12))
    src["ink"][3] = ink((1, 1, 5), (1, 1, 10), (10, 7, 5), (4, 7, 19))
    # Guard assumptions about the pinned material pass before using the
    # static spare slots in place of identical materials.
    assert src["attrs"][136] == 10 and src["attrs"][176] == 9


if __name__ == "__main__":
    build("Relief", relief)
