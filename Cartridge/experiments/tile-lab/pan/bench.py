"""Build and verify a two-pixel-per-refresh circular CGB strip."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from pyboy import PyBoy

SOURCE = Path(__file__).resolve().with_name("pan.asm")
HZ = 4194304 / 70224
N = 320


def load(path):
    with np.load(path) as source:
        maps, tiles, palette = (source[k] for k in ("maps", "tiles", "palette"))
    assert maps.shape == (2, 14, 80) and maps.dtype == np.uint8
    assert (
        0 < len(tiles) <= 512
        and tiles.shape == (len(tiles), 16)
        and tiles.dtype == np.uint8
    )
    assert (
        palette.shape == (8, 4)
        and palette.dtype == np.dtype("<u2")
        and palette.max() < 32768
    )
    assert (maps[0].astype(int) + (maps[1].astype(int) & 8) * 32).max() < len(tiles)
    return maps, tiles, palette


def build(out, maps, tiles, palette):
    (out / "strip.bin").write_bytes(maps.transpose(2, 0, 1).tobytes())
    (out / "patterns.bin").write_bytes(tiles.tobytes().ljust(8192, b"\0"))
    (out / "palette.bin").write_bytes(palette.tobytes())
    colors = (palette[:, 0, None] >> [0, 5, 10]) & 31
    fill = int((colors @ [3, 6, 1]).argmin())

    def run(*args):
        subprocess.run(args, check=True, cwd=out)

    run("rgbasm", "-Werror", "-D", f"FILL_PALETTE={fill}", "-o", "pan.o", SOURCE)
    run("rgblink", "-n", "pan.sym", "-o", "pan.gbc", "pan.o")
    run("rgbfix", "-v", "-C", "-p", "0xff", "-t", "PAN BENCH", "pan.gbc")
    return out / "pan.gbc"


def decode(maps, tiles, palette):
    ids, attrs = maps
    indices = ids.astype(int) + (attrs.astype(int) & 8) * 32
    bits = np.unpackbits(tiles[indices].reshape(14, 80, 8, 2, 1), axis=-1)
    pixels = bits[:, :, :, 0] + (bits[:, :, :, 1] << 1)
    for flag, axis in [(32, -1), (64, -2)]:
        rev = (attrs & flag) != 0
        pixels[rev] = np.flip(pixels[rev], axis=axis)
    rgb = (
        palette[(attrs & 7)[:, :, None, None], pixels]
        .transpose(0, 2, 1, 3)
        .reshape(112, 640)
    )
    return (((rgb[:, :, None] >> [0, 5, 10]) & 31) << 3).astype("u1")


def verify(path, reference):
    frames = np.empty((N, 112, 160, 3), "u1")
    rows = []
    count = 0
    gb = PyBoy(str(path), window="null", sound_emulated=False, log_level="ERROR")
    gb.set_emulation_speed(0)
    try:
        for tick in range(1, 1800):
            gb.tick(1, True)
            r = gb.memory
            if not (r[0xC002] & 128):
                continue
            idx = r[0xC000] + r[0xC001] * 256 - 1
            if idx < 0 or (count and idx == (count - 1) % N):
                continue
            assert idx == count % N and r[0xC005] == (count * 2) % 256, (
                count,
                idx,
                r[0xC005],
            )
            assert not r[0xC003] and 144 <= r[0xC006] < 153
            rgb = gb.screen.ndarray[:112, :, :3].copy()
            expected = reference[:, (idx * 2 + np.arange(160)) % 640]
            wrong = int(np.any(rgb != expected, axis=-1).sum())
            if wrong:
                np.savez(
                    path.with_name("failure.npz"), idx=idx, rgb=rgb, expected=expected
                )
                raise AssertionError((tick, count, idx, wrong))
            if count == 2 * N:
                break
            if count < N:
                frames[idx] = rgb
                rows.append(
                    dict(
                        index=idx,
                        refresh=tick,
                        x=idx * 2,
                        scx=r[0xC005],
                        post_ly=r[0xC006],
                        column_bytes=28 if idx % 4 == 0 else 0,
                        wrong_pixels=wrong,
                    )
                )
            if count == N:
                wrap = tick
            count += 1
        else:
            raise RuntimeError((count, gb.register_file.PC, gb.memory[0xC000:0xC008]))
    finally:
        gb.stop(save=False)
    assert tick - wrap == N
    for i, r in enumerate(rows):
        nxt = rows[i + 1]["refresh"] if i + 1 < N else wrap
        r["hold_refreshes"] = nxt - r["refresh"]
        r["changed_pixels"] = int((frames[i] != frames[i - 1]).any(2).sum())
    return frames, rows


def run(inputs, out):
    out.mkdir(parents=True, exist_ok=True)
    data = load(inputs)
    path = build(out, *data)
    frames, rows = verify(path, decode(*data))
    np.savez_compressed(out / "frames.npz", frames=frames)
    with (out / "timing.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    elapsed = sum(r["hold_refreshes"] for r in rows)
    changes = sum(r["changed_pixels"] > 0 for r in rows)
    summary = dict(
        frames=N,
        verified=2 * N + 1,
        refreshes=elapsed,
        changes=changes,
        changed_fps=round(changes * HZ / elapsed, 4),
        published_fps=round(N * HZ / elapsed, 4),
        max_hold_refreshes=max(r["hold_refreshes"] for r in rows),
        wrong_pixels=0,
        last_write_max_ly=max(r["post_ly"] for r in rows),
        strip_bytes=sum(r["column_bytes"] for r in rows),
        tiles=len(data[1]),
        bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    print(json.dumps(summary, indent=2))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(args.inputs, args.out)
