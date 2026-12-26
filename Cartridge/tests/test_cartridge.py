"""Run the controller and sprite regressions against a built ROM in PyBoy."""

import argparse
import io
import math
import sys
import struct
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from pyboy import PyBoy

from benchmark_fps import displayed_tiles
from view_modes import SHARED, TITLE_CYCLE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from cartridge_art import make_art
from wad import Wad

# Addresses of x, y, yaw, and mode in the native engine's fixed Game struct.
PLAYER_X = 0xC182
YAW = 0xC197
MODE = 0xC1A4
LCDC = 0xFF40
OAM = 0xFE00


def tap(gb, button, settle=100):
    gb.button_press(button)
    gb.tick(9, False)
    gb.button_release(button)
    gb.tick(settle, False)


def position(gb):
    coordinates = bytes(gb.memory[PLAYER_X:PLAYER_X + 4])
    return (int.from_bytes(coordinates[:2], "little"), int.from_bytes(coordinates[2:], "little"))


def check_movement(gb):
    tap(gb, "start", 150)
    assert position(gb) == (1856, 1616) and gb.memory[YAW] == 192
    # Leave the spawn alcove so the 16-unit player hull can travel equally
    # far along every bearing without sliding off the rear wall.
    gb.button("up",20)
    gb.tick(180,False)
    state = io.BytesIO()
    gb.save_state(state)

    def deviation(heading, buttons, direction):
        state.seek(0)
        gb.load_state(state)
        gb.memory[YAW] = heading
        x, y = position(gb)
        for button in buttons:
            gb.button_press(button)
        for _ in range(80):
            gb.tick(1, False)
            if math.dist(position(gb),(x,y)) >= 25:
                break
        for button in buttons:
            gb.button_release(button)
        # A display refresh can land between the separate X and Y collision tests.
        gb.tick(3, False)
        nx, ny = position(gb)
        assert (nx, ny) != (x, y) and gb.memory[YAW] == heading
        actual = math.degrees(math.atan2(ny - y, nx - x))
        expected = (heading + direction) * 360 / 256
        return abs((actual - expected + 180) % 360 - 180)

    worst = max(deviation(h, ["up"], 0) for h in range(256))
    assert worst < 4, f"Forward heading error reached {worst:.2f} degrees"
    for buttons, direction in ((["up"], 0), (["down"], 128), (["b", "left"], -64), (["b", "right"], 64)):
        for h in range(0, 256, 64):
            assert deviation(h, buttons, direction) == 0, (h, buttons)
    print(f"All forward headings and cardinal movement passed. Maximum rounding error {worst:.2f} degrees.")


def check_turning(gb):
    def wait_for_release():
        # A slow render can leave earlier held commands queued. Wait for
        # the first released command to run before measuring the final yaw.
        end = int.from_bytes(gb.memory[0xcd10:0xcd12], "little")
        for _ in range(120):
            gb.tick(1, False)
            if int.from_bytes(gb.memory[0xcd12:0xcd14], "little") > end:
                return
        raise AssertionError("Turn release was never consumed")

    tap(gb, "start", 240)
    # D-pad levels are sampled at 35 Hz. Find an LCD refresh containing
    # a command sample, then replay exactly that refresh with each direction.
    initial = io.BytesIO()
    for _ in range(3):
        initial.seek(0)
        gb.save_state(initial)
        before = gb.memory[0xcd10]
        gb.tick(1, False)
        if gb.memory[0xcd10] != before:
            break
    else:
        raise AssertionError("No command sample in three refreshes")
    for key, direction in (("left", -1), ("right", 1)):
        initial.seek(0)
        gb.load_state(initial)
        heading = gb.memory[YAW]
        gb.button(key, 1)
        gb.tick(1, False)
        assert (gb.memory[0xcd10] - before) % 256 == 1
        wait_for_release()
        assert (gb.memory[YAW] - heading) % 256 == direction % 256
        start = gb.memory[YAW]
        gb.button_press(key)
        gb.tick(60, False)
        gb.button_release(key)
        wait_for_release()
        distance = ((gb.memory[YAW] - start) * direction) % 256
        assert 76 <= distance <= 91, (key, distance)
        stopped = gb.memory[YAW]
        gb.tick(60, False)
        assert gb.memory[YAW] == stopped
        gb.button_press("b")
        gb.button(key, 12)
        gb.tick(12, False)
        wait_for_release()
        assert gb.memory[YAW] == stopped, "Strafing inherited a turn"
        gb.button_release("b")
    print("Single-refresh aim, sustained turns, release and strafe passed in both directions.")


