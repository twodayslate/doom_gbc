"""Exercise the live foreground against the shared tile experiment in PyBoy.

Run from Cartridge with the environment from run.sh. Set up one camera before
each take. Only joypad input is supplied once recording starts.
"""

import csv
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from live import bench as b

OUT = Path("build/tile-lab/gameplay")
HZ = b.measure.HZ
# Camera group, yaw, optional placement edits before boot, button holds in refreshes.
TAKES = {
    "entry": ("entry", 159, (), [("right", 40), ("", 10), ("left", 15)]),
    "walk": ("walk", 192, (), [("up", 36), ("", 36), ("down", 25), ("", 24)]),
    "pickup": (
        "walk",
        192,
        ((8, 1836, 1544), (51, 1876, 1480)),
        [("", 18), ("up", 35), ("", 23), ("down", 27), ("", 24)],
    ),
    "shotgun": (
        "walk",
        192,
        ((61, 1836, 1512), (3, 1856, 1320)),
        [("", 12), ("up", 35), ("", 47), ("a", 54), ("", 25)],
    ),
    "soldiers": (
        "walk",
        192,
        ((3, 1856, 1440), (4, 1896, 1440)),
        [("up+a", 33), ("a", 42), ("down+a", 22), ("a", 20), ("", 33)],
    ),
    "computer": (
        "computer",
        0,
        (),
        [("left", 14), ("a", 34), ("right+a", 42), ("a", 30), ("", 40)],
    ),
    "ledge": ("zigzag", 16, (), [("", 45), ("a", 180), ("", 18)]),
    "stairs": ("stairs", 92, (), [("right", 35), ("", 30), ("left", 15)]),
}


def observe(gb):
    r = gb.memory
    x, y = b.measure.position(gb)
    data = dict(
        x=x,
        y=y,
        yaw=r[0xC197],
        hp=r[0xC19B],
        armor=r[0xC19C],
        bullets=r[0xC19D],
        shells=r[0xC19E],
        weapon=r[0xC198],
    )
    for i in (2, 3, 4, 52, 53):
        data[f"hp{i}"] = r[4, 0xD005 + 6 * i]
    for i in (8, 51, 61):
        data[f"kind{i}"] = r[4, 0xD004 + 6 * i]
    # Bank 4 uses two disjoint arrays of missile slots and a parallel owner table.
    data["ledge_missiles"] = 0
    for i in range(16):
        p = 0xDDE0 + 8 * i if i < 6 else 0xDD00 + 8 * (i - 6)
        if (
            r[4, p + 4] == 29
            and r[4, p + 5]
            and int.from_bytes(r[4, 0xDD54 + 6 * i : 0xDD56 + 6 * i], "little") == 2
        ):
            data["ledge_missiles"] += 1
    return data


def verify(name, trace):
    first, last = trace[0], trace[-1]
    if TAKES[name][0] == "walk":
        assert all(
            s["x"] == 1856 and 1408 <= s["y"] <= 1647 and s["yaw"] == 192 for s in trace
        )
        bottom = min(s["y"] for s in trace)
        assert first["y"] - bottom > 100
        if name != "shotgun":
            assert last["y"] - bottom > 60
    elif name != "ledge":
        assert first["yaw"] != last["yaw"]
    if name == "pickup":
        assert (first["kind8"], first["kind51"]) == (6, 9)
        assert last["kind8"] == last["kind51"] == 255
        assert (
            last["bullets"] - first["bullets"] == 10
            and last["armor"] - first["armor"] == 100
        )
    if name == "shotgun":
        assert first["kind61"] == 13 and last["kind61"] == 255
        assert first["weapon"] == 1 and last["weapon"] == 2
        assert max(s["shells"] for s in trace) == 8 and last["shells"] == 7
        assert first["hp3"] > 0 and last["hp3"] == 0
    if name in ("soldiers", "computer", "ledge"):
        assert 0 < last["hp"] < first["hp"]
        for i in {"soldiers": [3], "computer": [52, 53], "ledge": [2]}[name]:
            assert first[f"hp{i}"] > 0 and last[f"hp{i}"] == 0
    if name == "ledge":
        missile = next(i for i, s in enumerate(trace) if s["ledge_missiles"])
        assert (
            0 < missile < next(i for i, s in enumerate(trace) if s["hp"] < first["hp"])
        )


