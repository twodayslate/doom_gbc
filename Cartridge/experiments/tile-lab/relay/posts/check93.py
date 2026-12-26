"""Compare actual grid draws at the shared writer exit, including active clip triples.

The primary directory is suppressed only in emulator memory. The menu state is
restored before every pose. This test deliberately ignores raw post encoding.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path

import numpy as np

from check92 import DEFAULT as BEFORE
from compare_grid90 import watch
from depth import snapshot
import expand
from measure90 import VIEW_SHARED, camera, shots

AFTER = BEFORE.parent.parent / "posts/both.gbc"
PLANE = 20 * 14


def poses(level):
    matched = [s for s in shots()[0] if s.background]
    assert len(matched) == 123
    for s in matched:
        x, y, yaw = s.camera[:3]
        yield "matched", s.name, x - level.ox, level.oy - y, yaw, s.opened

    # Probe within one unit of both sides of each transition, plus two
    # positions farther out. Include oblique views and the reverse heading.
    for group, edges, center, angles in [
        ("stairs", range(928, 1121, 32), 1232, (0, 107, 123, 128, 133, 145)),
        ("computer", (2944, 2976, 3008), 432, (0, 7, 128, 220, 238, 249)),
    ]:
        for edge in edges:
            for dx, dy in ((-12, -13), (-1, 0), (1, 0), (12, 13)):
                x, y = edge + dx, center + dy
                assert level.open[y // 16, x // 16]
                for yaw in angles:
                    yield group, f"{group}-{x}-{y}-{yaw}", x, y, yaw, ()


def sweep(level):
    """Stratify the first half by sector and sample the open grid for the rest.

    Visit all 256 headings under default doors, then again at other positions
    with all four shutters raised. These poses are independent of the PC suite.
    """
    rng = np.random.default_rng(93)
    cells = np.argwhere(level.open)
    sectors = np.unique(level.grid[level.open])
    assert len(sectors) == 64
    points = []
    for sector in sectors:
        subset = np.argwhere(level.grid == sector)
        points.extend(subset[rng.choice(len(subset), 4, replace=True)])
    points.extend(cells[rng.choice(len(cells), 256, replace=False)])
    for i, (row, col) in enumerate(points):
        x = 16 * int(col) + int(rng.integers(1, 16))
        y = 16 * int(row) + int(rng.integers(1, 16))
        yaw = i % 256
        opened = (4, 68, 76, 81) if i >= 256 else ()
        group = "raised_doors" if opened else "default_doors"
        yield group, f"{group}-{x}-{y}-{yaw}", x, y, yaw, opened


def capture(rom, cameras=poses):
    cam = camera(rom)
    gb = cam.gb
    m = gb.memory
    paths, draws, errors = [], [], []

    def finished(_):
        try:
            key, sectors, light, body = snapshot(gb, wide=True, individual=True)
            # snapshot() records all 40 samples plus the live clip triples,
            # then 14 rows each of tile IDs and attributes, excluding padding.
            clips = bytes(m[7, 0xD3C0:0xD3D4])
            assert max(clips) <= 8
            draws.append(
                ((key, sectors, light, body[: -2 * PLANE]), clips, body[-2 * PLANE :])
            )
        except Exception as exc:
            errors.append(exc)  # Native callbacks can suppress Python exceptions.

    frames = {}
    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        watch(gb, "grid", paths.append)
        gb.hook_register(118, 0x4430, finished, None)
        for group, label, x, y, yaw, opened in cameras(cam.m):
            paths.clear()
            draws.clear()
            cam.view(x, y, yaw, VIEW_SHARED, opened=opened)
            if errors:
                raise errors[0]
            assert draws and paths == ["probe", "grid"] * len(draws), (label, paths)
            assert (group, label) not in frames
            frames[group, label] = draws.copy()
    finally:
        gb.stop(save=False)
    return frames


def verify(before, after):
    assert before.keys() == after.keys()
    totals = {}
    for (group, label), baseline in before.items():
        c = totals.setdefault(group, Counter())
        c["poses"] += 1
        trial = after[group, label]
        assert len(baseline) == len(trial), (label, len(baseline), len(trial))
        for i, (old, new) in enumerate(zip(baseline, trial, strict=True)):
            state, clips, cells = old
            assert new[:2] == (state, clips), (
                label,
                i,
                "depth, clip, material or lighting",
            )
            if new[2] != cells:
                j = next(
                    j
                    for j, (a, b) in enumerate(zip(cells, new[2], strict=True))
                    if a != b
                )
                y, x = divmod(j % PLANE, 20)
                plane = "tile" if j < PLANE else "attribute"
                raise AssertionError((label, i, plane, x, y, cells[j], new[2][j]))
            c["draws"] += 1
            c["depth_samples"] += 40
            c["clip_triples"] += sum(clips)
            c["multi_clip_columns"] += sum(n > 1 for n in clips)
            c["max_clips"] = max(c["max_clips"], max(clips))
            c["identical_bytes"] += len(cells)
    assert all(row["multi_clip_columns"] for row in totals.values())
    return totals


def run(path=AFTER, *, use_sweep=False):
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    cameras = sweep if use_sweep else poses
    rows = verify(capture(old, cameras), capture(new, cameras))
    kind = "sweep" if use_sweep else "equivalence"
    assert sum(c["poses"] for c in rows.values()) == (512 if use_sweep else 363)
    prefix = "" if path.stem == "both" else path.stem + "-"
    with (path.parent / f"{prefix}{kind}.csv").open("w", newline="") as f:
        out = csv.DictWriter(
            f,
            fieldnames=[
                "group",
                *next(iter(rows.values())),
                "before_sha256",
                "after_sha256",
            ],
            lineterminator="\n",
        )
        out.writeheader()
        for group, counts in rows.items():
            out.writerow(
                dict(
                    group=group,
                    **counts,
                    before_sha256=sha256(old).hexdigest(),
                    after_sha256=sha256(new).hexdigest(),
                )
            )
            print(group, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=AFTER)
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="run a separate 512-camera sector and door sweep",
    )
    args = parser.parse_args()
    run(args.path, use_sweep=args.sweep)
