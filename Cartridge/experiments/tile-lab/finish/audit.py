"""Compare the final two linked ROMs on live controls and fixed viewpoints."""

import csv
from pathlib import Path
import sys
import numpy as np

import check_writer
from evaluate import motion, missions
from lighting import check
from measure_lanes import modes, travel
from motion_video import run as video
from matched import BASE, OUT, run
from verify_motion import capture, ROUTES, Reference

ROM = OUT / "finish.gbc"


def path(tag):
    return BASE if tag == "before" else ROM


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def bench():
    rates = []
    walks = []
    tags = ("before", "after")
    for tag in tags:
        rows = list(motion(tag, path))
        rates.extend(rows)
        save(tag + "-motion", rows)
        walks.extend(travel(tag, n, rows, path) for n in ("walk", "stairs"))
        print(tag, [(r["route"], r["fps"]) for r in rows], flush=True)
    save("timing", rates)
    save("travel", walks)
    save("combat", [r for t in tags for r in missions(t, path)])
    save("light", [check(path(t)) for t in tags])


def validate():
    check_writer.check(ROM, save)
    previous = dict(modes(BASE.read_bytes()))
    for key, frame in modes(ROM.read_bytes()):
        np.testing.assert_array_equal(previous.pop(key), frame, err_msg=str(key))
    assert not previous
    control = Reference(BASE, BASE)
    rows = []
    try:
        for name in ROUTES:
            scenes = capture(ROM, name)
            clips = 0
            for state, data, _ in scenes:
                reference = control.read(state)
                assert data[0] == reference[0] and data[3] == reference[3]
                clips += (len(data[0]) - 101) // 3
            rows.append(dict(route=name, draws=len(scenes), clips=clips))
    finally:
        control.c.gb.stop(save=False)
    save("geometry", rows)
    print(rows)


def movie():
    with (OUT / "travel.csv").open() as f:
        rates = {
            (r["build"], r["route"]): float(r["fps_150"]) for r in csv.DictReader(f)
        }
    captions = {
        s: f"First 2.5 s    /    {rates['before', s]:.2f} → {rates['after', s]:.2f} FPS         Full-run rates above include the stop at the wall."
        for s in ("walk", "stairs")
    }
    video(
        (("before", "Before"), ("after", "After")),
        "Shared Tiles    /    Same inputs and starting positions, independent emulator runs",
        OUT,
        path,
        captions,
    )


if __name__ == "__main__":
    for task in sys.argv[1:] or ["bench", "visual", "validate"]:
        if task == "bench":
            bench()
        elif task == "validate":
            validate()
        elif task == "visual":
            for actors in (True, False):
                run(ROM, OUT, actors, Path(str(ROM) + ".debug/symbols.noi"))
        elif task == "video":
            movie()
        else:
            raise ValueError(task)
