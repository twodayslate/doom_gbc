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
from scene import heights, meta
from shared import Projector as SharedProjector, SLOTS, COLORS, verify_tiles

ROM = Path("build/graphics-v89/textured-play-v89.gbc")
ROOT = Path("build/tile-lab")
OUT = ROOT / "hangar"


class Projector(SharedProjector):
    def __init__(self):
        assert SLOTS == [
            (bank, i) if (bank, i) != (0, 5) else (8, 116)
            for bank, i, _ in bench.SLOTS[:240]
        ]
        assert np.array_equal(COLORS, bench.COLORS)
        with np.load(ROOT / "rails-live.npz") as pack:
            super().__init__(pack["tiles"], pack["palette"])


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
