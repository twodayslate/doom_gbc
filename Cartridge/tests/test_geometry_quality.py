"""Exercise quality selection and reversible actor suspension with real button presses."""

import argparse
import io
from pathlib import Path
from pyboy import PyBoy
from view_modes import SHARED, TITLE_CYCLE

MODE, MISSION, GEOMETRY, QUALITY = 0xc1a4, 0xc196, 0xc2fe, 0xc2ff
COLOR, EMPTY, TEX, MONO, FAST, PROJECTED = 1, 2, 0, 3, 5, 7
LABELS = {TEX: "TEXTURED", COLOR: "DITHERED + COLOR", EMPTY: "GEOMETRY ONLY",
          MONO: "DITHERED", FAST: "FAST PLAY", PROJECTED: "TEXTURED PLAY",
          SHARED: "SHARED TILES"}


def check(rom, output):
    if output:
        output.mkdir(parents=True, exist_ok=True)
    gb = PyBoy(io.BytesIO(rom.read_bytes()), window="null", sound_emulated=True)
    gb.set_emulation_speed(0)
    m = gb.memory

    def save(name):
        if output:
            gb.screen.image.save(output / (name + ".png"))

    def tap(button, wait=42):
        gb.button(button, 6)
        gb.tick(wait, False)
        gb.tick(2, True)

    def pose():
        return tuple(m[0xc182:0xc186]), m[0xc197]

    def actors():
        return int.from_bytes(m[0xc102:0xc104], "little")

    def parked():
        return int.from_bytes(m[4, 0xd8f6:0xd8f8], "little")

    def label(mode, quality):
        start = 0x9800 + 16 * 32
        text = "".join(chr(n-148) for n in m[0, start:start+20])
        key = "B" if mode == 3 else "A"
        assert (m[MODE], m[QUALITY]) == (mode, quality), (m[MODE], m[QUALITY], mode, quality)
        assert text == (" " + key + "  " + LABELS[quality]).ljust(20), text

    def cycle_to(mode, quality):
        index = TITLE_CYCLE.index(m[QUALITY])
        for _ in range((TITLE_CYCLE.index(quality) - index) % len(TITLE_CYCLE)):
            index = (index + 1) % len(TITLE_CYCLE)
            tap("b" if mode == 3 else "a")
            label(mode, TITLE_CYCLE[index])

    def playing(quality):
        actual = (m[MODE], m[QUALITY], m[GEOMETRY], actors(), parked(), m[0xffff], m[0xff40])
        assert actual[:3] == (1, quality, int(quality == EMPTY)), actual
        assert m[0xff40] & 128, actual
        if quality == EMPTY:
            assert not actors() and parked() and m[0xffff] & 1, actual
        else:
            assert actors() and m[0xff40] & 2 and not m[0xffff] & 1, actual

    try:
        gb.tick(180, False)
        gb.tick(2, True)
        label(3, SHARED)
        save("title")
        title = io.BytesIO()
        gb.save_state(title)
        cycle_to(3, EMPTY)
        save("title-geometry")
        tap("start", 240)
        playing(EMPTY)
        save("geometry")
        old = pose()
        tap("right", 60)
        assert pose() != old
        tap("start", 100)
        label(2, EMPTY)
        save("map-geometry")
        old = pose()
        count = parked()
        cycle_to(2, TEX)
        assert not actors()
        tap("b", 240)
        playing(TEX)
        assert actors() == count and pose() == old
        save("restored")
        print("Title selection, movement and return to Textured passed.")

        title.seek(0)
        gb.load_state(title)
        cycle_to(3, COLOR)
        tap("start", 240)
        playing(COLOR)
        save("color")
        checkpoint = bytes(m[1, 0xa000:0xa00b])
        assert checkpoint[0] == 0xd6
        # Spend ammo to catch a silent restart. Keep the spawn view fixed.
        tap("a", 180)
        tap("start", 120)
        label(2, COLOR)
        old, count, inventory = pose(), actors(), bytes(m[0xc198:0xc1a0])
        assert inventory[5] < 50, inventory
        data = bytes(m[4, 0xd000:0xd000+6*count])
        tap("a")
        label(2, EMPTY)
        assert actors() == count
        tap("start", 200)
        playing(EMPTY)
        assert parked() == count and pose() == old
        assert bytes(m[4, 0xd000:0xd000+6*count]) == data
        tap("start", 100)
        label(2, EMPTY)
        cycle_to(2, COLOR)
        tap("start", 240)
        playing(COLOR)
        assert count == actors() and pose() == old
        assert bytes(m[0xc198:0xc1a0]) == inventory
        assert bytes(m[4, 0xd000:0xd000+6*count]) == data
        assert bytes(m[1, 0xa000:0xa00b]) == checkpoint
        save("color-return")
        tap("right", 120)
        assert pose() != old
        print(f"Automap round trip retained all {count} objects, camera and inventory. Turning resumed.")

        title.seek(0)
        gb.load_state(title)
        cycle_to(3, FAST)
        save("title-fast")
        tap("start", 240)
        playing(FAST)
        save("fast")
        old = pose()
        tap("a", 180)
        assert m[0xc19d] < 50
        tap("right", 120)
        assert pose() != old
        title.seek(0)
        gb.load_state(title)
        cycle_to(3, FAST)
        cycle_to(3, EMPTY)
        tap("select", 100)
        for mission in range(9):
            if mission:
                tap("right", 100)
            menu = io.BytesIO()
            gb.save_state(menu)
            checkpoint = bytes(m[1, 0xa000:0xa00b])
            tap("a", 300)
            playing(EMPTY)
            assert bytes(m[1, 0xa000:0xa00b]) == checkpoint
            assert m[MISSION] == mission
            count = parked()
            tap("start", 110)
            label(2, EMPTY)
            old = pose()
            tap("a")
            label(2, FAST)
            tap("start", 270)
            playing(FAST)
            assert actors() == count and m[MISSION] == mission and pose() == old, mission
            save(f"fast-mission-{mission+1}")
            tap("start", 400)
            label(2, FAST)
            cycle_to(2, SHARED)
            tap("start", 270)
            playing(SHARED)
            assert actors() == count and m[MISSION] == mission and pose() == old, mission
            tap("start", 400)
            label(2, SHARED)
            cycle_to(2, COLOR)
            tap("start", 340)
            playing(COLOR)
            assert actors() == count and m[MISSION] == mission and pose() == old, mission
            tap("start", 400)
            label(2, COLOR)
            count, old = actors(), pose()
            tap("a")
            tap("start", 200)
            playing(EMPTY)
            assert parked() == count and m[MISSION] == mission and pose() == old, mission
            assert bytes(m[1, 0xa000:0xa00b]) == checkpoint
            menu.seek(0)
            gb.load_state(menu)
        print("All title labels and Geometry Only round trips on all nine missions passed.")
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    options = parser.parse_args()
    check(options.rom, options.output)
