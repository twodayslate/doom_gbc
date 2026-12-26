"""Compare the four column counts at identical first-level camera positions.

Run from Cartridge with the project's PyBoy interpreter. --capture refreshes
the paired captures and reports. With no flags, re-score existing captures
after verifying ROM digests. --smoke tests just the published 20-column ROM.
"""

import argparse
import csv
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

# Select the pixel audit explicitly even when the full-grid tools are on PATH.
HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent / "pixel-audit"
sys.path[:0] = [
    str(AUDIT),
    str(HERE.parents[1] / "tests"),
    str(HERE.parents[1] / "tools"),
]
from compare_fast_views import NAMES, font  # noqa: E402
from frames import LAB, Wad, capture, digest, shots  # noqa: E402
from score import average, difference, pair, save, scores, surfaces  # noqa: E402

OUT = Path("build/column-width")
ROMS = {20: "Glide", 40: "Width40", 80: "Width80", 160: "Width160"}
TITLE = {**NAMES, "E1M1": "Level start", "climb-235": "Mid-climb"}
VIEWS = (
    "E1M1",
    "entrance",
    "stairs-bottom",
    "climb-235",
    "stairs-top",
    "toxic-walkway",
    "door-closed",
    "door-open",
    "computer",
)
GRIDS = ("pc-4x4", "native")


def get_frames(width, refs, refresh):
    rom = Path("build/split-view") / (ROMS[width] + ".gbc")
    checksum = digest(rom)
    target = OUT / f"{ROMS[width]}-frames.npz"
    if refresh:
        wad = Wad(Path(os.environ.get("WAD", LAB / "round4/geometry-fixture.wad")))
        data = capture(rom, 5, wad, refs)
        # Compare the spawn state as well as the explicit camera fixtures.
        poses = np.array([(*data[s.name][3], *data[s.name][1:3]) for s in refs])
        assert digest(rom) == checksum, f"{rom} changed during capture"
        np.savez_compressed(
            target,
            checksum=checksum,
            poses=poses,
            **{s.name: data[s.name][0] for s in refs},
        )
    with np.load(target) as saved:
        if saved["checksum"].item() != checksum:
            raise ValueError(f"Stale capture for {rom}. Repeat with --capture.")
        return saved["poses"], {s.name: saved[s.name] for s in refs}, checksum


def compare(refs, frames, poses):
    rows = []
    for s, (x, y, yaw, sector, eye) in zip(refs, poses, strict=True):
        bound = dict(surfaces(s.labels))["boundary"] if s.background else None
        for grid in GRIDS:
            pc, base = pair(s.pc, frames[20][s.name], grid)
            control = scores(pc, base)
            for w, by_name in frames.items():
                actual = by_name[s.name]
                changed = np.any(actual != base, axis=2)
                result = scores(pc, actual)
                n = int(bound.sum()) if bound is not None else 0
                hits = int((difference(pc, actual)[bound] <= 2).sum()) if n else 0
                rows.append(
                    dict(
                        columns=w,
                        grid=grid,
                        name=s.name,
                        group=s.group,
                        x=x,
                        y=y,
                        yaw=yaw,
                        sector=sector,
                        eye=eye,
                        **result,
                        boundary_samples=n,
                        boundary_matches=hits,
                        boundary_pct=100 * hits / n if n else "",
                        changed_pixels=int(changed.sum()),
                        delta_matches=result["matches"] - control["matches"],
                    )
                )
    return rows


def summarize(rows, widths):
    out = []
    for w in widths:
        for grid in GRIDS:
            for group, tags in (
                ("scenery", ("rooms", "edges", "stairs", "portals")),
                ("landmarks", ("rooms",)),
                ("actors", ("climb", "start")),
            ):
                subset = [
                    r
                    for r in rows
                    if r["columns"] == w and r["grid"] == grid and r["group"] in tags
                ]
                tested = sum(r["boundary_samples"] for r in subset)
                hits = sum(r["boundary_matches"] for r in subset)
                changed = sum(r["changed_pixels"] for r in subset)
                out.append(
                    dict(
                        columns=w,
                        grid=grid,
                        group=group,
                        **average(subset),
                        boundary_samples=tested,
                        boundary_matches=hits,
                        boundary_pct=100 * hits / tested if tested else "",
                        changed_frames=sum(r["changed_pixels"] > 0 for r in subset),
                        changed_pixels=changed,
                        changed_pct=100 * changed / sum(r["samples"] for r in subset),
                        more_matches=sum(r["delta_matches"] > 0 for r in subset),
                        fewer_matches=sum(r["delta_matches"] < 0 for r in subset),
                    )
                )
    return out


def verify_baseline(rows):
    with (AUDIT / "frames.csv").open() as stream:
        prior = {
            (r["name"], r["grid"]): r
            for r in csv.DictReader(stream)
            if r["build"] == "Glide"
        }
    for r in rows:
        if r["columns"] == 20:
            old = prior[r["name"], r["grid"]]
            for key in ("matches", "exact555_pct", "mirror_pct", "mae"):
                assert abs(float(old[key]) - r[key]) < 0.0000051, (
                    r["name"],
                    r["grid"],
                    key,
                )
    print("20-column capture agrees with every prior first-level score.")


