"""Verify the extra headings, actor pass and height rejection. Count real page flips."""

from pathlib import Path
import numpy as np
from capture90 import (
    ROM,
    WAD,
    OUT,
    LiveHangar,
    Camera,
    Mission,
    Wad,
    VIEW_SHARED,
    shots,
)
from benchmark_combat import measure, REFRESH_HZ


def camera(data):
    return Camera(
        data, Mission(data, Wad(WAD), 1), 1, sound=True, readiness_refreshes=900
    )


def actor_checks(data, desktop):
    c = camera(data)
    live = None
    if desktop:
        live = LiveHangar(ROM, WAD, Path(str(ROM) + ".debug/symbols.noi"))
        live.attach(c.gb)
    views = []
    cases = [s for s in shots()[0] if s.background][:7]
    try:
        for x, y, yaw, opened in [
            (s.camera[0] - c.m.ox, c.m.oy - s.camera[1], s.camera[2], s.opened)
            for s in cases
        ] + [(1856, 1616, a, ()) for a in range(192, 206)]:
            g = c.view(x, y, yaw, VIEW_SHARED, opened=opened)
            g.tick(6, True)
            if live and live.error:
                raise live.error
            views.append(g.screen.ndarray[:, :, :3].copy())
    finally:
        c.gb.stop(save=False)
    return np.array(views)


def speed(data, first):
    # Alternate yaw once per published world page. Controller and UI are
    # unchanged. Forced redraw timings are separate from actual controller runs.
    c = camera(data)
    try:
        gb = c.view(1856, 1616, first, VIEW_SHARED)
        gb.tick(30, True)
        m = gb.memory
        page = m[0xFF40] & 8
        frames = 0
        for i in range(1, 141):
            while m[0xC1A6]:
                gb.tick(1, True)
                frames += 1
                assert frames < 5000
            m[0xC197] = first + i % 14
            m[0xC1A6] = 1
            while m[0xFF40] & 8 == page:
                gb.tick(1, True)
                frames += 1
                assert frames < 5000
            page = m[0xFF40] & 8
        return round(140 * REFRESH_HZ / frames, 3)
    finally:
        c.gb.stop(save=False)


def control(data, keys, hook=False):
    c = camera(data)
    try:
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        count = [0, 0]
        if hook:

            def tally(idx):
                count[idx] += 1

            for idx, addr in enumerate((0x4000, 0x44F3)):
                gb.hook_register(249, addr, tally, idx)
        result = measure(gb, keys, 300)
        assert not result["overflow"]
        return result, count
    finally:
        c.gb.stop(save=False)


def guard():
    c = camera(probe)
    count = [0, 0]

    def tally(idx):
        count[idx] += 1

    for idx, addr in enumerate((0x4000, 0x44F3)):
        c.gb.hook_register(249, addr, tally, idx)
    try:
        gb = c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(40, True)
        r = gb.memory
        assert count[0] and count[1] == 2 * count[0], count
        # Alter sector 50 away from the camera, repeat identical view.
        for addr in [0xC500 + 8 * 50, 0xC501 + 8 * 50, 0xC521, 0xC197, 0xC182]:
            old = r[addr]
            count[:] = [0, 0]
            r[addr] = old + 17 if old < 238 else old - 17
            r[0xC1A6] = 1
            gb.tick(20, True)
            assert count[0] and not count[1], (hex(addr), count)
            r[addr] = old
            count[:] = [0, 0]
            r[0xC1A6] = 1
            gb.tick(20, True)
            assert count[0] and count[1] == 2 * count[0], (hex(addr), count)
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    normal = ROM.read_bytes()
    probe = (OUT / "probe.gbc").read_bytes()
    for tag, data in [("native", normal), ("cache", probe)]:
        print(tag, "sweep", speed(data, 192), "miss", speed(data, 216), flush=True)
        for keys in [["right"], ["up"], ["right", "a"]]:
            score, _ = control(data, keys)
            print(
                tag,
                keys,
                score["LCD_fps"],
                score["world_fps"],
                score["shots"],
                flush=True,
            )
            if tag == "cache":
                cert, n = control(data, keys, True)
                assert cert == score
                print("hits/total", n[1] // 2, n[0], flush=True)
    guard()
    print("guard passed", flush=True)
    frames = {
        k: actor_checks(data, d)
        for k, data, d in [
            ("normal", normal, False),
            ("desktop", normal, True),
            ("cache", probe, False),
        ]
    }
    np.savez(OUT / "actor.npz", **frames)
    print(
        "per-screen actor differences",
        (frames["desktop"] != frames["cache"]).any(3).sum((1, 2)),
    )
    np.testing.assert_array_equal(frames["desktop"], frames["cache"])
