"""Shared five-palette background projection for interactive play and route captures."""

import numpy as np

from motion import choose, dictionary, edge_cost, stabilize as stabilize_walk

# Signed tile slots after reserving the solid colors, sky, HUD and actors.
# Tile 5 in bank zero is reclaimed after a billboard retires.
SLOTS = [
    (0, i) if i != 5 else (8, 116)
    for i in [*range(2, 8), *range(38, 69), *range(116, 256)]
    if i not in (148, 149, 160, 192, 224)
]
SLOTS.extend((8, i) for i in range(48, 48 + 240 - len(SLOTS)))
VIEW_SHARED = 9
# v89's offline replay uses sequential slots. The live cartridge keeps
# the regular HUD, key and panel ramps in their established hardware slots.
COLORS = np.array([0, 1, 2, 3, 5], dtype="u1")
NATIVE_COLORS = np.array([5, 2, 1, 0, 3], dtype="u1")
# IDs owned by the original interactive lever in VRAM bank 1.
LEVER = [135, 136, 137, 17, 138, 139, 140, 141, 142, 143, 224, 225]


def verify_tiles(r, tiles):
    for (bank, i), tile in zip(SLOTS, tiles, strict=True):
        addr = 0x9000 + ((i + 128) % 256 - 128) * 16
        assert bytes(r[bank >> 3, addr : addr + 16]) == tile.tobytes(), (bank, i)


class Projector:
    def __init__(self, tiles, palette, world=None):
        from studio import compile_projection

        self.lib = compile_projection()
        self.tiles = tiles
        self.palette = palette
        self.world = world
        self.slots = COLORS if world is None else NATIVE_COLORS
        bits = np.unpackbits(self.tiles.reshape(-1, 8, 2), axis=2)
        pixels = bits[:, :, :8] + 2 * bits[:, :, 8:]
        colors = (self.palette[:, :, None] >> [0, 5, 10]) & 31
        self.cache = dictionary(pixels.reshape(-1, 64), colors.astype("i4"))
        self.pen = edge_cost(self.cache[0])
        self.maps = {}
        self.extra = 0

    def prepare(self, views, *, width=None, stabilize=True):
        """Prepare one width at a time. Disable temporal fitting for unrelated cameras."""
        from studio import render

        poses, levels = zip(*views)
        state = (
            np.frombuffer(b"".join(levels), "i1")
            .reshape(len(poses), -1, 2)
            .astype("i4")
            * 8
        )
        images = render(
            "hangar", 2, self.lib, replay=(poses, state), world=self.world, width=width
        )
        index = choose(images, self.cache, True, pen=self.pen)
        if stabilize and len(poses) > 1:
            # This route is not cyclic. Clamp both ends as on the walk test.
            index = stabilize_walk(images, index, "walk", self.cache[0])
        banks, ids = np.array(SLOTS, dtype="u1").T
        tile = index % len(ids)
        attr = (
            banks[tile]
            | ((index // len(ids) % 4) * 32)
            | self.slots[index // (4 * len(ids))]
        )
        maps = np.stack([ids[tile], attr], axis=1).reshape(-1, 2, 14, 20).astype("u1")
        self.maps.update(zip(views, maps, strict=True))

    def draw(self, r, key):
        # Foreground work can change the time at which a new view starts.
        # On a new pose, project it exactly instead of using the nearest view.
        if key not in self.maps:
            self.prepare([key])
            self.extra += 1
        frame = self.maps[key]
        assert r[0xFF70] & 7 == r[0xC289]
        # Native controls are painted just before the hook. Only preserve
        # the panel itself, including its handle when the switch changes.
        old = np.array([r[a : a + 448] for a in (0xD000, 0xD200)], dtype="u1").reshape(
            2, 14, 32
        )[:, :, :20]
        panel = ((old[1] & 8) != 0) & np.isin(old[0], LEVER)
        if r[0xC2FF] == VIEW_SHARED:
            # The current ROM reserves bank 1 palette 4 for controls. Keep
            # small panels and their relocated dark inset as well as levers.
            panel |= (old[1] & 15) == 12
        # The older replay also uses tile 17 for unrelated surfaces.
        if np.any(panel & (old[0] != 17)):
            frame = frame.copy()
            frame[:, panel] = old[:, panel]
        for plane, offset in zip(frame, (0xD000, 0xD200), strict=True):
            for row in plane:
                r[offset : offset + 20] = row.tolist()
                offset += 32