def check_automap(gb):
    tap(gb, "start", 150)
    playing = io.BytesIO()
    gb.save_state(playing)
    assert gb.memory[0xc2ff] == SHARED, "New games should start in Shared Tiles"
    baseline = displayed_tiles(gb)
    def camera():
        # Renderer-specific depth columns can differ while the camera
        # remains fixed. Check the physical pose across all quality changes.
        return position(gb), gb.memory[YAW], gb.memory[0xc1af], gb.memory[0xc2f9]
    pose = camera()
    tap(gb, "start")
    assert gb.memory[MODE] == 2
    gb.tick(1, True)
    before = gb.screen.image.tobytes()
    tap(gb, "select")
    gb.tick(1, True)
    assert gb.memory[MODE] == 2 and gb.screen.image.tobytes() == before
    tap(gb, "a")
    gb.tick(1, True)
    assert gb.memory[MODE] == 2 and gb.screen.image.tobytes() != before
    assert gb.memory[0xc2ff] == 7 and gb.memory[0xc2fe] == 0
    tap(gb, "start", 150)
    assert camera() == pose and gb.memory[MODE] == 1
    assert displayed_tiles(gb) != baseline
    tap(gb, "start")
    tap(gb, "a")
    assert gb.memory[0xc2ff] == 0 and gb.memory[0xc2fe] == 0
    tap(gb, "start", 150)
    assert camera() == pose and gb.memory[MODE] == 1
    assert gb.memory[0xc2ff] == 0 and displayed_tiles(gb) != baseline
    tap(gb, "start")
    tap(gb, "a")
    tap(gb, "start", 150)
    gb.tick(1, True)
    assert gb.memory[0xc2ff] == 3 and camera() == pose
    assert np.all(np.ptp(gb.screen.ndarray[:, :, :3], axis=2) == 0)
    tap(gb, "start")
    tap(gb, "a")
    tap(gb, "start", 150)
    gb.tick(1, True)
    assert gb.memory[0xc2ff] == 1 and np.ptp(gb.screen.ndarray[:, :, :3], axis=2).any()
    assert camera() == pose
    tap(gb, "start")
    tap(gb, "a")
    assert gb.memory[0xc2ff] == 2 and gb.memory[0xc2fe] == 0
    tap(gb, "a")
    assert gb.memory[0xc2ff] == 5 and gb.memory[0xc2fe] == 0
    tap(gb, "a")
    assert gb.memory[0xc2ff] == SHARED and gb.memory[0xc2fe] == 0
    tap(gb, "start", 150)
    assert camera() == pose and displayed_tiles(gb) == baseline
    assert gb.memory[MODE] == 1 and position(gb) == (1856, 1616)
    weapon = gb.memory[0xC198]
    tap(gb, "select")
    assert gb.memory[0xC198] != weapon

    anchor = None
    for heading in [*range(0, 256, 16), 7, 8, 247, 248, 255]:
        playing.seek(0)
        gb.load_state(playing)
        gb.memory[YAW] = heading
        tap(gb, "start")
        gb.tick(1, True)
        assert gb.memory[MODE] == 2
        y, x = gb.memory[OAM:OAM + 2]
        center = (x - 1, y - 9)
        if anchor is None:
            anchor = center
        assert center == anchor, "Rotating the arrow moved its map position"

        image = gb.screen.image
        cx, cy = center
        highlight = image.getpixel(center)
        ridge = [(dx, dy) for dx in range(-7, 8) for dy in range(-7, 8)
                 if image.getpixel((cx + dx, cy + dy)) == highlight]
        dx, dy = max(ridge, key=lambda p: p[0] ** 2 + p[1] ** 2)
        assert 5.5 <= math.hypot(dx, dy) <= 7, "Arrow tip missing from the framebuffer"
        angle = math.degrees(math.atan2(dy, dx))
        expected = ((heading + 8) // 16 % 16) * 22.5
        assert abs((angle - expected + 180) % 360 - 180) < 6, (heading, angle)
    print("Automap pause, weapon selection, and all 16 arrow directions passed.")


def check_keycards(gb):
    tap(gb,"start",150)
    for mode in TITLE_CYCLE:
        if mode == 2:  # Geometry Only suspends normal gameplay.
            continue
        if mode != SHARED:
            tap(gb,"start")
            tap(gb,"a")
            if mode == 5:
                assert gb.memory[0xc2ff] == 2
                tap(gb,"a")
            tap(gb,"start",150)
        assert gb.memory[0xc2ff] == mode
        for keys in (7,0,1,2,3,4,5,6):
            # The LCD can stop mid-portrait upload, after keys are drawn
            # but before the HUD caches them. Wait for the bank-one
            # transfer to finish before changing inventory from the host.
            for _ in range(45):
                if not (gb.memory[0xff4f] & 1):
                    break
                gb.tick(1,True)
            else:
                raise AssertionError(("VRAM bank one stayed selected",mode,keys))
            gb.memory[0xc19a] = keys
            gb.tick(45,True)
            # The rightmost 16 pixels contain three stacked, recessed slots.
            slots = [gb.screen.image.crop((144,y,160,y+8)) for y in (112,120,128)]
            if keys == 7:
                cards = [slot.tobytes() for slot in slots]
                assert all(len(slot.getcolors()) >= 3 for slot in slots)
                if mode != 3:
                    assert len(set(cards)) == 3, ("Indistinguishable cards",mode)
            elif keys == 0:
                empty = slots[0].tobytes()
                assert all(slot.tobytes() == empty for slot in slots) and empty not in cards
                colors = slots[0].convert("RGB").getcolors()
                assert sorted(n for n,_ in colors) == [14,14,100], ("Slot border",mode)
                assert all(max(c)-min(c) <= 16 for _,c in colors), ("Tinted slot",mode)
            else:
                for i,slot in enumerate(slots):
                    expected = cards[i] if keys & (1 << i) else empty
                    assert slot.tobytes() == expected, ("Key slot",i,mode,keys)
    print("All eight keycard inventories matched the LCD in all six gameplay modes.")


class SpriteReference:
    def __init__(self):
        self.poses = {}

    def add(self, name, data):
        if name.startswith(("gun_", "obj_")):
            count = data[0] * data[1]
            pixels = data[2 + count:]
            self.poses[name] = [(data[2 + i], pixels[32 * i:32 * (i + 1)]) for i in range(count)]


def sprite_slot(bank, tile):
    if not bank:
        return (1, 88) if tile >= 88 else (0, 48 if tile >= 48 else 0)
    if tile < 88:
        return (2, 0) if tile < 48 else (3, 48)
    assert tile < 128, ("Actor overlaps the background atlas", tile)
    slot = (tile - 88) // 8
    return 4 + slot, 88 + 8 * slot


class SpriteFrames:
    def __init__(self, wad):
        self.pending_weapon_frame = None
        self.displayed_frame = None
        self.displayed_map = None
        self.displayed_strips = {}
        reference = SpriteReference()
        from flat_projection import write_projection
        source = Wad(wad)
        make_art(source, reference)
        write_projection(source, None, reference)
        self.by_strip = defaultdict(list)
        for name, strips in reference.poses.items():
            for index, (palette, pixels) in enumerate(strips):
                if palette < 8:
                    self.by_strip[name.startswith("gun_"), index, palette].append((name, pixels))

    @lru_cache(maxsize=32768)
    def possible(self, gun, index, palette, pixels, offset, cut):
        # Four-pixel wall lanes can divide an eight-pixel strip into at most
        # three parts. Every surviving source bit and both bitplanes must match.
        masks = {255}
        if not gun:
            lanes = [(0x80 >> x, (x+offset)//4) for x in range(8)]
            masks.update(sum(bit for bit, lane in lanes if flags & (1 << lane)) for flags in range(1, 8))
        matches = set()
        for name, source in self.by_strip[gun, index, palette]:
            if cut:
                source = source[:-cut] + bytes(cut)
            if pixels == source or any(pixels == bytes(v & mask for v in source)
                                       for mask in masks if mask != 255):
                matches.add(name)
        return matches

    def check(self, gb):
        groups = {}
        displayed = defaultdict(set)
        page_id = (gb.memory[0xff40] & 8, gb.memory[0xc2db])
        consecutive = self.displayed_frame == gb.frame_count-1 and self.displayed_map == page_id
        scanlines = [0] * 144
        for y, x, tile, attr in struct.iter_unpack("4B", bytes(gb.memory[OAM:OAM+160])):
            if not y:
                continue
            assert 0 < y < 128 and 0 < x < 168 and tile % 2 == 0
            bank = (attr >> 3) & 1
            slot, base = sprite_slot(bank, tile)
            address = 0x8000 + tile * 16
            pixels = bytes(gb.memory[bank, address:address+32])
            matches = self.possible(slot == 0, (tile-base)//2, attr & 7, pixels,
                                    x & 3, max(0, y-112)*2)
            if slot in (1,2,3) and not matches:
                # The displayed OAM can still reference the previous page
                # while the next camera's floor spans are being generated.
                rows = gb.memory[5,0xdd6c+slot]
                trim = gb.memory[5,0xdd74+slot]
                if rows and (tile-base)//2 % rows == rows-1-(trim//16):
                    matches = matches | self.possible(False,(tile-base)//2,attr&7,pixels,x&3,2*(trim%16))
                # Straight stair crests crop the bottom of a resident 8x16
                # strip just like the HUD. Only accept a cut at a projected
                # floor boundary in one of the strip's displayed columns.
                for col in range(max(0,x-8)//8, min(159,x-1)//8+1):
                    count = min(8,gb.memory[7,0xd3c0+col])
                    for edge in range(count):
                        row = gb.memory[7,0xd281+16*col+2*edge]
                        if y-16 < row < y:
                            matches = matches | self.possible(False,(tile-base)//2,attr&7,pixels,x&3,(y-row)*2)
            sample = y, x, tile, attr, pixels
            displayed[slot].add(sample)
            # The staging buffer can already contain the next floor cut while
            # the LCD still displays the last verified slot on the same world page.
            if not matches and consecutive and slot in (1, 2, 3):
                prior = self.displayed_strips.get(slot)
                if prior and sample in prior[0]:
                    matches = prior[1]
            groups[slot] = groups[slot] & matches if slot in groups else matches
            assert groups[slot], f"Slot {slot} mixes strips from different poses or contains damaged tiles"
            for line in range(max(0, y-16), y):
                scanlines[line] += 1
        if 0 not in groups:
            # Weapon switching can put the entire pose below the status bar.
            # The DMA destination is selected just before waiting for VBlank.
            # For that one refresh OAM can still contain the fully lowered
            # pose while the shadow OAM contains the first raised strips.
            page = int(gb.memory[0xc0a0] == 0)
            counts = [gb.memory[5,0xda80], gb.memory[5,0xd780]]
            if counts[page]:
                layout = 0xd600 if page else 0xd900
                for i in range(counts[page]):
                    staged = bytes(gb.memory[0xc000+4*i:0xc004+4*i])
                    cached = bytes(gb.memory[5,layout+4*i:layout+4*i+4])
                    assert staged[0] and staged[::2] == cached[::2] and staged[3] == cached[3]
                assert self.pending_weapon_frame != gb.frame_count-1, "The raised gun missed its OAM DMA"
                self.pending_weapon_frame = gb.frame_count
                page ^= 1
            assert gb.memory[5,0xda88+page] and not counts[page], "The weapon disappeared"
        peak = max(scanlines)
        assert peak <= 10, f"{peak} objects share a native scanline"
        self.displayed_frame = gb.frame_count
        self.displayed_map = page_id
        self.displayed_strips = {slot: (samples, groups[slot]) for slot, samples in displayed.items()}
        return groups.get(0,set()), peak


def check_sprites(gb, wad):
    reference = SpriteFrames(wad)
    tap(gb, "select")
    tap(gb, "right")
    tap(gb, "a", 190)
    poses = set()
    frames = peak = 0
    # Let a single shot reach its release pose before testing held-trigger refire.
    inputs = [(["a"], 3), ([], 90), (["a"], 65), (["up", "a"], 85), (["right", "a"], 160),
              (["left"], 265), (["down", "a"], 105), ([], 50)]
    for buttons, duration in inputs:
        for button in buttons:
            gb.button_press(button)
        for _ in range(duration):
            gb.tick(1, False)
            if gb.memory[MODE] != 1:
                continue
            assert gb.memory[LCDC] & 2, f"All hardware sprites disabled on combat refresh {frames}"
            guns, occupancy = reference.check(gb)
            pistols = {name for name in guns if name.startswith("gun_1_")}
            assert pistols, f"Incorrect weapon on combat refresh {frames}"
            peak = max(peak, occupancy)
            frames += 1
            poses.update(pistols)
        for button in buttons:
            gb.button_release(button)
    assert frames > 450 and {"gun_1_0", "gun_1_1", "gun_1_3", "gun_1_4"} <= poses
    print(f"Checked {frames} combat frames. Peak hardware sprites on a scanline was {peak}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, help="Also compare live sprite tiles to the converted Doom artwork")
    options = parser.parse_args()
    checks = [check_movement, check_turning, check_automap, check_keycards]
    if options.wad:
        checks.append(lambda gb: check_sprites(gb, options.wad))
    for check in checks:
        gb = PyBoy(str(options.rom), window="null", sound_emulated=False)
        try:
            gb.set_emulation_speed(0)
            gb.tick(165, False)
            check(gb)
        finally:
            gb.stop(save=False)