def replay(name, data, profile=False):
    group, angle, edits, script = TAKES[name]
    buf = bytearray(data)
    for actor, x, y in edits:
        struct.pack_into("<HH", buf, b.m.thing_table + 6 * actor, x, y)
    cam = b.Camera(buf, b.m, 1, sound=True, readiness_refreshes=900)
    inputs = [k for k, t in script for _ in range(t)]
    frames = []
    lookups = draws = misses = 0

    def lookup(_):
        nonlocal lookups
        lookups += 1

    def fallback(_):
        nonlocal misses
        misses += 1

    def draw(_):
        nonlocal draws
        draws += 1

    try:
        gb = cam.view(*b.points[group], angle, 5)
        if profile:
            b.hook(gb, 0xEB7A9C, lookup)
            b.hook(gb, "_render_source_bsp", fallback)
            b.hook(gb, "_project_masked_faces", draw)
        r = gb.memory
        trace = [observe(gb)]
        last = gb.screen.ndarray[:112, :, :3].copy()
        page = r[0xFF40] & 8
        bg = b.measure.bg(gb)
        changes = [0]
        flips = 0
        background = []
        for tick in b.measure.steps(gb, inputs):
            assert not r[0xCD18], (name, tick, "overflow")
            trace.append(observe(gb))
            if profile:
                continue
            if page != r[0xFF40] & 8:
                page = r[0xFF40] & 8
                flips += 1
                new = b.measure.bg(gb)
                if new != bg:
                    background.append(tick)
                bg = new
            frame = gb.screen.ndarray[:, :, :3].copy()
            frames.append(frame)
            if not np.array_equal(frame[:112], last):
                changes.append(tick)
            last = frame[:112]
        assert len(trace) == len(inputs) + 1
    finally:
        cam.gb.stop(save=False)
    if profile:
        # Capture may begin or end partway through a draw.
        assert (
            misses == 0 and (draws > 0 or name == "ledge") and abs(draws - lookups) <= 1
        ), (
            name,
            lookups,
            draws,
            misses,
        )
        return trace, draws, misses
    verify(name, trace)

    # Classify by input, including the latency before movement. Counting
    # only ticks where the position changed would omit stalled frames.
    steering = {i for i, keys in enumerate(inputs, 1) if keys and keys != "a"}

    def rate(n):
        return round(n * HZ / len(inputs), 2)

    def steering_rate(ticks):
        return (
            round(len(steering.intersection(ticks)) * HZ / len(steering), 2)
            if steering
            else None
        )

    events = []
    shots = 0
    for tick, (a, z) in enumerate(zip(trace, trace[1:]), 1):
        for key, value in z.items():
            if key in ("x", "y", "yaw") or value == a[key]:
                continue
            if key in ("bullets", "shells"):
                shots += max(0, a[key] - value)
            events.append(
                dict(take=name, tick=tick, field=key, before=a[key], after=value)
            )
    metrics = dict(
        take=name,
        relocated=len(edits),
        ticks=len(inputs),
        pages=rate(flips),
        background=rate(len(background)),
        view=rate(len(changes) - 1),
        dpad_ticks=len(steering),
        dpad_bg=steering_rate(background),
        dpad_view=steering_rate(changes),
        hold_ms=round(max(np.diff(changes + [len(inputs)])) * 1000 / HZ),
        shots=shots,
        hp=trace[-1]["hp"],
    )
    return trace, frames, metrics, events


def table(name, rows):
    with (OUT / f"{name}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def video(takes):
    # One full LCD image per Game Boy refresh, including every repeat.
    command = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "160x144",
        "-framerate",
        "262144/4389",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "scale=960:864:flags=neighbor",
        "-c:v",
        "libx264",
        "-crf",
        "12",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(OUT / "gameplay.mp4"),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for frames in takes.values():
            for frame in frames:
                proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("video encoding failed")


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    metrics, events, takes = [], [], {}
    with np.load(OUT.parent / "rails-live.npz") as pack:
        current = None
        for name, (group, *_) in TAKES.items():
            if group != current:
                with TemporaryDirectory(dir=OUT) as tmp:
                    maps = pack["maps"][pack["groups"] == group]
                    data = b.fixture(
                        group, maps, pack["tiles"], pack["palette"], Path(tmp)
                    )
                current = group
            trace, frames, row, changes = replay(name, data)
            check, draws, misses = replay(name, data, profile=True)
            assert trace == check, (name, "profile diverged")
            row.update(draws=draws, fallbacks=misses)
            print(row, flush=True)
            metrics.append(row)
            events.extend(changes)
            takes[name] = frames
            np.save(OUT / f"{name}-lcd.npy", frames)
    table("gameplay", metrics)
    table("events", events)
    video(takes)
    samples = [
        [("pickup", 18), ("pickup", 70), ("shotgun", 153)],
        [("computer", 0), ("soldiers", 14), ("ledge", 95)],
    ]
    panels = np.vstack([np.hstack([takes[k][i] for k, i in row]) for row in samples])
    Image.fromarray(panels).resize((960, 576), Image.Resampling.NEAREST).save(
        OUT / "gameplay.png"
    )


if __name__ == "__main__":
    run()
