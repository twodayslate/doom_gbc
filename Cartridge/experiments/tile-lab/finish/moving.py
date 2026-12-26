"""Evaluate unassisted game draws at the *same* moving poses on both builds.

Decode the native planes just before the actor pass. The fixed desktop
comparator uses the old library, the actual sector heights for each draw,
and no temporal smoothing. Count repeated poses once per route.
"""

import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
import studio
from capture90 import LiveHangar, WAD
from encode import variants, picture
from matched import BASE, OUT, sheet
from command_history import symbols_for
from native import pixels
from score import difference
from shared import NATIVE_COLORS, SLOTS
from verify_motion import ROUTES, Reference, capture


class Decoder:
    def __init__(self, path):
        rom = path.read_bytes()
        payload = 498 * 16384
        atlas = np.frombuffer(rom, "u1", 3840, payload).reshape(240, 16)
        self.tiles = variants(pixels(atlas))
        bank, ids = np.array(SLOTS).T
        self.slots = np.full((2, 256), -1)
        self.slots[bank >> 3, ids] = np.arange(240)
        self.pal = np.zeros((8, 4, 3), "u1")
        colors = np.frombuffer(rom, "<u2", 20, payload + 3840).reshape(5, 4)
        self.pal[NATIVE_COLORS] = ((colors[:, :, None] >> [0, 5, 10]) & 31) * 8
        self.pal[6] = [[24, 24, 16], [64, 48, 32], [8, 40, 8], [16, 64, 8]]
        bank, addr = divmod(symbols_for(path)["_shared_light"], 65536)
        ramps = np.frombuffer(rom, "<u2", 12, (bank - 1) * 16384 + addr).reshape(3, 4)
        self.light = ((ramps[:, :, None] >> [0, 5, 10]) & 31) * 8
        np.testing.assert_array_equal(self.light[0], self.pal[5])

    def draw(self, planes, light):
        tile, attr = planes
        idx = self.slots[(attr & 8) >> 3, tile]
        assert idx.min() >= 0 and not np.isin(attr & 7, [4, 7]).any(), (
            "unexpected switch or control"
        )
        inks = self.tiles[idx + 240 * ((attr.astype(int) & 96) >> 5)]
        pal = self.pal.copy()
        pal[5] = self.light[light]
        return picture(pal[(attr & 7)[:, :, None], inks])[0]

    def decode(self, raw):
        return self.draw(
            np.frombuffer(raw[1] + raw[2], "u1").reshape(2, 14, 20), raw[3]
        )


def camera_key(state, num_sectors):
    x, y = struct.unpack("<HH", state.pose[:4])
    pose = (
        x,
        y,
        state.yaw,
        state.zone,
        41 + 8 * ((state.eye + 128) % 256 - 128),
    )
    sector = (
        np.frombuffer(state.sectors, "u1").reshape(-1, 8)[:num_sectors, :2].tobytes()
    )
    return pose, sector


def compare(path):
    control = Reference(BASE, BASE)
    old, new = Decoder(BASE), Decoder(path)
    rows = []
    examples = {
        ("walk", 15): "Approach to the blue floor",
        ("stairs", 16): "Climb",
        ("stairs", 32): "Landing",
        ("door", 5): "Rising door",
        ("zigzag", 21): "Turning on the walkway",
        ("fight", 12): "Computer room, turning past the monitors",
        ("fight", 32): "Computer room, opposite direction",
    }
    sets = [("Before", {}), ("After", {}), ("Desktop", {})]
    try:
        with TemporaryDirectory(dir=OUT) as d, patch.object(studio, "D", Path(d)):
            a = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
        for name in ROUTES:
            seen = set()
            for state, actual, _ in capture(path, name):
                k = camera_key(state, a.sectors)
                x, y = k[0][:2]
                if k in seen:
                    continue
                seen.add(k)
                expected = control.read(state)
                assert expected[0] == actual[0] and expected[3] == actual[3]
                a.projector.prepare([k])
                ref = old.draw(a.projector.maps[k], 0)
                results = {}
                images = (old.decode(expected), new.decode(actual), ref)
                key = (name, len(seen))
                if key in examples:
                    for (_, frames), image in zip(sets, images, strict=True):
                        frames[key] = image
                for tag, im in zip(("before", "after"), images[:2], strict=True):
                    results[tag] = round(100 * (difference(im, ref) <= 2).mean(), 4)
                rows.append(
                    dict(
                        route=name, sample=len(seen), x=x, y=y, yaw=state.yaw, **results
                    )
                )
            print(name, len(seen), flush=True)
    finally:
        control.c.gb.stop(save=False)
    labels = [examples[key] for key in sets[0][1]]
    sheet(sets, OUT / "moving.png", labels=labels)
    return rows


if __name__ == "__main__":
    from audit import ROM, save

    results = compare(ROM)
    save("moving", results)
    print(len(results), [np.mean([r[b] for r in results]) for b in ("before", "after")])
