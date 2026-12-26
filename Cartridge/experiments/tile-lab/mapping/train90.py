"""Collect v89 material IDs and paired host targets for a mapping experiment."""

from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import numpy as np
import record_hangar
from capture90 import OUT, ROM, WAD, LiveHangar
from studio import render
from motion import choose, stabilize


def train():
    projector = LiveHangar(ROM, WAD, Path(str(ROM) + ".debug/symbols.noi")).projector
    poses = []
    heights = []
    frames = []

    def setup(gb):
        r = gb.memory

        def before(_):
            x, y = struct.unpack("<HH", bytes(r[0xC182:0xC186]))
            pose = (x, y, r[0xC197], r[0xC1AF], (r[0xC2D9] + 128) % 256 * 8 - 1024 + 41)
            poses.append(pose)
            heights.append([r[j : j + 2] for j in range(0xC500, 0xC500 + 8 * 85, 8)])
            frames.append([r[b : b + 448] for b in (0xD000, 0xD200)])

        gb.hook_register(0xF5, 0x5DF4, before, None)  # v89, before the masked face pass

    with TemporaryDirectory(dir=OUT) as folder:
        record_hangar.capture(
            Path("build/graphics-v89/textured-play-v89.gbc"), Path(folder), setup=setup
        )
    assert len(poses) == 1734
    frames = np.asarray(frames, "u1").reshape(-1, 2, 14, 32)[:, :, :, :20]
    levels = np.asarray(heights, "u1").view("i1").astype("i4") * 8
    images = render(
        "hangar", 2, projector.lib, replay=(poses, levels), world=projector.world
    )
    ix = choose(images, projector.cache, True, pen=projector.pen)
    ix = stabilize(images, ix, "walk", projector.cache[0])
    maps = (
        np.stack([ix % 240, ix // 240 % 4 * 32 + ix // 960], axis=1)
        .reshape(-1, 2, 14, 20)
        .astype("u1")
    )
    np.savez(OUT / "train.npz", poses=poses, src=frames, maps=maps)


if __name__ == "__main__":
    train()
