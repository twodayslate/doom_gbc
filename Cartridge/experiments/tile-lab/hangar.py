"""Full-level visual diagnostic. Requires an external host for the background maps.

Run in the tile-lab environment from Cartridge. Nothing is written to the ROM.
The original controller recording runs twice. The first pass records cameras
and sector changes. The second feeds the matching tile maps into PyBoy before
the game's native foreground compositor, with the LCD and audio captured live.
"""

from pathlib import Path

import numpy as np
from PIL import Image

import record_hangar as player
from live import bench
from motion import choose, dictionary, stabilize
from scene import heights, meta
from studio import compile_projection, render

ROM = Path("build/graphics-v89/textured-play-v89.gbc")
ROOT = Path("build/tile-lab")
OUT = ROOT / "hangar"
# Projected mode may reclaim bank-zero tile 5 after a billboard. Avoid it.
SLOTS = [
    (bank, i) if (bank, i) != (0, 5) else (8, 116) for bank, i, _ in bench.SLOTS[:240]
]
# IDs owned by the original interactive lever in VRAM bank 1.
LEVER = [135, 136, 137, 17, 138, 139, 140, 141, 142, 143, 224, 225]


def source(bank, i):
    # Offsets of the palette-independent patterns in the pinned v89 build.
    if bank:
        return 0x3AAA38 + 16 * (i - 16)
    if i < 48:
        return 0x1FB600 + 16 * i
    if i < 128:
        return 0x3F94FC + 16 * (i - (48 if i < 116 else 64))
    return 0x3B118B + 16 * (i - 128)


def install(r, tiles, palette):
    # Override the emulator's read-only data views so that the normal
    # initialization AND the billboard restoration path fetch matching art.
    def override(offset, values):
        for j, value in enumerate(values):
            r[offset // 16384, 0x4000 + offset % 16384 + j] = int(value)

    for (bank, i), tile in zip(SLOTS, tiles, strict=True):
        override(source(bank, i), tile)
    # The fifth ramp has three variants in this build. Lighting is already
    # baked into the projection. Leave HUD, overlay and OBJ colors alone.
    override(0x3AAA00, palette.tobytes() + palette[-1].tobytes() * 2)


def verify_tiles(r, tiles):
    for (bank, i), tile in zip(SLOTS, tiles, strict=True):
        addr = 0x9000 + ((i + 128) % 256 - 128) * 16
        assert bytes(r[bank >> 3, addr : addr + 16]) == tile.tobytes(), (bank, i)


class Projector:
    def __init__(self):
        self.lib = compile_projection()
        with np.load(ROOT / "rails-live.npz") as pack:
            self.tiles = pack["tiles"]
            self.palette = pack["palette"]
        bits = np.unpackbits(self.tiles.reshape(-1, 8, 2), axis=2)
        pixels = bits[:, :, :8] + 2 * bits[:, :, 8:]
        colors = (self.palette[:, :, None] >> [0, 5, 10]) & 31
        self.cache = dictionary(pixels.reshape(-1, 64), colors.astype("i4"))
        self.maps = {}
        self.extra = 0

    def prepare(self, views):
        poses, levels = zip(*views)
        state = (
            np.frombuffer(b"".join(levels), "i1")
            .reshape(len(poses), -1, 2)
            .astype("i4")
            * 8
        )
        images = render("hangar", 2, self.lib, replay=(poses, state))
        index = choose(images, self.cache, True)
        if len(poses) > 1:
            # This route is not cyclic. Clamp both ends as on the walk test.
            index = stabilize(images, index, "walk", self.cache[0])
        banks, ids = np.array(SLOTS, dtype="u1").T
        tile = index % len(ids)
        attr = (
            banks[tile]
            | ((index // len(ids) % 4) * 32)
            | bench.COLORS[index // (4 * len(ids))]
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
        if np.any(panel & (old[0] != 17)):
            frame = frame.copy()
            frame[:, panel] = old[:, panel]
        for plane, offset in zip(frame, (0xD000, 0xD200), strict=True):
            for row in plane:
                r[offset : offset + 20] = row.tolist()
                offset += 32


def run(folder, projector=None):
    views = []
    errors = []

    def setup(gb):
        r = gb.memory
        if projector:
            install(r, projector.tiles, projector.palette)

        def before(_):
            # PyBoy can suppress Python exceptions inside a CPU callback.
            if errors:
                return
            try:
                x, y, sector, h, *_ = meta(r)
                eye = ((h + 128) % 256 - 128) * 8 + 41
                key = ((x, y, r[0xC197], sector, eye), heights(r))
                if projector:
                    if len(views) % 200 == 0:
                        verify_tiles(r, projector.tiles)
                    projector.draw(r, key)
                views.append(key)
            except Exception as exc:
                errors.append(exc)

        # v89 _project_masked_faces, after depth and before sprites.
        gb.hook_register(0xF5, 0x5DF4, before, None)

    folder.mkdir(parents=True, exist_ok=True)
    timing = player.capture(ROM, folder, setup=setup)
    if errors:
        raise errors[0]
    assert views[0][0] == (1856, 1616, 192, 38, 41) and len(views) > 1500
    print(folder, len(views), "draws", len(set(views)), "distinct states")
    return views, timing


def compare(frames):
    samples = [3.95, 9.58, 27.66, 44.68, 64.8, 124.18]
    columns = []
    for folder in [OUT, OUT / "replay"]:
        lcd = np.memmap(
            folder / "lcd.rgb", dtype="u1", mode="r", shape=(frames, 144, 160, 3)
        )
        selected = lcd[np.rint(np.array(samples) * player.RATE).astype(int)]
        columns.append(np.vstack(selected))
    grid = np.hstack(columns)
    Image.fromarray(grid).resize(
        (640, 2 * len(samples) * 144), Image.Resampling.NEAREST
    ).save(OUT / "compare.png")


def main():
    views, timing = run(OUT)
    projector = Projector()
    projector.prepare(views)
    folder = OUT / "replay"
    actual, check = run(folder, projector)
    assert timing == check and all(key in projector.maps for key in actual)
    print(projector.extra, "additional projections on demand")
    compare(timing[0])
    player.encode(
        folder,
        OUT / "Hangar-shared-tiles.mp4",
        *timing,
        label="Shared tiles | Host-assisted replay",
    )


if __name__ == "__main__":
    main()
