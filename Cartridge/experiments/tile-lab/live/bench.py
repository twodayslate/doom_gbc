"""Native per-camera presentation test for shared tile maps.

Run from Cartridge with the PyBoy interpreter. Temporary diagnostic images
are linked one group at a time and discarded. The map lookup and transfers,
actor composition, sound and simulation all run on the emulated CPU.
"""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path[:0] = [
    str(ROOT / p)
    for p in ("experiments/panorama", "experiments/scene-tiles", "tests", "tools")
]

import compile_views as link  # noqa: E402
import measure  # noqa: E402
import headroom  # noqa: E402
from scene import Camera, m, points, raw, load, hook, output  # noqa: E402

NAMES = ("entry", "computer", "zigzag", "stairs", "walk")
# Keep the built-in solid colors, dynamic foreground slots, sky and HUD.
# Pinned v84 ROM offsets, verified against the actual loaded tile bytes.
SLOTS = [
    (0, i, 0x1FB600 + 16 * i if i < 160 else 0x2BA00 + 16 * (i - 160))
    for i in [*range(2, 8), *range(38, 69), *range(116, 256)]
    if i not in (148, 149, 160, 192, 224)
] + [(8, i, 0x3AEA28 + 16 * (i - 16)) for i in range(48, 128)]
COLORS = np.array([0, 1, 2, 3, 5], dtype="u1")
TRIALS = {
    "entry": {"turn": measure.trials["turn"], "fight": measure.trials["fight"]},
    "computer": {"computer": (*points["computer"], 188, "right+a", 240)},
    "zigzag": {"crossing": (*points["zigzag"], 28, "right+a", 240)},
    "stairs": {"stairs": (*points["stairs"], 64, "right", 240)},
    "walk": {
        "forward": measure.trials["forward"],
        "attack": measure.trials["attack"],
        "forward_short": (*measure.trials["forward"][:-1], 44),
        "attack_short": (*measure.trials["attack"][:-1], 44),
    },
}


def records(name, maps):
    # One independent frame per yaw or world Y. The live actor lookup
    # consumes exactly the same occlusion metadata as the reference v84.
    frames = load(name)[2]
    assert len(frames) == len(maps)
    for frame, cols in zip(frames, maps.transpose(0, 3, 1, 2), strict=True):
        for x, col in enumerate(cols):
            # Each pair of rows walks tile → attribute → attribute → tile.
            a = col.T.copy()
            a[1::2] = a[1::2, ::-1].copy()
            frame[x] = a.tobytes() + frame[x][28:]
    return frames


def archive(frames, base):
    # The bank allocator probes the remaining byte count with base=0.
    # Those requests can exceed 64 KiB and never need actual addresses.
    if base == 0:
        return (bytes(sum(42 + sum(map(len, f)) for f in frames)),)
    out = bytearray(2 * len(frames))
    for j, frame in enumerate(frames):
        index = len(out)
        out[2 * j : 2 * j + 2] = link.word(base + index)
        out.extend(bytes(40))
        for col in frame:
            out[index : index + 2] = link.word(base + len(out))
            out.extend(col)
            index += 2
    return out, b"", [len(frames), 20 * len(frames)]


def decoder(path):
    # Reuse the existing clip reader, retaining the MBC5 interrupt window
    # and the same entry/exit register contract. Only replace its art loop.
    shared = (link.X / "column.c").read_text()
    begin = shared.index("    ld h,d\n") + len("    ld h,d\n")
    end = shared.index("    .macro next_rows", begin)
    tail = shared[end:]
    assert tail.count("    pop bc\n    pop hl\n    ld a,c\n") == 1
    tail = tail.replace("    pop bc\n    pop hl\n    ld a,c\n", "    ld a,c\n")
    path.write_text(
        shared[:begin]
        + """    ld d,#0xd0
    ld e,c
    .macro two_rows
    ld a,(hl+)
    ld (de),a
    inc d
    inc d
    ld a,(hl+)
    ld (de),a
    set 5,e
    ld a,(hl+)
    ld (de),a
    dec d
    dec d
    ld a,(hl+)
    ld (de),a
    .endm
"""
        + tail
    )


def remap(maps):
    banks, ids = np.array(SLOTS, dtype=int)[:, :2].astype("u1").T
    result = maps.copy()
    result[:, 0] = ids[maps[:, 0]]
    attr = maps[:, 1]
    result[:, 1] = banks[maps[:, 0]] | (attr & 96) | COLORS[attr & 7]
    return result


