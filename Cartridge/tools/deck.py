"""Bake a low-contrast, perspective-correct deck into native background tiles."""

import numpy as np

from cartridge_art import bpp

# Bank 1 also holds the HUD, sky, carpet, and three marine portraits.
DECK_IDS = [4, 6, 7, 8, *range(17, 32), *range(80, 88)]


def project_deck():
    """Bake 64 half-turn bearings x 32 translation phases into shared tile codes."""
    ids = [0, 1, *DECK_IDS]
    lookup = bytes((ids + [0] * (32 - len(ids))) * 4)
    codes = np.zeros((64, 32, 160), np.uint8)
    tiles = {}
    angle = np.arange(64)[:, None, None] * np.pi / 64
    cs, sn = np.cos(angle), np.sin(angle)
    phase = np.arange(32)[None, :, None]
    u = (phase & 7) * 8
    v = (phase >> 3) * 16
    y, x = np.indices((4, 20))
    sx = (8 * x + 4 - 80).reshape(1, 1, 80)
    yy, xx = np.indices((8, 8)) - 3.5

    for plane, slots in enumerate((DECK_IDS[:13], DECK_IDS[13:])):
        # A plane tile has at most 14 patterns. Use both CGB flips to
        # cover the opposite slopes and offsets without spending more VRAM.
        basis = [(a, r) for a in (0, 30, 60, 90) for r in (0.5, 2, 3.5)]
        basis.append((45, 1.5))
        if plane:
            basis.append((45, 3.7))
        assert len(slots) == len(basis)
        signs = 1 if plane else -1
        sy = ((y * 8 + 4 + 80 * plane - 56) * signs).reshape(1, 1, 80)
        height = 40 + plane
        # World point at the tile center. Find the nearest 64-unit
        # repeat on both axes. Multiply by vertical distance to the
        # horizon to get a straight line in screen coordinates.
        scale = height * 4 / 3

        def seam(pos, along, side):
            numerator = scale * (80 * along + sx * side)
            grid = np.rint((pos + numerator / sy) / 64) * 64 - pos
            a = scale * side
            b = -grid * signs
            norm = np.hypot(a, b)
            gap = numerator - grid * sy
            norm = np.where(norm < 1e-6, 1e-6, norm)
            return gap / norm, a / norm, b / norm

        dx, ax, bx = seam(u, cs, -sn)
        dy, ay, by = seam(v, sn, cs)
        # Prioritize the long joint at a crossing. Short joints stop
        # either side of it instead of producing a false crossbar.
        first = (np.abs(dx) < 4.18) | (np.abs(dx) < np.abs(dy))
        gap = np.where(first, dx, dy)
        ax = np.where(first, ax, ay)
        by = np.where(first, bx, by)
        reflected = np.where(ax * gap < 0, 32, 0) | np.where(by * gap < 0, 64, 0)
        radius = np.abs(gap)
        dist = np.full(radius.shape, np.inf)
        match = np.full(radius.shape, plane, np.uint8)
        for slot, (degrees, r) in zip(slots, basis):
            a, b = np.cos(np.deg2rad(degrees)), np.sin(np.deg2rad(degrees))
            d = a * xx + b * yy + r
            bit = np.abs(d) < 0.73
            ink = plane + 1 - bit.astype(np.uint8)
            if r == 2:
                ink[5, 5] = plane
            tiles[slot] = bpp(ink)
            error = (radius - r) ** 2 + 6 * (
                (np.abs(ax) - a) ** 2 + (np.abs(by) - b) ** 2
            )
            take = (radius < (4.2 + np.minimum(np.abs(ax), np.abs(by)))) & (
                error < dist
            )
            match[take] = ids.index(slot) | reflected[take]
            dist[take] = error[take]
        codes[:, :, plane * 80 : (plane + 1) * 80] = match
    return tiles, [lookup + block.tobytes() for block in codes.reshape(32, 64, 160)]


def make_deck(wad, out):
    tiles, blocks = project_deck()
    for heading, block in enumerate(blocks):
        out.add(f"perfDeck{heading}", block)
    return tiles


def edge_tables():
    """Resolve row offsets, vertical flip, and edge phase before runtime."""
    records = []
    for floor in (0, 1):
        for y in range(128):
            nearest = (y + 4) // 8
            wall_row = nearest - floor
            plane_row = wall_row + (1 if floor else -1)
            draw_row = (y - floor) // 8
            row = []
            for address in (
                0xD200 + 32 * wall_row,
                0xD200 + 32 * plane_row,
                0xD000 + 32 * draw_row,
            ):
                row.extend((address & 255, address >> 8))
            row += [((-y if floor else y) & 7) + 160, 64 * floor]
            records.extend(row)
    slopes = []
    for sign in (1, -1):
        for step in range(-16, 17):
            dy = sign * step
            size = abs(dy)
            tilt = 0 if size < 3 else 8 if size < 7 else 16 if size < 13 else 24
            slopes.append(tilt | (32 if dy < 0 else 0))

    def array(name, data):
        lines = [",".join(map(str, data[i : i + 16])) for i in range(0, len(data), 16)]
        return "static const uint8_t " + name + "[]={\n" + ",\n".join(lines) + "};\n"

    return array("edge_rows", records) + array("edge_slopes", slopes)
