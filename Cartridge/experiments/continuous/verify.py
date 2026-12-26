"""Check the cartridge's selected bearings, materials and clip output on the CPU."""

import sys
import numpy as np
from project import OUT, RAYS
from verify_world import check, run
from grid import DOORS


class Projection:
    def setup(self, src, world, poses, groups):
        self.poses = poses
        self.base = np.r_[np.arange(len(poses)), world["changes"][:, 0]]
        self.active = set()
        self.radius = int(src["radius"])
        self.centered = bool(src["centered"])
        self.bias = float(src["bias"])
        self.dims = {}
        self.full = []
        for i, size, cells in groups:
            if size == 8 or len(cells) == 3:
                continue
            self.dims[i] = np.ptp(cells, axis=0)[::-1]
            self.active.add(i)
            if len(cells) == 4 and poses[i, 2] not in DOORS:
                self.full.append(i)

    def samples(self):
        # Hit each of the 16 displacements across a full turn, including
        # discontinuities at yaw zero and on high coordinate bytes.
        if self.centered:
            # Both sides of each half-open interval, plus the center.
            for j, dx in enumerate((-16, -7, -6, 0, 5, 6, 15)):
                i = self.full[j * len(self.full) // 7]
                cx, cy, s = map(int, self.poses[i])
                for dy in (-16, -7, -6, 0, 5, 6, 15):
                    for yaw in (0, 1, 2, 3, 62, 63, 127, 128, 254, 255):
                        yield (cx + dx, cy + dy, s, i, 0, 0, yaw)
        for j in range(16):
            i = self.full[j * len(self.full) // 16]
            cx, cy, s = map(int, self.poses[i])
            for yaw in range(256):
                yield (cx - 12 + 8 * (j % 4), cy - 12 + 8 * (j // 4), s, i, 0, 0, yaw)

    def __call__(self, x, y, i, yaw):
        base = int(self.base[i])
        raw = (yaw + RAYS + 2) % 256
        if base not in self.active:
            return raw // 4
        px, py, _ = self.poses[base]
        dx = x // 8 * 8 + 4 - px
        dy = y // 8 * 8 + 4 - py
        theta = ((raw // 2) * 2 - 1.5) * np.pi / 128
        if self.centered:

            def step(d, shared):
                if not shared:
                    return 0
                return -11 if d < -6 else (11 if d >= 6 else 0)

            dx = step(x - px, self.dims[base][0])
            dy = step(y - py, self.dims[base][1])
            theta = (raw - 2 + self.bias) * np.pi / 128
        z = self.radius * np.exp(theta * 1j) + dx + 1j * dy
        return np.floor(np.angle(z) * 32 / np.pi + 0.5 + 1e-10).astype(int) % 64


if __name__ == "__main__":
    name = sys.argv[1]
    check(name, Projection())
    run(OUT / (name + ".gbc"))
