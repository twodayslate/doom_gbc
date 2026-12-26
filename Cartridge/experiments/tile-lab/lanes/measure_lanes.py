"""Benchmark a linked cartridge, with one offline control for the floor writer."""

import csv
import hashlib
import sys

import numpy as np
from PIL import Image, ImageDraw

from capture90 import capture, shots
from command_history import symbols_for
from evaluate import missions, motion
from lighting import check
from matrix import metrics
from measure90 import camera, actor_checks
from motion_video import run as movie
from movie import font, REFRESH_HZ
from native import read
from profile_walk import profile
from shade import BASE, OUT, save
from view_modes import TITLE_CYCLE, SHARED
from walkway import sweep


def path(tag):
    return BASE if tag == "fixed" else OUT / (tag + ".gbc")


def direct():
    # Isolate conversion from the geometry changes. Only Shared Tiles is
    # measured with this patch. The linked game retains all display modes.
    old = bytearray(BASE.read_bytes())
    assert (
        hashlib.sha256(old).hexdigest()
        == "fe7a6537e995539e2ae31c50ee26dcfa1a24412de9a809b71c8139fa68ddd2f5"
    )
    new = path("lanes").read_bytes()
    assert len(new) == len(old) == 8 * 1024 * 1024
    for p in (BASE, path("lanes")):
        assert symbols_for(p)["_draw_shared_tiles"] == 0xF94000
    j = 249 * 16384
    assert new[j + 768 : j + 5120] == read("shared_pairs.inc", "shared_pairs").tobytes()
    i = 236 * 16384 + (0x5FB0 - 0x4000)
    assert old[i : i + 3] == bytes.fromhex("cde15e")
    old[i : i + 3] = bytes(3)
    old[j : j + 5120] = new[j : j + 5120]
    old[334:336] = bytes(2)
    old[334:336] = (sum(old) & 65535).to_bytes(2, "big")
    path("direct").write_bytes(old)


def travel(tag, name, series, path=path):
    # The long walks can spend their last two seconds pressing against a
    # wall. Count a second, uninstrumented run and retain every refresh
    # from the input through the last coordinate change, including pauses.
    c = camera(path(tag).read_bytes())
    try:
        start = (1856, 1616, 192) if name == "walk" else (1205, 1232, 128)
        gb = c.view(*start, SHARED)
        m = gb.memory
        records = []
        for i in range(301):
            if i:
                gb.tick(1, True)
            else:
                gb.button_press("up")
            records.append(
                (
                    m[0xC182] + 256 * m[0xC183],
                    m[0xC184] + 256 * m[0xC185],
                    m[0xFF40] & 8,
                )
            )
        a = np.asarray(records)
        changed = np.flatnonzero((np.diff(a[:, :2], axis=0) != 0).any(axis=1)) + 1
        flips = np.flatnonzero(np.diff(a[:, 2])) + 1
        end = int(changed[-1])

        def fps(n):
            return round(int((flips <= n).sum()) * REFRESH_HZ / n, 3)

        assert fps(300) == next(r["fps"] for r in series if r["route"] == name)
        assert end >= 150
        return dict(
            build=tag,
            route=name,
            last_move=end,
            last_flip=int(flips[-1]),
            final_x=records[-1][0],
            final_y=records[-1][1],
            pages_to_last_move=int((flips <= end).sum()),
            fps_to_last_move=fps(end),
            fps_150=fps(150),
            fps_300=fps(300),
        )
    finally:
        c.gb.stop(save=False)


def bench():
    direct()
    table = []
    walks = []
    for tag in ("fixed", "direct", "lanes"):
        series = list(motion(tag, path))
        table.extend(series)
        walks.extend(travel(tag, name, series) for name in ("walk", "stairs"))
        save(tag + "-motion", series)
        print(tag, [(r["route"], r["fps"], r["jumps15"]) for r in series], flush=True)
    save("timing", table)
    save("travel", walks)
    builds = ("fixed", "lanes")
    save("light", [check(path(t)) for t in builds])
    save("missions", [r for t in builds for r in missions(t, path)])
    save("profile", list(profile(path("lanes"))))


