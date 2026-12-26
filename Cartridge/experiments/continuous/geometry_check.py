"""Compare corrected angular samples with fresh traces at unseen subpositions."""

import numpy as np
from project import OUT, trace, m
from grid import pos_grid
from glide import axes, offsets
from benchmarks import write_rows


def sample(count=1280):
    world = np.load(OUT / "world-rays.npz")
    poses, groups = pos_grid(int(world["trim"]))
    rng = np.random.default_rng(653)
    candidates = []
    wide = np.zeros((len(poses), 2), dtype=bool)
    for i, size, cells in groups:
        if size == 8 or not axes(cells):
            continue
        wide[i] = np.ptp(np.array(cells), axis=0)[::-1].astype(bool)
        for r, c in cells:
            if m.open[r, c]:
                candidates.append((i, r, c))
    subset = sorted(
        candidates[i] for i in rng.choice(len(candidates), count, replace=False)
    )
    ix, y, x = np.array(subset).T
    xy = np.column_stack([x, y]) * 16 + rng.integers(0, 16, (count, 2))
    quant = xy // 8 * 8 + 4 - poses[ix, :2]
    phase = (quant + 12) // 8 @ [1, 4]
    assert np.all((phase >= 0) & (phase < 16))
    delta = xy - poses[ix, :2]
    center = np.where(
        wide[ix], np.where(delta < -6, 0, np.where(delta >= 6, 2, 1)), 1
    ) @ [1, 3]
    pos = np.column_stack([xy, poses[ix, 2]])
    data = [trace(pos[k : k + 12])[:2] for k in range(0, count, 12)]
    image, depth = map(np.concatenate, zip(*data))
    saved = world["image"][ix, ::8]
    z = world["depth"][ix, ::8]
    # Every integral orientation. Sample before span and palette compression.
    truth = image[:, ::2]
    result = []
    trials = [("Relief", 0)]
    for label in ("Arc", "Center", "Even"):
        for radius in (120, 176, 224) if label == "Arc" else (176, 224, 272, 320, 384):
            trials.append((label, radius))
    for label, radius in trials:
        k = (np.arange(256) + 2) % 256
        if label == "Arc":
            ray = offsets(radius)[phase[:, None], k // 2]
        elif radius:
            ray = offsets(radius, True, 0.5 if label == "Even" else 0)[
                center[:, None], k
            ]
        else:
            ray = k[None] // 4
        v = saved[np.arange(count)[:, None], ray]
        d = z[np.arange(count)[:, None], ray].astype(int)
        mae = np.abs(d - depth[:, ::2]) * 4
        result.append(
            dict(
                name=label,
                radius=radius,
                positions=count,
                material_error_pct=round(100 * np.mean(v != truth), 3),
                depth_mae=round(mae.mean(), 3),
                depth_p95=int(np.percentile(mae, 95)),
            )
        )
        print(result[-1], flush=True)
    write_rows(OUT / "continuous-geometry.csv", result)


if __name__ == "__main__":
    sample()
