"""Check the in-game panel at the boundary between HUD and object drawing.

Write only emulated player data to cover counts, key combinations and prompts.
Read the actual two maps and tile bitplanes after the engine publishes changes.
"""

import io
from pathlib import Path
import re
import sys
from pyboy import PyBoy
from command_history import symbols_for
from view_modes import SHARED, TITLE_CYCLE

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from status_panel import (
    generate,
    tiles,
    numeral,
    DIGITS,
    interaction_tiles,
    arms,
    ARM_BASE,
    INC,
)


def table(source, name):
    return list(
        map(
            int,
            re.findall(
                r"\d+",
                source.split(" " + name + "[", 1)[1].split("=", 1)[1].split(";")[0],
            ),
        )
    )


def check(rom, folder, initial_only=False):
    panel = (INC / "status_panel.inc").read_text()
    assert generate() == panel
    tile_ids = table(panel, "plate_tiles")
    patterns = bytes(table(panel, "plate_patterns"))
    digits = table(panel, "plate_digits")
    caps = table(panel, "plate_caps")
    keyslots = table(panel, "key_slots")
    layout = table(panel, "plate_map")
    prompts = interaction_tiles()
    symbols = None if initial_only else symbols_for(rom)
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
    data = rom.read_bytes()
    # weapon, bullets, shells, rockets, health, armor, keys, owned, interaction
    states = [
        (1, 50, 8, 4, 100, 0, 0, 3, 0),
        (1, 99, 8, 4, 99, 1, 1, 3, 1),
        (2, 99, 8, 4, 80, 52, 2, 7, 1),
        (2, 99, 100, 4, 73, 200, 3, 7, 0),
        (3, 400, 100, 4, 60, 107, 4, 15, 2),
        (3, 144, 10, 4, 50, 97, 5, 15, 3),
        (4, 144, 10, 26, 40, 55, 6, 31, 4),
        (5, 144, 10, 26, 20, 19, 7, 63, 0),
        (0, 144, 10, 26, 13, 9, 0, 63, 0),
        (1, 0, 10, 26, 200, 200, 7, 63, 0),
        (1, 10, 10, 26, 100, 0, 0, 3, 0),
        (1, 9, 10, 26, 1, 0, 0, 3, 0),
    ]
    for taps, mode in enumerate(TITLE_CYCLE):
        g = PyBoy(io.BytesIO(data), window="null", cgb=True, sound_emulated=True)
        g.set_emulation_speed(0)
        r = g.memory

        def tile(k):
            return bytes(r[1, 0x8000 + 16 * k : 0x8010 + 16 * k])

        def maps(bank):
            def read(base):
                return [r[bank, base + i * 32 + j] for i in range(4) for j in range(20)]

            a, b = read(0x99C0), read(0x9DC0)
            assert a == b, (
                mode,
                bank,
                "pages",
                [(i, l, m) for i, (l, m) in enumerate(zip(a, b)) if l != m],
            )
            return a

        def validate(state):
            w, bullets, shells, rockets, hp, armor, keys, owned, hint = state
            ammo = (None, bullets, shells, bullets, rockets, None)[w]
            ids = maps(0)
            attrs = maps(1)
            assert all(t & 8 for t in attrs)
            steel = 10 if mode in (5, 7, SHARED) else 8
            for i, tid in enumerate(tile_ids):
                assert tile(tid) == patterns[i * 16 : i * 16 + 16], (
                    mode,
                    "reused tile",
                    tid,
                )
            expected = layout.copy()
            for x, value in [(0, ammo), (3, hp), (14, armor)]:
                chars = f"{value:3d}" if value is not None else "   "
                for col, ch in enumerate(chars):
                    k = 10 if ch == " " else int(ch)
                    for row in range(2):
                        j = row * 20 + x + col
                        expected[j] = (
                            caps[2 * (0 if k == 10 else k) + row]
                            if col == 0 and x
                            else digits[2 * k + row]
                        )
                        assert attrs[j] == (8 if mode == 3 else 12)
                        if col or not x:
                            assert (
                                tile(ids[j]) == list(tiles(numeral(DIGITS[k])))[row]
                            ), (mode, x, value, col)
            for i, pal in enumerate((11, 15, 12)):
                at = 18 + 20 * i
                got = (keys >> i) & 1
                expected[at : at + 2] = keyslots[2 * got : 2 * got + 2]
                assert attrs[at : at + 2] == (
                    [pal, pal] if got else [steel, steel | 32]
                ), (mode, "key", i, attrs[at : at + 2])
            assert expected == ids, (
                mode,
                "ids",
                [(j, l, m) for j, (l, m) in enumerate(zip(expected, ids)) if l != m],
            )
            expected_art = bytearray(b"".join(tiles(arms())))
            for i in range(6):
                on = owned & (1 << i)
                if on:
                    for j in range(1, 6):
                        k = 48 + 16 * i + 2 * j
                        expected_art[k] |= expected_art[k + 1]
                assert attrs[27 + 20 * (i // 3) + i % 3] == (
                    15 if hint or on else steel
                )
            if hint:
                expected_art = prompts[hint - 1]
            assert b"".join(tile(ARM_BASE + i) for i in range(9)) == expected_art, (
                mode,
                "prompt",
                hint,
            )
            for i in range(4):
                assert attrs[20 * i + 10 : 20 * i + 14] == [15] * 4
                assert any(tile(32 + 4 * i + col) != bytes(16) for col in range(4))

        try:
            g.tick(240, True)
            for _ in range(taps):
                g.button("b", 8)
                g.tick(42, True)
            assert r[0xC2FF] == mode, (taps, mode, r[0xC2FF])
            g.button("start", 9)
            g.tick(300, True)
            assert r[0xC1A4] == 1
            if folder:
                g.screen.image.save(folder / f"mode{mode}.png")
            # At spawn, sample the upper bar of the 5 in 50 and the
            # neighboring bare metal. Equal levels erase the grayscale digit.
            ink = g.screen.ndarray[116, 11, :3].astype(int)
            metal = g.screen.ndarray[120, 3, :3].astype(int)
            if mode == 3:
                assert min(ink - metal) >= 72, (ink, metal)
            else:
                assert ink[0] - ink[1] >= 100 and ink[0] - metal[0] >= 96, (ink, metal)
            validate(states[0])
            if mode == 2 or initial_only:
                print(mode, "initial map and patterns verified", flush=True)
                continue
            current = None
            passed = []
            errors = []

            def prepare(_):
                nonlocal current
                if errors or len(passed) >= len(states):
                    return
                current = states[len(passed)]
                w, b, s, a, h, p, k, o, hint = current
                r[0xC198:0xC1A0] = [w, o, k, h, p, min(b, 255), s, a]
                r[0xCDCB] = max(0, b - 255)
                r[0xC292] = hint

            def after(_):
                nonlocal current
                if current is None or errors:
                    return
                try:
                    validate(current)
                except Exception as exc:
                    errors.append((current, repr(exc)))
                passed.append(current)
                current = None

            for name, cb in [("_video_hud", prepare), ("_video_objects", after)]:
                p = symbols[name]
                g.hook_register(p >> 16, p & 65535, cb, None)
            for _ in range(800):
                g.tick(1, True)
                if errors or len(passed) == len(states):
                    break
            assert not errors and passed == states, (mode, len(passed), errors)
            print(mode, len(passed), "transitions on both pages", flush=True)
        finally:
            g.stop(save=False)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument(
        "--initial-only",
        action="store_true",
        help="Check each mode at startup without debug symbols",
    )
    check(**vars(parser.parse_args()))
