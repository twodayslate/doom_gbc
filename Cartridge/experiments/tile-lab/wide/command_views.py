"""Collect geometry at command boundaries, including steps the LCD never drew."""

from dataclasses import replace
import struct
import window
import numpy as np
from precompute import (
    OUT,
    BASE,
    SPAWN,
    STAIRS,
    WIDTHS,
    VIEW_SHARED,
    load,
    project,
    dump,
)
from command_history import symbols_for
from measure90 import camera
from verify_motion import Reference, Scene


def collect(data, expand=False):
    data = dict(data)
    c = camera(BASE.read_bytes())
    ctl = Reference(BASE, BASE)
    todo = {}
    errors = []

    def before(_):
        try:
            m = c.gb.memory
            if m[0xC1A4] != 1:
                return
            scene = Scene.read(m)
            # The input dispatcher can temporarily select a different SRAM page.
            scene = replace(scene, grid=bytes(m[0, 0xA000:0xB000]))
            level = np.frombuffer(scene.sectors, "u1").reshape(-1, 8)[:, :2].tobytes()
            key = scene.pose[:4] + bytes([scene.yaw, scene.zone, scene.eye, level[9]])
            todo.setdefault(key, (scene, level, group))
        except Exception as exc:
            errors.append(exc)

    try:
        # Run controller-only forward input without altering actor or door states.
        c.gb.hook_register(
            *divmod(symbols_for(BASE)["_game_tick"], 65536), before, None
        )
        for group, pose in [("walk", SPAWN), ("climb", STAIRS)]:
            g = c.view(*pose, VIEW_SHARED)
            g.button_press("up")
            g.tick(300, True)
            if errors:
                raise errors[0]
            if expand and group == "walk":
                # A natural place to turn. Reuse the grid reached by walking.
                scene = Scene.read(g.memory)
                scene = replace(scene, grid=bytes(g.memory[0, 0xA000:0xB000]))
                level = (
                    np.frombuffer(scene.sectors, "u1").reshape(-1, 8)[:, :2].tobytes()
                )
                for yaw in range(256):
                    k = scene.pose[:4] + bytes([yaw, scene.zone, scene.eye, level[9]])
                    todo.setdefault(k, (replace(scene, yaw=yaw), level, "walk"))
        overlaps = 0
        for key, (scene, level, group) in todo.items():
            cx, cy = struct.unpack("<hh", scene.pose[4:])
            raw = ctl.read(scene)[0]
            entry = (level, raw, (cx, cy), group)
            if key in data:
                if data[key][:3] != entry[:3]:
                    # A stationary audit may use a different grid. Do not
                    # reuse its clipping on a miss from the moving camera.
                    assert data[key][2] != entry[2] and data[key][3] == "audit"
                    if expand:
                        data[key + bytes([window.guard(cx, cy)])] = entry
                overlaps += 1
            else:
                data[key] = entry
        print(
            "observed",
            len(todo),
            "already present",
            overlaps,
            "now",
            len(data),
            flush=True,
        )
    finally:
        c.gb.stop(save=False)
        ctl.c.gb.stop(save=False)
    return data


if __name__ == "__main__":
    old = load()
    new = collect(old)
    temp = OUT / "commands"
    temp.mkdir(exist_ok=True)
    dump(new, temp)
    extra = {k: v for k, v in new.items() if k not in old}
    if extra:
        project(WIDTHS, extra, temp)
        for w in WIDTHS:
            name = f"maps{w}.npy"
            np.save(
                temp / name, np.concatenate((np.load(OUT / name), np.load(temp / name)))
            )