def fixture(name, maps, tiles, palette, folder):
    def paint(buf):
        buf[0x3AEA00:0x3AEA28] = palette.astype("<u2").tobytes()
        for (_, _, p), tile in zip(SLOTS, tiles):
            buf[p : p + 16] = tile.tobytes()

    compile_code = link.compile_code

    def compile_custom(src, addr):
        if src == link.X / "column.c":
            src = folder / "raw_map.c"
            decoder(src)
        return compile_code(src, addr)

    with (
        patch.object(link, "D", folder),
        patch.object(link, "work", folder),
        patch.object(link, "compile_code", compile_custom),
        patch.object(link, "archive", archive),
    ):
        result = link.build(name, {name: records(name, remap(maps))}, paint=paint)
        return result.read_bytes()


def expected(frame, tiles):
    bits = np.unpackbits(tiles.reshape(-1, 8, 2), axis=2)
    cells = bits[:, :, :8] + 2 * bits[:, :, 8:]
    ids, attrs = frame
    p = cells[ids]
    p = np.where((attrs & 32)[:, :, None, None] > 0, p[:, :, :, ::-1], p)
    p = np.where((attrs & 64)[:, :, None, None] > 0, p[:, :, ::-1], p)
    pix = p + 4 * COLORS[attrs & 7, None, None]
    return pix.transpose(0, 2, 1, 3).reshape(112, 160)


def sweep(name, data, maps):
    """Audit the full lookup including depth, before any actor can modify it."""
    original = load(name)[2]
    targets = remap(maps).transpose(0, 3, 1, 2)
    c = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    i = 0
    pending = False
    errors = []

    def begin(r):
        nonlocal pending
        if i >= len(maps):
            return
        pending = True
        if name == "walk":
            # As in the scene-tiles acquisition, preserve the grid origin
            # of the starting camera while sampling individual world Y's.
            r[0xC184:0xC186] = list((1408 + i).to_bytes(2, "little"))
            r[0xC197] = 192
        else:
            r[0xC197] = i

    def fallback(_):
        if pending:
            errors.append((name, i, "unexpected live draw"))

    def end(r):
        nonlocal pending, i
        if not pending:
            return
        pending = False
        try:
            for x, col in enumerate(output(r)):
                if col != targets[i, x].tobytes() + original[i][x][28:]:
                    errors.append((name, i, x, "incorrect map or occlusion metadata"))
                    break
        except Exception as exc:
            errors.append((name, i, repr(exc)))
        i += 1

    try:
        gb = c.view(*points[name], 192, 5, hidden=range(m.objects))
        gb.button_press("right")
        gb.tick(16, False)
        hook(gb, "_draw_performance", begin)
        hook(gb, "_render_source_bsp", fallback)
        hook(gb, "_project_masked_faces", end)
        for _ in range(200):
            gb.tick(10, False)
            if errors or i == len(maps):
                break
        assert not errors and i == len(maps), (name, i, errors[:1])
    finally:
        c.gb.stop(save=False)
    return i


