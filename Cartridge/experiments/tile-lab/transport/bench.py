"""Assemble and time a CGB tile transport ROM. All timing is emulated time.

Run with the project's PyBoy interpreter from Cartridge:
    python experiments/tile-lab/transport/bench.py input.npz out_dir
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
from pyboy import PyBoy

SOURCE = Path(__file__).resolve().with_name("transport.asm")
HZ = 4194304 / 70224
BANK = 16384


def load(p):
    with np.load(p) as data:
        maps, tiles, palette = (data[k] for k in ("maps", "tiles", "palette"))
        n = len(maps)
        extra = data["extra"] if "extra" in data else np.zeros((n, 0, 16), "u1")
    assert maps.shape == (n, 2, 14, 20) and n > 0
    assert extra.ndim == 3 and extra.shape[0] == n and extra.shape[2] == 16
    assert 0 <= extra.shape[1] <= 56, "At most 56 replacements fit the tested budget"
    assert tiles.shape == (len(tiles), 16) and 0 < len(tiles) <= 512
    assert all(a.dtype == np.uint8 for a in (maps, tiles, extra))
    assert palette.shape == (8, 4) and palette.dtype == np.dtype("<u2")
    assert np.max(palette) < 32768
    indices = maps[:, 0].astype(int) + (maps[:, 1].astype(int) & 8) * 32
    valid = (indices < len(tiles)) | (indices >= 512 - extra.shape[1])
    assert np.all(valid), "Map references missing pattern"
    return maps, np.pad(tiles, ((0, 512 - len(tiles)), (0, 0))), palette, extra


def build(out, maps, tiles, palette, extra, *, emulate_stall=False):
    n, scratch = len(maps), extra.shape[1]
    stride = 896 + 16 * scratch
    per_bank = BANK // stride
    banks = (n + per_bank - 1) // per_bank
    assert banks <= 511, f"At most {per_bank * 511} frames fit"
    raw = np.zeros((banks, BANK), "u1")
    rows = np.pad(maps, ((0, 0), (0, 0), (0, 0), (0, 12))).reshape(n, 896)
    frames = np.concatenate([rows, extra.reshape(n, -1)], axis=1)
    for i in range(banks):
        data = frames[i * per_bank : (i + 1) * per_bank].ravel()
        raw[i, : len(data)] = data
    (out / "patterns.bin").write_bytes(tiles.tobytes())
    (out / "palette.bin").write_bytes(palette.tobytes())
    colors = (palette[:, 0, None] >> [0, 5, 10]) & 31
    fill = int((colors @ [3, 6, 1]).argmin())

    def run(*args):
        subprocess.run(args, check=True, cwd=out)

    run(
        "rgbasm",
        "-Werror",
        *(["-D", "EMULATE_STALL=1"] if emulate_stall else []),
        "-D",
        f"FRAMES={n}",
        "-D",
        f"EXTRA={scratch}",
        "-D",
        f"FILL_PALETTE={fill}",
        "-o",
        "bench.o",
        SOURCE,
    )
    run("rgblink", "-n", "transport.sym", "-o", "transport.gbc", "bench.o")
    path = out / "transport.gbc"
    assert path.stat().st_size == BANK
    with path.open("ab") as f:
        f.write(raw.tobytes())
    run(
        "rgbfix",
        "-v",
        "-C",
        "-p",
        "0xff",
        "-t",
        "TILE BENCH",
        "-m",
        "0x19",
        "transport.gbc",
    )
    return path, stride, banks


def decode(maps, tiles, palette, extra):
    """Independent decode of the submitted data, before ROM packing."""
    patterns = tiles.copy()
    for frame, (ids, attrs) in enumerate(maps):
        if extra.shape[1]:
            patterns[-extra.shape[1] :] = extra[frame]
        indices = ids.astype(int) + (attrs.astype(int) & 8) * 32
        bits = np.unpackbits(patterns[indices].reshape(14, 20, 8, 2, 1), axis=-1)
        pixels = bits[:, :, :, 0] + (bits[:, :, :, 1] << 1)
        rev = (attrs & 32) != 0
        pixels[rev] = pixels[rev, :, ::-1]
        rev = (attrs & 64) != 0
        pixels[rev] = pixels[rev, ::-1]
        pixels = palette[(attrs & 7)[:, :, None, None], pixels]
        rgb = pixels.transpose(0, 2, 1, 3).reshape(112, 160)
        yield (((rgb[:, :, None] >> [0, 5, 10]) & 31) << 3).astype("u1")


def verify(out, path, maps, tiles, palette, extra):
    gb = PyBoy(str(path), window="null", sound_emulated=False, log_level="ERROR")
    gb.set_emulation_speed(0)
    n = len(maps)
    frames = np.empty((n, 112, 160, 3), "u1")
    expected = decode(maps, tiles, palette, extra)
    rows = []
    index = -1
    page = None
    try:
        for tick in range(1, 300 + 3 * n):
            gb.tick(1, True)
            if not (gb.memory[0xC002] & 0x80):
                continue
            index = gb.memory[0xC000] + gb.memory[0xC001] * 256 - 1
            if index < 0:
                continue
            # At tick boundaries FF40 already selects the *next* page.
            # Track flips as well as frame IDs for a one-frame loop.
            current_page = gb.memory[0xFF40] & 8
            if page == current_page and rows[-1]["index"] == index:
                continue
            if page == current_page:
                raise AssertionError("Frame index advanced without a page flip")
            page = current_page
            if index != len(rows) % n:
                raise AssertionError((tick, index, len(rows), gb.register_file.PC))
            if gb.memory[0xC003]:
                raise AssertionError("ROM reported a transfer outside VBlank")
            rgb = gb.screen.ndarray[:112, :, :3].copy()
            # Include the last to first transition and verify the ROM rewinds.
            goal = next(expected) if len(rows) < n else frames[0]
            wrong = int(np.any(rgb != goal, axis=-1).sum())
            if wrong:
                np.savez(out / "failure.npz", index=index, actual=rgb, expected=goal)
                raise AssertionError((tick, index, wrong, "unexpected RGB pixels"))
            if len(rows) == n:
                break
            frames[index] = rgb
            rows.append(dict(index=index, refresh=tick, wrong_pixels=wrong))
        else:
            raise RuntimeError(
                (index, len(rows), gb.memory[0xC000:0xC008], gb.register_file.PC)
            )
    finally:
        gb.stop(save=False)
    for i, r in enumerate(rows):
        nxt = rows[i + 1]["refresh"] if i + 1 < n else tick
        r["hold_refreshes"] = nxt - r["refresh"]
        r["changed_pixels"] = int((frames[i] != frames[i - 1]).any(2).sum())
    np.savez_compressed(out / "frames.npz", frames=frames)
    with (out / "timing.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def run(inputs, out, *, emulate_stall=False):
    out.mkdir(parents=True, exist_ok=True)
    data = load(inputs)
    path, stride, banks = build(out, *data, emulate_stall=emulate_stall)
    rows = verify(out, path, *data)
    elapsed = sum(r["hold_refreshes"] for r in rows)
    changes = sum(r["changed_pixels"] > 0 for r in rows)
    summary = dict(
        frames=len(rows),
        refreshes=elapsed,
        changes=changes,
        changed_fps=round(changes * HZ / elapsed, 4),
        published_fps=round(len(rows) * HZ / elapsed, 4),
        max_page_hold_refreshes=max(r["hold_refreshes"] for r in rows),
        wrong_pixels=sum(r["wrong_pixels"] for r in rows),
        frame_bytes=stride,
        map_banks=banks,
        dma_t_cycles_double=stride // 16 * 64,
        conservative_t_cycles_double=stride // 16 * 64 + 1200,
        vblank_t_cycles_double=9120,
        bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    if emulate_stall:
        summary["pyboy_added_t_cycles"] = (stride + 12) * 4
    print(json.dumps(summary, indent=2))
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("inputs", type=Path)
    args.add_argument("out", type=Path)
    options = args.parse_args()
    run(options.inputs, options.out)
