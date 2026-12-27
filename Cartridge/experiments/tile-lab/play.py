"""Play the shared-tile Hangar projection interactively in PyBoy.

From Cartridge, supply a debug build of the current ROM and the local IWAD.
The desktop computes the backdrop. The emulated cartridge still handles the
controller, timing, game state, depth clipping, actors, weapon, HUD and audio.
"""

import argparse
import os
from pathlib import Path
import re
import struct
import sys

# A single 280-cell frame is too small to benefit from a large BLAS thread pool.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "2")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

import numpy as np  # noqa: E402
from pyboy import PyBoy  # noqa: E402
from test_episode_consistency import Mission, Wad  # noqa: E402
from shared import Projector, VIEW_SHARED, verify_tiles  # noqa: E402
from studio import geometry  # noqa: E402

ATLAS = 498 * 16384


class LiveHangar:
    def __init__(self, rom, wad, symbols, *, aligned=False):
        entries = symbols.read_text()

        def location(name):
            match = re.search(rf"^DEF _{name} (0x[\da-fA-F]+)$", entries, re.M)
            if not match:
                raise ValueError(f"Expected matching debug symbols for {name}")
            return divmod(int(match[1], 16), 65536)

        self.hook = location("project_masked_faces")
        self.lighting = location("shared_light")
        self.initialization = location("prepare_render_buffers")
        data = rom.read_bytes()
        wad = Wad(wad)
        level = Mission(data, wad, 1)
        self.sectors = len(level.native)
        tiles = np.frombuffer(data, "u1", 3840, ATLAS).reshape(240, 16)
        colors = np.frombuffer(data, "<u2", 20, ATLAS + 3840).reshape(5, 4)
        if np.all(tiles == tiles[0]) or (colors > 0x7FFF).any():
            raise ValueError(
                "Expected an 8 MiB build containing the shared atlas in bank 498"
            )
        self.projector = Projector(tiles, colors, geometry(level, wad, aligned=aligned))
        self.draws = 0
        self.error = None

    def draw(self, r):
        # Skip the other eight missions and every native quality setting.
        if r[0xC196] or r[0xC2FF] != VIEW_SHARED:
            return
        if not self.draws:
            verify_tiles(r, self.projector.tiles)
        x, y = struct.unpack("<HH", bytes(r[0xC182:0xC186]))
        eye = ((r[0xC2D9] + 128) % 256 - 128) * 8 + 41
        pose = x, y, r[0xC197], r[0xC1AF], eye
        if pose[3] >= self.sectors:
            raise ValueError("Invalid camera sector. Check the ROM, IWAD and symbols.")
        # Include all moving floor/ceiling pairs. Waiting for a door to open
        # changes the view even if the player stands perfectly still.
        sectors = bytes(r[0xC500 : 0xC500 + self.sectors * 8])
        heights = np.frombuffer(sectors, "u1").reshape(-1, 8)[:, :2].tobytes()
        if len(self.projector.maps) >= 512:
            self.projector.maps.clear()
        self.projector.draw(r, (pose, heights))
        self.draws += 1

    def attach(self, gb):
        # Propagate failures outside the emulator's C callback.
        bank, addr = self.lighting
        original = bytes(gb.memory[bank, addr : addr + 24])
        base = self.projector.palette[0].tobytes()
        if original[:8] != base:
            raise ValueError("Mismatched lighting table and ROM symbols")

        # The host already applied sector lighting. Override the second light
        # pass only in the emulator, restoring it on leaving assisted E1M1.
        def lighting(_):
            try:
                r = gb.memory
                assisted = r[0xC196] == 0 and r[0xC2FF] == VIEW_SHARED
                r[bank, addr : addr + 24] = list(base * 3 if assisted else original)
            except Exception as exc:
                self.error = exc

        def before(_):
            if self.error is None:
                try:
                    self.draw(gb.memory)
                except Exception as exc:
                    self.error = exc

        gb.hook_register(*self.initialization, lighting, None)
        gb.hook_register(*self.hook, before, None)

    def tick(self, gb):
        running = gb.tick()
        if self.error:
            raise self.error
        return running


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument(
        "--symbols", type=Path, help="Defaults to ROM.debug/symbols.noi"
    )
    args = parser.parse_args()
    symbols = args.symbols or Path(str(args.rom) + ".debug/symbols.noi")
    live = LiveHangar(args.rom, args.wad, symbols, aligned=True)
    gb = PyBoy(str(args.rom), window="SDL2", scale=4, sound_emulated=True)
    try:
        live.attach(gb)
        print(
            "Host-assisted Hangar. Enter starts, arrow keys move, A fires, S interacts."
        )
        while live.tick(gb):
            pass
    finally:
        gb.stop()


if __name__ == "__main__":
    main()
