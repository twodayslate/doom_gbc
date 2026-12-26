"""Check Fast Play controls in the actual LCD tile map and exercise the B button."""

import argparse
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image

from test_episode_consistency import Camera, Mission, Wad, position
from view_modes import SHARED


INCLUDE = Path(__file__).resolve().parents[1] / "plugins/phobos/engine/include"


def array(source, name):
    return [
        int(n)
        for n in re.findall(r"-?\d+", source.split(name + "[]={")[1].split("};")[0])
    ]


def screen(gb):
    start = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
    tiles, attributes = [
        np.array(gb.memory[bank, start : start + 448]).reshape(14, 32)[:, :20]
        for bank in (0, 1)
    ]
    return tiles, attributes & 15


def approach(m, panel):
    """Front-facing test pose with the switch center in view."""
    x, y, z, dx, dy, h, _, _ = panel
    norm = math.hypot(dx, dy)
    yaw = round(math.atan2(-dx, dy) / math.tau * 256) % 256
    for d in (56, 48, 40, 32):
        px, py = round(x - dy * d / norm), round(y + dx * d / norm)
        if not (0 < py // 16 < m.grid.shape[0] and 0 < px // 16 < m.grid.shape[1]):
            continue
        sector = m.grid[py // 16, px // 16]
        if sector >= len(m.native):
            continue
        floor, ceiling = m.native[sector][:2]
        if (
            ceiling - floor >= 7
            and abs(z - (floor * 8 + 41)) < d * 0.57
            and z + h >= floor * 8
        ):
            return px, py, yaw


def check(rom, wad, output, mode=5):
    data = rom.read_bytes()
    fixture = Wad(wad)
    geometry = (INCLUDE / "switch_geometry.inc").read_text()
    art = (INCLUDE / "fast_detail.inc").read_text()
    offsets = array(geometry, "panel_offsets")
    panels = np.array(array(geometry, "panels")).reshape(-1, 8).tolist()
    narrow = array(art, "fast_panel_ids")
    if mode == SHARED:
        narrow[narrow.index(87)] = 226  # Inset relocated out of the shared tile bank.
    lever = array(art, "fast_lever_ids")
    # Exclude the background fill, which can also be an ordinary dark wall.
    unique = lever[:3] + lever[4:]

    def panel_mask(tiles, attrs):
        return (np.isin(tiles, unique) & (attrs >= 8)) | (
            np.isin(tiles, narrow) & (attrs == 12)
        )

    output.mkdir(parents=True, exist_ok=True)
    contact = []
    actions = []
    visible = 0
    for n in range(1, 10):
        m = Mission(data, fixture, n)
        cam = Camera(data, m, n, sound=False, readiness_refreshes=900)
        try:
            for i in range(offsets[n - 1], offsets[n]):
                pose = approach(m, panels[i])
                if pose is None:
                    continue
                gb = cam.view(*pose, mode, hidden=range(len(m.actors)))
                gb.tick(6, True)
                tiles, attrs = screen(gb)
                shot = gb.screen.image.convert("RGB").crop((0, 0, 160, 112))
                contact.append(shot)
                mask = panel_mask(tiles, attrs)
                if i == 45:
                    # Looking across this closed door used to expose the
                    # switch behind it near either edge of the display.
                    assert not mask.any(), (n, i, "bleed through nearer wall")
                    for turn in (-28, -20, -10, 10, 20, 28):
                        x, y, yaw = pose
                        gb = cam.view(
                            x, y, (yaw + turn) % 256, mode, hidden=range(len(m.actors))
                        )
                        gb.tick(6, True)
                        assert not panel_mask(*screen(gb)).any(), (n, i, turn)
                    continue
                assert mask[:, 8:12].any(), (n, i, pose, "missing switch")
                visible += 1
                if i in (1, 13, 18, 42):
                    actions.append(shot)
                    gb.button("b", delay=9)
                    for step in range(2):
                        gb.tick((14, 40)[step], True)
                        actions.append(
                            gb.screen.image.convert("RGB").crop((0, 0, 160, 112))
                        )
                        now, ink = screen(gb)
                        if step == 1 and i in (1, 13):
                            signal = np.isin(now, (lever[7], lever[9]))
                            assert (signal & (attrs == 12) & (ink == 8)).any(), i
                            before = np.nonzero(
                                np.isin(tiles, lever[5:7]) & (attrs == 9)
                            )[0]
                            after = np.nonzero(np.isin(now, lever[5:7]) & (ink == 9))[0]
                            assert (
                                after.size
                                and before.size
                                and after.max() < before.min()
                            ), i
                        if step == 1 and i in (18, 42):
                            assert (
                                not panel_mask(now, ink).any() and not (ink == 12).any()
                            ), i
                    if i == 42:
                        gb.tick(180, True)
                        gb.button_press("up")
                        gb.tick(70, True)
                        assert position(gb)[0] > panels[i][0], "barrier did not clear"
                        gb.button_release("up")
        finally:
            cam.gb.stop(save=False)
    assert len(contact) == 41 and visible == 40 and len(actions) == 12
    for path, images, cols, scale in (
        ("panels", contact, 5, 1),
        ("controls", actions, 3, 3),
    ):
        grid = Image.new("RGB", (162 * cols, 114 * math.ceil(len(images) / cols)))
        for j, image in enumerate(images):
            grid.paste(image, (j % cols * 162, j // cols * 114))
        grid.resize(
            (grid.width * scale, grid.height * scale), Image.Resampling.NEAREST
        ).save(output / (path + ".png"))
    print(f"{visible} visible, 1 occluded at 7 angles, 4 activations, 1 traversal")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rom", "wad", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--mode", type=int, default=5, choices=(5, 7, SHARED))
    check(**vars(parser.parse_args()))
