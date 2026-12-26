"""Build wider E1M1 background samples, each paired with native visibility.

Capturing uses the live cartridge. Neither PC reference pixels nor its surface
labels participate in fitting. The audit poses are one explicitly named group.
"""

import csv
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

import depth
import liquid
import studio
import window
from capture90 import WAD, VIEW_SHARED, LiveHangar
from command_history import symbols_for
from measure90 import camera
from shared import SLOTS

OUT = Path("build/shared-v90/wide")
BASE = OUT.parent / "finish/finish.gbc"
WIDTHS = (20, 40, 80, 160)
SPAWN = (1856, 1616, 192)
FIGHT = (2931, 518, 220)
STAIRS = (1205, 1232, 128)
WALKWAY = (3824, 1278, 28)


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def collect(*, play=False):
    c = camera(BASE.read_bytes())
    g = c.gb
    output = {}
    errors = []

    def observe(_):
        try:
            k, state, _, payload = depth.snapshot(g, wide=True)
            grid = window.read_origin(g)
            body = payload[:-560]
            row = state, body, grid, group
            prev = output.setdefault(k, row)
            if prev[2] == grid:
                assert prev[:2] == row[:2], (k, group)
        except Exception as err:
            errors.append(err)

    g.hook_register(
        *divmod(symbols_for(BASE)["_project_masked_faces"], 65536), observe, None
    )
    try:
        # A production set can skip the fixed comparison cameras entirely.
        if not play:
            group = "audit"
            with Path(__file__).with_name("landmarks.csv").open() as fp:
                for row in csv.DictReader(fp):
                    x, y, a, opened = map(int, row.values())
                    c.view(x, y, a, VIEW_SHARED, opened=(opened,) if opened else ())
            assert len(output) == 123, len(output)
        for group, (x, y, yaw) in [("start", SPAWN), ("computer", FIGHT)] + (
            [] if play else [("walkway", WALKWAY)]
        ):
            for i in range(256):
                c.view(x, y, (yaw + i) & 255, VIEW_SHARED)
            print(group, len(output), flush=True)
        if play:
            # Independent of the PC fixtures. Spend the remaining space on
            # a contiguous range of headings either side of the walkway.
            group = "walkway"
            x, y, yaw = WALKWAY
            for i in range(-7, 8):
                c.view(x, y, (yaw + i) & 255, VIEW_SHARED)
            if errors:
                raise errors[0]
            return output
        for group, start in [("walk", SPAWN), ("climb", STAIRS)]:
            c.view(*start, VIEW_SHARED)
            g.button_press("up")
            g.tick(300, True)
            print(group, len(output), flush=True)
    finally:
        g.stop(save=False)
    if errors:
        raise errors[0]
    assert len(set(v[0] for v in output.values())) <= 2
    dump(output)
    return output


def dump(output, folder=OUT):
    folder.mkdir(exist_ok=True, parents=True)
    states, bodies, grids, groups = zip(*output.values())
    np.savez_compressed(
        folder / "sources.npz",
        keys=np.frombuffer(b"".join(k[:8] for k in output), "u1").reshape(-1, 8),
        alternate=[len(k) > 8 for k in output],
        states=np.frombuffer(b"".join(states), "u1").reshape(-1, 170),
        stream=np.frombuffer(b"".join(bodies), "u1"),
        ends=np.cumsum(list(map(len, bodies))),
        grids=grids,
        groups=groups,
    )
    save(
        folder.relative_to(OUT).joinpath("candidates").as_posix(),
        [
            dict(
                group=v[3],
                x=x,
                y=y,
                yaw=yaw,
                sector=sec,
                eye=eye,
                ceiling=door,
                cx=v[2][0],
                cy=v[2][1],
            )
            for k, v in output.items()
            for x, y, yaw, sec, eye, door in [struct.unpack_from("<HH4B", k)]
        ],
    )


def load(folder=OUT):
    with np.load(folder / "sources.npz") as f:
        alternates = f["alternate"] if "alternate" in f else np.zeros(len(f["keys"]))
        return {
            k.tobytes() + (bytes([window.guard(*map(int, g))]) if alt else b""): (
                s.tobytes(),
                z.tobytes(),
                tuple(map(int, g)),
                str(t),
            )
            for alt, k, s, z, g, t in zip(
                alternates,
                f["keys"],
                f["states"],
                np.split(f["stream"], f["ends"][:-1]),
                f["grids"],
                f["groups"],
                strict=True,
            )
        }


def views(source, raw):
    for k, v in source.items():
        x, y, yaw, sec, eye = struct.unpack("<HHBBB", k[:7])
        yield (
            (x, y, yaw, sec, eye if raw else 41 + 8 * ((eye + 128) % 256 - 128)),
            v[0],
        )


def project(widths, source, folder=OUT):
    with TemporaryDirectory(dir=OUT) as d, patch.object(studio, "D", Path(d)):
        player = LiveHangar(BASE, WAD, Path(str(BASE) + ".debug/symbols.noi"))
    p = player.projector
    # Disallow any blue tile using the fourth ink during the search.
    # The cartridge borrows it for the HUD as soon as the key is collected.
    ink3 = (p.tiles[:, 0::2] & p.tiles[:, 1::2]).any(1)
    (blue_palette,) = np.flatnonzero(p.slots == 3)
    p.cache[2].reshape(5, 4, len(p.tiles))[blue_palette, :, ink3] = np.inf
    raw = list(views(source, True))
    keys = list(views(source, False))
    print(len(keys), "poses", flush=True)
    for width in widths:
        assert width in WIDTHS
        p.maps.clear()
        maps = []
        for j in range(0, len(keys), 64):
            batch = keys[j : j + 64]
            p.prepare(batch, width=width, stabilize=False)
            maps.append(
                liquid.apply(
                    np.stack([p.maps[k] for k in batch]),
                    raw[j : j + len(batch)],
                    width=width,
                    rom=BASE,
                )
            )
        result = np.concatenate(maps)
        assert result.shape == (len(keys), 2, 14, 20)
        # Ink 3 in the blue ramp is reserved for the keycard. The normal
        # projector palette may otherwise select it for brown highlights.
        attrs = result[:, 1]
        banks, ids = np.array(SLOTS).T
        indices = np.full((2, 256), -1)
        indices[banks >> 3, ids] = np.arange(240)
        slots = indices[(attrs >> 3) & 1, result[:, 0]]
        assert slots.min() >= 0
        blue = (attrs & 7) == 3
        ink3 = (p.tiles[:, 0::2] & p.tiles[:, 1::2]).any(1)
        bad = blue & ink3[slots]
        print(width, "blue-key conflicts", bad.sum(), flush=True)
        if np.any(bad):
            raise ValueError("blue ink in use")
        np.save(folder / f"maps{width}.npy", result)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["collect"]:
        collect()
    else:
        project([int(n) for n in sys.argv[1:]] or WIDTHS, load())