def sheet(frames):
    labels = [
        "Entrance",
        "Stairwell",
        "Upper landing",
        "Walkway",
        "Closed door",
        "Open door",
        "Computer room",
    ]
    canvas = Image.new("RGB", (1512, 90 + len(labels) * 386), "#10161b")
    draw = ImageDraw.Draw(canvas)
    for x, (header, images, ink) in enumerate(
        zip(
            ("Before", "After", "PC reference  /  4 × 4"),
            frames,
            ("#efbf90", "#89e8c8", "#c3cdd7"),
            strict=True,
        )
    ):
        left = 24 + x * 492
        draw.text((left, 20), header, font=font(28), fill=ink)
        draw.rectangle((left, 64, left + 479, 66), fill=ink)
        for i, label in enumerate(labels):
            top = 88 + i * 386
            if not x:
                draw.text((left, top), label, font=font(22), fill="#dde6ee")
            image = Image.fromarray(images[i])
            canvas.paste(
                image.resize((480, 336), Image.Resampling.NEAREST), (left, top + 34)
            )
    canvas.save(OUT / "compare.png")


def modes(data):
    c = camera(data)
    try:
        for mode in TITLE_CYCLE:
            if mode == SHARED:
                continue
            for shot in [s for s in shots()[0] if s.background][:7]:
                x, y, a = shot.camera[:3]
                gb = c.view(
                    x - c.m.ox,
                    c.m.oy - y,
                    a,
                    mode,
                    opened=shot.opened,
                    hidden=range(c.m.objects),
                    geometry=mode == 2,
                )
                gb.tick(10, True)
                assert gb.memory[0xC2FF] == mode
                gb.memory[0xFF40] &= ~2
                gb.tick(1, True)
                yield (mode, shot.name), gb.screen.ndarray[:112, :, :3].copy()
    finally:
        c.gb.stop(save=False)


def visual():
    frames = []
    scores = []
    for tag in ("fixed", "lanes", "shade_steps"):
        data = path(tag).read_bytes()
        d = {k: np.asarray(v) for k, v in capture(False, data).items()}
        frames.append(d["lcd"])
        scores.append(
            dict(
                build=tag,
                **metrics(d["lcd"], d["pc"], d["edges"]),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
        print(scores[-1], flush=True)
    np.testing.assert_array_equal(frames[1], frames[2])
    sheet([*frames[:2], d["pc"]])
    save("visual", scores)
    a, b = [path(t).read_bytes() for t in ("shade_steps", "lanes")]
    np.testing.assert_array_equal(sweep(a, False)[0], sweep(b, False)[0])
    print("256 walkway headings matched", flush=True)
    before, after = [actor_checks(data, False) for data in (a, b)]
    views = [s.name for s in shots()[0] if s.background][:7] + [
        f"yaw-{n}" for n in range(192, 206)
    ]
    actor_rows = []
    for name, x, y in zip(views, before, after, strict=True):
        r, c = np.where((x != y).any(axis=2))
        bounds = f"{c.min()} {r.min()} {c.max()} {r.max()}" if len(r) else ""
        actor_rows.append(dict(view=name, different_pixels=len(r), xy_bounds=bounds))
        if len(r):
            Image.fromarray(np.hstack([x, y])).save(OUT / (name + "-actors.png"))
    save("actors", actor_rows)
    print("actor frames identical", sum(r["different_pixels"] == 0 for r in actor_rows))
    old = dict(modes(BASE.read_bytes()))
    for key, frame in modes(b):
        np.testing.assert_array_equal(old[key], frame, err_msg=str(key))
    print(len(old), "alternate-mode backgrounds matched")


if __name__ == "__main__":
    for task in sys.argv[1:] or ["bench", "visual", "video"]:
        if task == "bench":
            bench()
        elif task == "visual":
            visual()
        elif task == "video":
            with (OUT / "travel.csv").open() as fp:
                travel_rates = {
                    (r["build"], r["route"]): float(r["fps_150"])
                    for r in csv.DictReader(fp)
                }
            captions = {
                name: f"First 2.5 s    /    {travel_rates['fixed', name]:.2f} → {travel_rates['lanes', name]:.2f} FPS         Full-run rates above include the stop at the wall."
                for name in ("walk", "stairs")
            }
            movie(
                (("fixed", "Before"), ("lanes", "After")),
                "Shared Tiles    /    Same controls and starting positions, independent emulator runs",
                OUT,
                path,
                captions,
            )
        else:
            raise ValueError(task)