def validate(name, data, maps, tiles, palette):
    c = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    ok = 0
    try:
        # A cold spawn below Y=1536 centers the grid differently. The sweep
        # above tests those rows from the original start position instead.
        for i in (160, 192, 208, 239) if name == "walk" else (0, 28, 64, 128, 192, 255):
            x, y = points[name]
            yaw = i
            if name == "walk":
                y = 1408 + i
                yaw = 192
            gb = c.view(x, y, yaw, 5, hidden=range(m.objects))
            gb.tick(6, True)
            actual = np.frombuffer(measure.bg(gb), "u1").reshape(112, 160)
            want = expected(maps[i], tiles)
            assert np.array_equal(want, actual), (
                name,
                i,
                "BG differs",
                np.count_nonzero(want != actual),
            )
            # Hide the hardware weapon and read two complete LCD scans.
            gb.memory[0xFF40] &= ~2
            gb.tick(2, True)
            codes = palette[(want // 4).clip(0, 4), want % 4]
            rgb = (((codes[:, :, None] >> np.array([0, 5, 10])) & 31) * 8).astype("u1")
            lcd = gb.screen.ndarray[:112, :, :3]
            assert np.array_equal(lcd, rgb), (
                name,
                i,
                "LCD differs",
                np.count_nonzero((lcd != rgb).any(2)),
                np.unique(lcd.reshape(-1, 3), axis=0)[:8],
                np.unique(rgb.reshape(-1, 3), axis=0)[:8],
            )
            ok += 1
    finally:
        c.gb.stop(save=False)
    return ok


def motion(tag, test):
    """Observe the clock and the existing decoder without injecting CPU hooks."""
    decode, step = measure.bg, measure.steps
    last = None
    scans = []

    def observe(gb):
        nonlocal last
        last = decode(gb)
        return last

    def ticks(gb, inputs):
        scans.append(last)
        for t in step(gb, inputs):
            yield t
            # The decoder runs only when a new page was displayed. Otherwise
            # the same indexed pixel values remain in the time series.
            scans.append(last)

    with patch.object(measure, "bg", observe), patch.object(measure, "steps", ticks):
        row = measure.run((tag, test, False))
    assert len(scans) == row["ticks"] + 1
    frames = np.frombuffer(b"".join(scans), "u1").reshape(len(scans), -1)
    changes = np.flatnonzero((frames[1:] != frames[:-1]).any(axis=1)) + 1
    assert round(len(changes) * measure.HZ / row["ticks"], 2) == row["background"]
    substantial = [0]
    for i in changes:
        if (
            100 * np.count_nonzero(frames[i] != frames[substantial[-1]])
            >= frames.shape[1]
        ):
            substantial.append(i)
    row["substantial_fps"] = round(
        (len(substantial) - 1) * measure.HZ / row["ticks"], 2
    )
    row["substantial_hold_ms"] = round(
        1000 * max(np.diff(substantial + [row["ticks"]])) / measure.HZ
    )
    # Same strict reversal rule as continuous/changes.py. For every pixel
    # A→B, count a return to A within 5 refreshes with no third index.
    for prefix, pixels in (("", frames), ("palette_", frames >> 2)):
        a, b = pixels[:-6], pixels[1:-5]
        pending = a != b
        changed = np.count_nonzero(pending)
        back = 0
        for lag in range(1, 6):
            later = pixels[lag + 1 : lag + 1 + len(b)]
            back += np.count_nonzero(pending & (later == a))
            pending &= later == b
        row[prefix + "changed_pixels"] = changed
        row[prefix + "reversals_5"] = back
        row[prefix + "reversal_pct_5"] = (
            round(100 * back / changed, 3) if changed else ""
        )
    return row


def timing(name, tag, data):
    def init(_, key):
        if key == "attack_short":
            gb, inputs = headroom.init("fast", "attack", data)
            return gb, inputs[: TRIALS["walk"][key][-1]]
        return headroom.init("fast", key, data)

    with patch.dict(measure.trials, TRIALS[name]), patch.object(measure, "init", init):
        for test in TRIALS[name]:
            row = motion(tag, test)
            row.update(measure.run((tag, test, True)))
            print(
                name,
                tag,
                test,
                row["background"],
                row["hits"],
                row["draws"],
                flush=True,
            )
            yield {"group": name, **row}


def validate_input(maps, tiles, palette, groups):
    assert maps.shape == (len(groups), 2, 14, 20) and maps.dtype == np.uint8
    assert (
        0 < len(tiles) <= 240
        and tiles.shape == (len(tiles), 16)
        and tiles.dtype == np.uint8
    )
    assert palette.shape == (5, 4) and np.issubdtype(palette.dtype, np.integer)
    assert 0 <= palette.min() and palette.max() <= 32767
    assert (
        maps[:, 0].max() < len(tiles)
        and (maps[:, 1] & 7).max() < 5
        and not (maps[:, 1] & 0x98).any()
    )
    assert len(groups) and set(groups) <= set(NAMES)
    for name in set(groups):
        assert np.count_nonzero(groups == name) == (240 if name == "walk" else 256), (
            name
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    out = args.out.resolve()
    assert out.is_relative_to(ROOT / "build/tile-lab/live")
    out.mkdir(parents=True, exist_ok=True)
    with np.load(args.input) as source:
        maps = source["maps"]
        tiles = source["tiles"]
        palette = source["palette"]
        groups = source["groups"].astype(str)
    validate_input(maps, tiles, palette, groups)
    glide = (ROOT / "build/split-view/Glide.gbc").read_bytes()
    assert (
        sha256(glide).hexdigest()
        == "9a5d6f358e2af4d5c1638492df40f70bf4ecc78c45250d95e6b4b6789a37c317"
    )
    rows = []
    checks = []
    for name in NAMES:
        if name not in groups:
            continue
        subset = maps[groups == name]
        with TemporaryDirectory(dir=out) as d:
            data = fixture(name, subset, tiles, palette, Path(d))
        cpu = sweep(name, data, subset)
        n = validate(name, data, subset, tiles, palette)
        checks.append(
            dict(group=name, frames=len(subset), cpu=cpu, checked=n, tiles=len(tiles))
        )
        for tag, buf in [("v84", raw), ("Glide", glide), ("shared", data)]:
            rows.extend(timing(name, tag, buf))
    for path, table in (("timing.csv", rows), ("checks.csv", checks)):
        with (out / path).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=table[0], lineterminator="\n")
            w.writeheader()
            w.writerows(table)


if __name__ == "__main__":
    main()
