"""Score fixed image coordinates. No spatial registration or brightness fitting."""

import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from benchmark_fidelity import reference_view
from frames import OUT, ROMS, shots

GRIDS = ("native", "pc-4x4", "pc-8x8", "both-4x4")


def pair(pc, gb, grid):
    assert pc.shape == (168, 320, 3) and gb.shape == (112, 160, 3)
    assert pc.dtype == gb.dtype == np.uint8
    if grid == "both-4x4":
        return np.asarray(reference_view(pc).reduce(4)), np.asarray(
            Image.fromarray(gb).reduce(4)
        )
    return np.asarray(reference_view(pc, grid)), gb


def difference(ref, actual):
    """Largest absolute channel difference in GBC levels, safe on unsigned input."""
    return np.abs((ref >> 3).astype(np.int16) - (actual >> 3)).max(axis=-1)


def scores(ref, actual):
    delta = difference(ref, actual)
    mirrored = difference(ref, actual[:, ::-1])
    count = int((delta <= 2).sum())
    return dict(
        samples=delta.size,
        matches=count,
        match_pct=100 * count / delta.size,
        pass50=int(2 * count >= delta.size),
        exact555_pct=100 * (delta == 0).mean(),
        exact888_pct=100 * np.all(ref == actual, axis=-1).mean(),
        mirror_pct=100 * (mirrored <= 2).mean(),
        mae=np.abs(actual.astype(np.int16) - ref).mean(),
    )


def surfaces(label):
    """PC surface interiors and transition bands. No GBC information drives the masks."""
    ids = np.asarray(
        Image.fromarray(label).resize((160, 112), Image.Resampling.NEAREST)
    )
    # 4,5,6 indicate wall orientation. Preserve distinct lower wall faces.
    ids = np.where((ids == 5) | (ids == 6), 4, ids)
    p = np.pad(ids, 1, mode="edge")
    boundary = np.any(
        np.lib.stride_tricks.sliding_window_view(p, (3, 3)) != ids[..., None, None],
        axis=(-2, -1),
    )
    yield "boundary", boundary
    for kind, name in (
        (1, "floor"),
        (2, "ceiling"),
        (3, "sky"),
        (4, "wall"),
        (7, "other"),
        (8, "lower wall"),
    ):
        yield name, (ids == kind) & ~boundary


def save(path, rows):
    with Path(path).open("w") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(
                {k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()}
            )


def average(data):
    matches = np.array([r["match_pct"] for r in data])
    assert len({r["samples"] for r in data}) == 1
    return dict(
        frames=len(matches),
        passed=sum(r["pass50"] for r in data),
        **{
            k: float(np.mean([r[k] for r in data]))
            for k in ("match_pct", "exact555_pct", "exact888_pct", "mirror_pct", "mae")
        },
        minimum=matches.min(),
        median=np.median(matches),
        maximum=matches.max(),
        worst=data[matches.argmin()]["name"],
    )


def compare():
    refs, _ = shots()
    meta = json.loads((OUT / "poses.json").read_text())
    rows, by_face, stats = [], [], []
    for name in ROMS:
        with np.load(OUT / f"{name}.npz") as frames:
            for s in refs:
                sec, eye, xyz = meta[name][s.name]
                assert xyz == meta["Glide"][s.name][2]
                if s.camera:
                    assert tuple(xyz) == s.camera[:3] and eye == s.camera[5]
                frame = frames[s.name]
                common = dict(
                    build=name,
                    name=s.name,
                    group=s.group,
                    x=xyz[0],
                    y=xyz[1],
                    yaw=xyz[2],
                    eye=eye,
                    sector=sec,
                    pc_sector=s.camera[3] if s.camera else "",
                )
                for grid in GRIDS:
                    ref, actual = pair(s.pc, frame, grid)
                    rows.append(dict(**common, grid=grid, **scores(ref, actual)))
                    if grid != "pc-4x4" or not s.background:
                        continue
                    d = difference(ref, actual)
                    pixels = 0
                    for face, mask in surfaces(s.labels):
                        if not mask.any():
                            continue
                        pixels += mask.sum()
                        by_face.append(
                            dict(
                                build=name,
                                name=s.name,
                                surface=face,
                                samples=int(mask.sum()),
                                matches=int((d[mask] <= 2).sum()),
                            )
                        )
                    assert pixels == d.size
        for grid in GRIDS:
            sub = [r for r in rows if r["build"] == name and r["grid"] == grid]
            for label, subset in (
                (
                    "scenery",
                    [r for r in sub if r["group"] not in ("start", "climb")],
                ),
                ("landmarks", [r for r in sub if r["group"] == "rooms"]),
                (
                    "other scenery",
                    [r for r in sub if r["group"] in ("portals", "stairs", "edges")],
                ),
                (
                    "first level with actors",
                    [r for r in sub if r["group"] == "climb" or r["name"] == "E1M1"],
                ),
                ("episode starts", [r for r in sub if r["group"] == "start"]),
            ):
                stats.append(
                    dict(build=name, grid=grid, group=label, **average(subset))
                )
    save(OUT / "frames.csv", rows)
    save(OUT / "summary.csv", stats)
    save(OUT / "surfaces.csv", by_face)
    face_totals = []
    for build in ROMS:
        for face in (
            "boundary",
            "wall",
            "lower wall",
            "floor",
            "ceiling",
            "sky",
            "other",
        ):
            a = [r for r in by_face if r["build"] == build and r["surface"] == face]
            count = sum(r["samples"] for r in a)
            if count:
                matches = sum(r["matches"] for r in a)
                face_totals.append(
                    dict(
                        build=build,
                        surface=face,
                        samples=count,
                        matches=matches,
                        match_pct=100 * matches / count,
                    )
                )
    save(OUT / "surface-summary.csv", face_totals)
    return stats


if __name__ == "__main__":
    for r in compare():
        if r["grid"] == "pc-4x4":
            print(
                r["build"],
                r["group"],
                round(r["match_pct"], 2),
                r["passed"],
                r["frames"],
            )
