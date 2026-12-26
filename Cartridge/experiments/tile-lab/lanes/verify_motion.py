"""Replay unmodified gameplay camera inputs through the pre-optimization renderer.

A faster build can draw different poses under the same held controls.
Capture inputs and outputs on each completed BSP draw. Replay only those
inputs in a separate, cold copy of the reference build. No camera or cache
overrides are made in the candidate ROM. This compares data, never FPS.

Usage: verify_motion.py [candidate.gbc [reference.gbc [symbol-source.gbc]]]
A reference with a revised tile lookup must keep the fixed.gbc code layout.
Use the optional symbol source for an in-place experimental patch only.
"""

from collections import Counter
import csv
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import sys

import depth
from command_history import symbols_for
from measure90 import camera, VIEW_SHARED

BASE = Path("build/shared-v90/flash/fixed.gbc")
OUTPUT = Path("build/shared-v90/lanes")
ROUTES = {
    "walk": ((1856, 1616, 192), [("up", 180), ("down", 90)]),
    "stairs": ((1205, 1232, 128), [("up", 240), ("down", 100)]),
    "door": ((2292, 496, 0), [("b", 8), ("", 230), ("b", 10), ("", 50), ("up", 110)]),
    "zigzag": ((3824, 1278, 28), [("right", 150), ("left", 65), ("up+right", 60)]),
    "fight": ((2931, 518, 220), [("right+a", 150), ("up+left", 60)]),
}


@dataclass(frozen=True)
class Scene:
    pose: bytes
    yaw: int
    zone: int
    eye: int
    door: int
    phase: int
    sectors: bytes
    grid: bytes
    portals: bytes
    count: int
    modes: bytes
    switches: bytes
    travel: bytes

    @classmethod
    def read(cls, m):
        # Physical grid is selected in SRAM0 on entry to render_source_bsp.
        return cls(
            bytes(m[0xC182:0xC18A]),
            m[0xC197],
            m[0xC1AF],
            m[0xC2D9],
            m[0xC1B1],
            m[0xCDC9],
            bytes(m[0xC500 : 0xC500 + 85 * 8]),
            bytes(m[0xA000:0xB000]),
            bytes(m[6, 0xDA00:0xDD00]),
            m[6, 0xDFFC],
            bytes(m[7, 0xDD00 : 0xDD00 + 85]),
            bytes(m[0xC298:0xC2B8]),
            bytes(m[1, 0xA341:0xA346]),
        )

    def load(self, m):
        m[0xC182:0xC18A] = self.pose
        m[0xC197], m[0xC1AF], m[0xC2D9] = self.yaw, self.zone, self.eye
        m[0xC1B1], m[0xCDC9] = self.door, self.phase
        m[0xC500 : 0xC500 + 85 * 8] = self.sectors
        m[0xA000:0xB000] = self.grid
        m[6, 0xDA00:0xDD00] = self.portals
        m[6, 0xDFFC] = self.count
        m[7, 0xDD00 : 0xDD00 + 85] = self.modes
        # Used switch bits and the pre-draw relief-floor travel accumulator.
        m[0xC298:0xC2B8] = self.switches
        m[1, 0xA341:0xA346] = self.travel
        m[0xC1A6] = 1


def observe(gb):
    # 40 native depths, 20 materials/tangents/face bytes, 20 clip counts
    # and exactly the active clip triples. Both 280-byte tile planes are
    # captured after the switch pass, before moving objects or the HUD.
    payload = depth.snapshot(gb, wide=True)[-1]
    return payload[:-560], payload[-560:-280], payload[-280:], gb.memory[0xD218]


def capture(path, route, symbols=None):
    syms = symbols_for(symbols or path)
    c = camera(path.read_bytes())
    start, commands = ROUTES[route]
    pending = []
    draws = []
    errors = []
    try:
        gb = c.view(*start, VIEW_SHARED)
        m = gb.memory

        def hook(begin):
            try:
                if begin:
                    assert not pending
                    pending.append(Scene.read(m))
                elif pending:
                    draws.append((pending.pop(), observe(gb), m[0xD554]))
            except Exception as error:
                errors.append(error)

        for key, begin in [
            ("_render_source_bsp", True),
            ("_project_masked_faces", False),
        ]:
            gb.hook_register(*divmod(syms[key], 65536), hook, begin)
        held = set()
        for buttons, duration in commands:
            keys = set(buttons.split("+")) if buttons else set()
            for k in sorted(held - keys):
                gb.button_release(k)
            for k in sorted(keys - held):
                gb.button_press(k)
            held = keys
            gb.tick(duration, True)
        if errors:
            raise errors[0]
        assert m[0xC1A4] == 1 and draws
        return draws
    finally:
        c.gb.stop(save=False)


