"""Score time-aligned, lossless PC Doom and GBC frames. Requires NumPy and Pillow."""

import argparse
import csv
from pathlib import Path

import numpy as np
from PIL import Image


SOURCE_GRIDS = {f"pc-{n}x{n}": n for n in (2, 4, 6, 8, 12, 16, 24, 32)}


def reference_view(pc, grid="native"):
    """Align the PC play area to the cartridge, keeping averaged blocks sharp."""
    source = Image.fromarray(pc[:168])
    if grid in SOURCE_GRIDS:
        block = SOURCE_GRIDS[grid]
        # Expand each mean across its original footprint before alignment.
        # Partial blocks at the bottom/right keep the correct pixel width.
        cells = source.reduce(block)
        lattice = cells.resize((cells.width * block, cells.height * block), Image.Resampling.NEAREST)
        return lattice.crop((0, 0, *source.size)).resize((160, 112), Image.Resampling.NEAREST)
    aligned = source.resize((160, 112), Image.Resampling.BOX)
    if grid == "aligned-2x2":
        return aligned.reduce(2).resize(aligned.size, Image.Resampling.NEAREST)
    if grid != "native":
        raise ValueError(f"Unknown reference grid {grid}")
    return aligned


def pixel_scores(gbc, pc, grid="native"):
    """Use the complete play area at native GBC resolution, including visible sprites."""
    target = np.asarray(reference_view(pc, grid))
    actual = gbc[:112]
    target5 = (target >> 3).astype(np.int16)
    actual5 = (actual >> 3).astype(np.int16)
    error = np.abs(target5 - actual5).max(axis=2)
    matched = error <= 2
    # A mirrored frame preserves colors and the floor/ceiling split while
    # moving objects and most doorways to the wrong place.
    mirrored = np.abs(target5 - actual5[:, ::-1]).max(axis=2) <= 2
    hud = np.asarray(Image.fromarray(pc[168:]).resize((160, 32), Image.Resampling.BOX))
    hud_match = np.abs((hud >> 3).astype(np.int16) - (gbc[112:] >> 3)).max(axis=2) <= 2
    return {
        "match_pct": 100 * matched.mean(),
        "exact_rgb555_pct": 100 * (error == 0).mean(),
        "exact_rgb888_pct": 100 * (actual == target).all(axis=2).mean(),
        "mirrored_pct": 100 * mirrored.mean(),
        "with_hud_pct": 100 * (matched.sum() + hud_match.sum()) / (160 * 144),
    }


def score_frames(gbc, pc, grid="native"):
    count = len(gbc)
    if not count or gbc.shape != (count, 144, 160, 3) or pc.shape != (count, 200, 320, 3):
        raise ValueError("Expected paired GBC (N,144,160,3) and PC (N,200,320,3) frames")
    if gbc.dtype != np.uint8 or pc.dtype != np.uint8:
        raise ValueError("Both inputs must contain lossless 8-bit RGB pixels")
    for i in range(count):
        changed = i == 0 or not np.array_equal(gbc[i, :112], gbc[i - 1, :112])
        yield {"frame": i + 1, "changed": int(changed), **pixel_scores(gbc[i], pc[i], grid)}


def mission_start_frames(rom):
    from pyboy import PyBoy
    from benchmark_fps import tap

    frames = []
    for mission in range(1, 10):
        gb = PyBoy(str(rom), window="null", sound_emulated=False)
        try:
            gb.set_emulation_speed(0)
            gb.tick(180, False)
            if mission == 1:
                tap(gb, "start")
            else:
                tap(gb, "select")
                for _ in range(mission - 1):
                    tap(gb, "right")
                tap(gb, "a")
            gb.tick(50, True)
            frames.append(gb.screen.ndarray[:, :, :3].copy())
        finally:
            gb.stop(save=False)
    return np.stack(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--mission-starts", type=Path, metavar="ROM",
                        help="Boot all nine missions and compare their entrances with recorded PC views")
    inputs.add_argument("--gbc", type=Path, help="Lossless GBC RGB frames in .npy format")
    parser.add_argument("--pc", type=Path, help="Time-aligned PC RGB frames in .npy format, used with --gbc")
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--reference-grid", choices=("native", *SOURCE_GRIDS, "aligned-2x2"),
                        default="pc-4x4", help="Choose the PC pixel block size and when to align it to GBC")
    parser.add_argument("--minimum", type=float, default=50, help="Required match percentage on every frame")
    args = parser.parse_args()
    if bool(args.gbc) != bool(args.pc):
        parser.error("--gbc and --pc must be used together")
    if args.mission_starts:
        reference = Path(__file__).parent / "fixtures" / "pc-mission-starts.npz"
        with np.load(reference) as fixture:
            rows = list(score_frames(mission_start_frames(args.mission_starts), fixture["rgb"], args.reference_grid))
        for row in rows:
            print(f"E1M{row['frame']}  {row['match_pct']:.2f}%")
    else:
        rows = list(score_frames(np.load(args.gbc, mmap_mode="r"), np.load(args.pc, mmap_mode="r"),
                                 args.reference_grid))
    if args.csv:
        with args.csv.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            for row in rows:
                writer.writerow({k: round(v, 5) for k, v in row.items()})
    scores = np.array([row["match_pct"] for row in rows])
    passed = np.count_nonzero(scores >= args.minimum)
    print(f"Mean {scores.mean():.2f}%, median {np.median(scores):.2f}%, "
          f"min {scores.min():.2f}% (frame {scores.argmin()+1}), max {scores.max():.2f}%")
    print(f"{passed}/{len(rows)} frames reached {args.minimum:g}%")
    return int(passed != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
