"""Plot the actual first-level cache assignments and spacing in map units."""

from PIL import Image, ImageDraw
import numpy as np
from grid import pos_grid, OUT, m
from report import BG, MUTED, TEAL, GOLD, text


def plot():
    slots = np.load(OUT / "world-rays.npz")
    pts, groups = pos_grid(int(slots["trim"]))
    assert np.array_equal(pts, slots["points"])
    labels = {8: "8 × 8", 16: "16 × 16", 0: "16 × 32", 32: "32 × 32"}
    colors = {8: TEAL, 16: "#4aa5df", 0: GOLD, 32: "#4e627f"}
    values = np.full(m.grid.shape, -1)
    for _, n, cells in groups:
        for y, x in cells:
            assert values[y, x] == -1
            values[y, x] = n
    assert np.array_equal(values >= 0, m.grid != 255)
    count = int((values >= 0).sum())
    canvas = Image.new("RGB", (1280, 820), BG)
    d = ImageDraw.Draw(canvas)
    text(d, 38, 27, "First level    /    Camera spacing", 34)
    text(
        d,
        38,
        84,
        f"{count:,} mapped cells    ·    {len(pts):,} shared positions    ·    64 bearings per position",
        22,
        MUTED,
    )
    for k, c in colors.items():
        for y, x in np.argwhere(values == k):
            u, v = 24 + int(x) * 3, 141 + int(y) * 3
            d.rectangle((u, v, u + 2, v + 2), fill=c)
    text(d, 946, 168, "Grid spacing", 24)
    text(d, 946, 207, "In world units", 19, MUTED)
    for i, (k, label) in enumerate(labels.items()):
        y = 266 + i * 73
        d.rounded_rectangle((946, y, 971, y + 25), 4, fill=colors[k])
        text(d, 989, y - 2, label, 21)
        text(d, 1236, y - 2, f"{(values == k).sum():,} cells", 18, MUTED, "ra")
    d.line((38, 709, 1242, 709), fill="#324255", width=2)
    text(
        d,
        38,
        736,
        "All colored cells have a cache entry. Coarser spacing can repeat the view as you walk.",
        22,
    )
    text(
        d,
        38,
        773,
        "Doorways are sampled open. Moving floors and unsupported door states use live rendering.",
        19,
        MUTED,
    )
    canvas.save(OUT / "full-coverage.png")


if __name__ == "__main__":
    plot()
