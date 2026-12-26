"""Compare independent camera and material decisions to the running CPU."""

import sys
import numpy as np
from verify import Projection
from verify_world import check, run
from project import OUT


class Subcolumns(Projection):
    def __init__(self, width):
        self.width = width
        self.crossings = 0
        self.mixed = 0
        self.samples_checked = 0
        self.distinct = 0

    def setup(self, src, world, poses, groups):
        super().setup(src, world, poses, groups)
        # Independently evaluate the fixed-point ray positions against
        # the stored camera. Do not read back the ROM's ray angle tables.
        xy = np.linspace(-80, 80, self.width + 1)[:-1] + 80 / self.width
        offsets = np.round(np.arctan2(xy, 80.0) * 4096 / np.pi)
        ticks = (np.arange(256)[:, None] + np.floor(offsets / 32)) * np.pi / 128
        self.bearings = {}
        for x in [-11, 0, 11]:
            for y in [-11, 0, 11]:
                direction = np.arctan2(272 * np.sin(ticks) + y, 272 * np.cos(ticks) + x)
                units = np.floor(direction * 4096 / np.pi + 0.5) + offsets % 32
                self.bearings[x, y] = (
                    (((units + 64) // 128) % 64).astype("u1").reshape(256, 20, -1)
                )

    def __call__(self, x, y, i, yaw):
        k = int(self.base[i])
        xy = self.poses[k, :2]

        def step(value, axis):
            if k not in self.dims or not self.dims[k][axis]:
                return 0
            d = value - xy[axis]
            return -11 if d < -6 else (11 if d >= 6 else 0)

        self.row = i
        self.rays = self.bearings[step(x, 0), step(y, 1)][yaw]
        return self.rays[:, self.width // 40]

    def refine(self, r, record, src, result):
        taps = np.array(r[0xD400:0xD4A0], "u1").reshape(20, 8)[:, : self.width // 20]
        assert np.array_equal(taps, self.rays), (self.row, taps, self.rays)
        self.samples_checked += self.width
        self.distinct += len(np.unique(taps))
        cuts = (taps == taps[:, :1]).sum(1) * (160 // self.width)
        assert list(cuts) == r[0xD7A0:0xD7F0][::4]
        mix = np.flatnonzero(cuts < 8)
        left, right = src["records"][
            src["index"][self.row, taps[mix][:, [0, -1]]]
        ].transpose(1, 0, 2)
        other = np.where((cuts[mix, None] <= 4), left, right)
        native = np.array(r[0xD750:0xD7A0], "u1").reshape(20, 4)
        assert np.array_equal(native[mix], other)
        self.crossings += len(mix)

        def classes(record):
            span = np.repeat(record[:, :3], [5, 4, 5], axis=1)
            return src["classes"][src["book"][np.arange(14), span]]

        ids = src["mix"][cuts[mix, None] - 1, classes(left), classes(right)]
        self.mixed += np.count_nonzero(ids)
        for x, k in zip(mix, ids):
            use = k != 0
            if not use.any():
                continue
            for offset, name in ((0, "mix_ids"), (20, "mix_attrs")):
                row = np.frombuffer(result[x + offset], "u1").copy()
                row[use] = src[name][k[use]]
                result[x + offset] = row.tobytes()


if __name__ == "__main__":
    width = int(sys.argv[1])
    proj = Subcolumns(width)
    name = f"Width{width}"
    check(name, proj)
    print(
        "verified samples",
        proj.samples_checked,
        "split cells",
        proj.crossings,
        "replaced tiles",
        proj.mixed,
        "mean bearings",
        proj.distinct * width / proj.samples_checked,
        flush=True,
    )
    if "--guards" not in sys.argv:
        run(OUT / (name + ".gbc"))