class Reference:
    def __init__(self, reference, symbols=BASE):
        self.c = camera(reference.read_bytes())
        gb = self.c.view(1856, 1616, 192, VIEW_SHARED)
        gb.tick(25, True)
        self.state = BytesIO()
        gb.save_state(self.state)
        self.out = []

        def hook(when):
            if self.out:
                return
            try:
                m = gb.memory
                if when == "_draw_performance":
                    self.scene.load(m)
                elif when == "_render_source_bsp":
                    assert Scene.read(m) == self.scene
                    assert m[0xD554] == 0
                    # Force stock to regenerate projected heights from SECT.
                    m[0xD524:0xD526] = b"\0\x80"
                else:
                    self.out.append(observe(gb))
            except Exception as e:
                self.out.append(e)

        syms = symbols_for(symbols)
        for name in (
            "_draw_performance",
            "_render_source_bsp",
            "_project_masked_faces",
        ):
            gb.hook_register(*divmod(syms[name], 65536), hook, name)

    def read(self, scene):
        gb = self.c.gb
        self.scene = scene
        self.out.clear()
        self.state.seek(0)
        gb.load_state(self.state)
        gb.memory[0xC1A6] = 1
        for _ in range(48):
            gb.tick(1, False)
            if self.out:
                break
        assert self.out, "reference never drew"
        if isinstance(self.out[0], Exception):
            raise self.out[0]
        return self.out[0]


def check(path=BASE, reference=BASE, *, symbols=None):
    path = Path(path)
    ref = Reference(Path(reference))
    rows = []
    try:
        for route in ROUTES:
            draws = capture(path, route, symbols)
            errors = Counter()
            detail = []
            for i, (scene, actual, _) in enumerate(draws):
                expected = ref.read(scene)
                for j, tag in enumerate(("tiles", "attributes", "light"), 1):
                    if actual[j] != expected[j]:
                        errors[tag] += 1
                        if j < 3:
                            delta = [
                                (k // 20, k % 20, a, b)
                                for k, (a, b) in enumerate(zip(actual[j], expected[j]))
                                if a != b
                            ]
                            detail.append(
                                (i, tag, scene.pose.hex(), len(delta), delta[:2])
                            )
                actual, expected = actual[0], expected[0]
                for tag, p, q in [
                    ("depth", 0, 20),
                    ("material", 20, 40),
                    ("tangent", 40, 60),
                    ("face", 60, 80),
                    ("clips", 80, None),
                ]:
                    if actual[p:q] != expected[p:q]:
                        errors[tag] += 1
                        detail.append(
                            (
                                i,
                                tag,
                                scene.pose.hex(),
                                actual[p:q].hex()[:50],
                                expected[p:q].hex()[:50],
                            )
                        )
            row = dict(
                route=route,
                draws=len(draws),
                origins=len({s.pose[4:] for s, _, _ in draws}),
                eyes=len({s.eye for s, _, _ in draws}),
                door_heights=len({s.sectors[33] for s, _, _ in draws}),
                clips=sum((len(a[0]) - 101) // 3 for _, a, _ in draws),
                eligible=sum(bool(e) for _, _, e in draws),
                errors=sum(errors.values()),
            )
            # Fail closed if a test no longer reaches its intended boundary.
            if route in ("walk", "stairs"):
                assert row["origins"] > 1 and row["eyes"] > 1 and row["clips"] > 0, row
            if route == "door":
                assert row["door_heights"] > 1 and any(
                    s.door == 4 for s, _, _ in draws
                ), row
            print(row, flush=True)
            if errors:
                print(dict(errors), detail[:2], flush=True)
            rows.append(row)
    finally:
        ref.c.gb.stop(save=False)
    assert not any(r["errors"] for r in rows)
    return rows


if __name__ == "__main__":
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE
    rows = check(
        p,
        Path(sys.argv[2]) if len(sys.argv) > 2 else BASE,
        symbols=Path(sys.argv[3]) if len(sys.argv) > 3 else None,
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / f"verify-{p.stem}.csv").open("w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
