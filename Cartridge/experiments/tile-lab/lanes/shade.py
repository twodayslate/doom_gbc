"""Measure individual material changes in the frozen Shared Tiles renderer."""

import csv
import hashlib
from pathlib import Path

import numpy as np

from capture90 import capture
from command_history import symbols_for
from matrix import metrics
from native import hazard_sources, read, remap
from trial import CONTROLS
from movie import record

BASE = Path("build/shared-v90/flash/fixed.gbc")
OUT = BASE.parent.parent / "lanes"


def save(name, rows):
    with (OUT / f"{name}.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def candidates():
    data = BASE.read_bytes()
    assert (
        hashlib.sha256(data).hexdigest()
        == "fe7a6537e995539e2ae31c50ee26dcfa1a24412de9a809b71c8139fa68ddd2f5"
    )
    bank, addr = divmod(symbols_for(BASE)["_draw_shared_tiles"], 65536)
    offset = (bank - 1) * 16384 + addr + 59
    assert data[offset - 1] == 0xC9
    before = np.frombuffer(data, "u1", 6144, offset).reshape(2, 12, 256)
    atlas = read("shared_atlas.inc", "shared_atlas")
    tiles = atlas[:3840].reshape(240, 16)
    pal = (atlas[3840:].view("<u2").reshape(5, 4, 1) >> [0, 5, 10]) & 31
    after = remap(tiles, pal)
    np.testing.assert_array_equal(
        after.ravel(), read("shared_cells.inc", "shared_cells")
    )
    keys, expected = hazard_sources(tiles)
    np.testing.assert_array_equal(after.reshape(2, -1)[:, keys], expected)
    for name, materials in [
        ("base", ()),
        ("neutral", (5,)),
        ("steel", (2,)),
        ("wood", (1,)),
        ("steps", (1, 2, 5)),
    ]:
        table = before.copy()
        for material in materials:
            table[:, material::6] = after[:, material::6]
        if name == "steps":
            np.testing.assert_array_equal(table, after)
        buf = bytearray(data)
        buf[offset : offset + 6144] = table.tobytes()
        buf[334:336] = bytes(2)
        buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
        yield name, bytes(buf), int((table != before).any(0).sum())


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for name, data, changed in candidates():
        d = capture(False, data)
        actual, reference, edges = (np.asarray(d[k]) for k in ("lcd", "pc", "edges"))
        result = dict(
            variant=name,
            changed=changed,
            **metrics(actual, reference, edges),
            mae=round(float(np.abs(actual.astype("i2") - reference).mean()), 4),
        )
        print(result, flush=True)
        rows.append(result)
        if name == "steps":
            path = OUT / "shade_steps.gbc"
            path.write_bytes(data)
    save("shade", rows)
    controls = []
    for name, keys in CONTROLS + [
        ("climb", ["up"]),
        ("zigzag", ["right"]),
        ("reverse", ["down", "left"]),
        ("curved", ["up", "right"]),
    ]:
        n = 120 if name in ("early", "climb") else 300
        frames, fps = record(
            "steps", "climb" if name == "stairs" else name, keys, n, rom=path
        )
        steps = np.abs(np.diff(np.asarray(frames)[:, :80].mean((1, 2, 3))))
        controls.append(
            dict(
                route=name,
                fps=fps,
                jumps15=int((steps >= 15).sum()),
                largest=round(float(steps.max()), 3),
            )
        )
    save("shade-motion", controls)


if __name__ == "__main__":
    run()