def sheet(out, refs, frames, rows, keys, scale, *, dense=False):
    """Only enlarge by whole pixels. The PC panel is exactly what was scored."""
    pc = {s.name: pair(s.pc, frames[20][s.name], "pc-4x4")[0] for s in refs}
    values = {
        (r["name"], r["columns"]): r["match_pct"] for r in rows if r["grid"] == "pc-4x4"
    }
    width, height = 160 * scale, 112 * scale
    gap, margin = 10 * scale, 14 * scale
    columns = [
        "PC  /  4×4",
        "20 columns" if dense else "Before  /  20",
        *[f"{w} columns" for w in frames if w != 20],
    ]
    panel_width = len(columns) * (width + gap) - gap + 2 * margin
    row = height + 22 + 10 * scale
    top = 63 + 20 * scale
    page = Image.new("RGB", (panel_width, top + row * len(keys) + margin), "#10151f")
    pen = ImageDraw.Draw(page)
    white, muted, green, amber = "#f7f9ff", "#aabbd1", "#60e1ca", "#ffc15a"

    def put(x, y, s, size, color=white, anchor="lt"):
        pen.text((x, y), s, font=font(size), fill=color, anchor=anchor)

    heading = (
        "Fixed camera   /   1,024 directions"
        if dense
        else "First level   /   Column width"
    )
    put(margin, margin, heading, 16 + 5 * scale)
    if len(frames) > 1:
        put(
            panel_width - margin,
            margin + 3,
            "Match within two RGB555 levels per channel",
            11 + 3 * scale,
            muted,
            "rt",
        )
    for i, label in enumerate(columns):
        put(
            margin + i * (width + gap),
            top - 15 - 7 * scale,
            label,
            11 + 4 * scale,
            muted if not i else white,
        )
    for j, k in enumerate(keys):
        y = top + j * row
        pen.line((margin, y, panel_width - margin, y), fill="#334256")
        put(margin, y + 6, TITLE.get(k, k), 11 + 4 * scale)
        for i, w in enumerate([0, *frames]):
            x = margin + i * (width + gap)
            if w:
                rate = values[k, w]
                put(
                    x,
                    y + 6,
                    f"{rate:.2f}%",
                    11 + 4 * scale,
                    green if rate >= 50 else amber,
                )
            img = frames[w][k] if w else pc[k]
            page.paste(
                Image.fromarray(img).resize((width, height), Image.Resampling.NEAREST),
                (x, y + 20 + 5 * scale),
            )
    page.save(out)


def detail(out, refs, frames):
    """Use the same 40 × 28 crop in all panels. Locate it without the reference."""
    keys = ("stairs-top", "toxic-walkway", "computer")
    source = {s.name: s.pc for s in refs}
    page = Image.new("RGB", (1080, 86 + len(keys) * 182), "#10151f")
    pen = ImageDraw.Draw(page)

    def put(x, y, s, size=16, color="#f7f9ff"):
        pen.text((x, y), s, font=font(size), fill=color, anchor="lt")

    put(20, 18, "Whole-level cache   /   Edge detail", 22)
    put(662, 22, "40 × 28 crops enlarged 5× with nearest sampling", 16, "#aabbd1")
    for i, title in enumerate(
        ["PC  /  4×4", "Before  /  20", "40 columns", "80 columns", "160 columns"]
    ):
        put(20 + i * 210, 55, title, 18, "#60e1ca" if not i else "#f7f9ff")
    for j, k in enumerate(keys):
        base = frames[20][k]
        changes = sum(
            np.any(frames[w][k] != base, axis=2).astype(int) for w in frames if w != 20
        )
        windows = np.lib.stride_tricks.sliding_window_view(changes, (28, 40)).sum(
            (-2, -1)
        )
        y, x = np.unravel_index(windows.argmax(), windows.shape)
        top = 86 + j * 182
        pen.line((20, top, 1060, top), fill="#334256")
        put(20, top + 7, TITLE.get(k, k))
        put(230, top + 7, f"Crop starts at ({x}, {y})", 15, "#aabbd1")
        pictures = [pair(source[k], base, "pc-4x4")[0], *(frames[w][k] for w in frames)]
        for i, pic in enumerate(pictures):
            crop = Image.fromarray(pic[y : y + 28, x : x + 40])
            page.paste(
                crop.resize((200, 140), Image.Resampling.NEAREST),
                (20 + i * 210, top + 29),
            )
    page.save(out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--capture", action="store_true", help="Refresh captures from each ROM"
    )
    p.add_argument("--smoke", action="store_true", help="Recapture and test only Glide")
    args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    refs = [s for s in shots()[0] if s.group != "start" or s.name == "E1M1"]
    assert len(refs) == 127 and sum(s.background for s in refs) == 123
    frames = {}
    hashes = []
    for w in [20] if args.smoke else ROMS:
        poses, frames[w], checksum = get_frames(w, refs, args.capture or args.smoke)
        hashes.append(f"{checksum}  {ROMS[w]}.gbc\n")
        if w == 20:
            control = poses
        else:
            assert np.array_equal(poses, control), w
        print(w, "columns", len(frames[w]), "views", checksum[:12], flush=True)
    rows = compare(refs, frames, control)
    verify_baseline(rows)
    stats = summarize(rows, frames)
    for r in stats:
        if r["group"] == "scenery" and r["grid"] == "pc-4x4":
            print(
                r["columns"],
                f"{r['match_pct']:.3f}% matched, {r['boundary_pct']:.3f}% on boundaries, {r['changed_frames']} views changed",
            )
    if args.smoke:
        sheet(OUT / "smoke.png", refs, frames, rows, VIEWS[:3], 1)
        return
    save(OUT / "scores.csv", rows)
    save(OUT / "summary.csv", stats)
    (OUT / "comparison-hashes.txt").write_text("".join(hashes))
    sheet(OUT / "comparisons.png", refs, frames, rows, VIEWS, 2)
    detail(OUT / "detail.png", refs, frames)
    sheet(
        OUT / "compact.png",
        refs,
        frames,
        rows,
        ("stairs-top", "toxic-walkway", "computer"),
        1,
    )


if __name__ == "__main__":
    main()
