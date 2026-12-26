"""Check the actual CGB background against independent intersections with the Doom IWAD."""

import argparse
from contextlib import contextmanager
import math
import struct
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from pyboy import PyBoy
from view_modes import TITLE_CYCLE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from performance_art import SHADED
from cartridge_art import OBJ, add_weapon_art, texture
from wad import Wad, name
from wall_geometry import level_chunks


def background(gb):
    """Decode the visible page using the CGB's signed tile IDs and VRAM-bank attributes."""
    lcd = gb.memory[0xff40]
    page = 0x9c00 if lcd & 8 else 0x9800
    tiles = gb.memory[0, page:page + 448]
    attrs = gb.memory[1, page:page + 448]
    banks = [gb.memory[i, 0x8000:0x9800] for i in range(2)]
    frame = []
    for y in range(112):
        row = []
        for x in range(1, 160, 2):
            i = y // 8 * 32 + x // 8
            tile = tiles[i]
            if not lcd & 16 and tile < 128:
                tile += 256
            addr = tile * 16 + 2 * ((7 - y % 8) if attrs[i] & 64 else y % 8)
            bank = banks[(attrs[i] >> 3) & 1]
            bit = x % 8 if attrs[i] & 32 else 7 - x % 8
            row.append((bank[addr] >> bit & 1) | (bank[addr + 1] >> bit & 1) << 1)
        frame.append(row)
    return frame


class Reference:
    def __init__(self, wad, mission=1):
        self.wad = wad
        chunks = level_chunks(wad, 1, mission)
        self.sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
        self.sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
        self.lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
        self.vertices = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        self.start = next((x, y) for x, y, _, t, _ in struct.iter_unpack("<5h", chunks["THINGS"]) if t == 1)

    @lru_cache(None)
    def pixels(self, material):
        return texture(self.wad, material)

    def intersections(self, origin, yaw, column, texture_column=None):
        x, y = origin
        angle = -yaw * math.tau / 256
        across = (2 * column + 1 - 80) / 80
        rx = math.cos(angle) + across * math.sin(angle)
        ry = math.sin(angle) - across * math.cos(angle)
        tex_across = across if texture_column is None else (2 * texture_column + 1 - 80) / 80
        tx = math.cos(angle) + tex_across * math.sin(angle)
        ty = math.sin(angle) - tex_across * math.cos(angle)
        hits = []
        for ai, bi, flags, _, _, right, left in self.lines:
            ax, ay = self.vertices[ai]
            bx, by = self.vertices[bi]
            vx, vy = bx - ax, by - ay
            det = rx * vy - ry * vx
            if not det:
                continue
            dx, dy = ax - x, ay - y
            depth = (dx * vy - dy * vx) / det
            t = (dx * ry - dy * rx) / det
            if not (0 <= t < 1 and depth > 0):
                continue
            near, far = (right, left) if det < 0 else (left, right)
            if near == 65535:
                continue
            side = self.sides[near]
            tex_det = tx * vy - ty * vx
            tex_t = (dx * ty - dy * tx) / tex_det if tex_det else t
            u = side[0] + math.hypot(vx, vy) * (tex_t if near == right else 1 - tex_t)
            f, c = self.sectors[side[-1]][:2]
            bf, bc = self.sectors[self.sides[far][-1]][:2] if far != 65535 else (f, c)
            hits.append((depth, u, f, c, bf, bc, far, side, flags, abs(vy) > abs(vx)))
        return sorted(hits)

    def samples(self, hits, y, eye):
        for depth, u, floor, ceil, bf, bc, far, side, flags, north_south in hits:
            z = eye + (56 - y) * depth / (160 * 112 / 168)
            if z <= floor or z >= ceil:
                return
            if far == 65535:
                key, anch = name(side[4]), floor if flags & 16 else ceil
                bottom_pegged = bool(flags & 16)
            elif z > bc and bc < ceil:
                key, anch = name(side[2]), ceil if flags & 8 else bc
                bottom_pegged = not flags & 8
            elif z < bf and bf > floor:
                key, anch = name(side[3]), ceil if flags & 16 else bf
                bottom_pegged = False
            elif name(side[4]) != "-":
                # Exclude masked openings from the opaque-wall reference.
                return
            else:
                continue
            if key == "-" or min(abs(z - h) for h in (floor, ceil, bf, bc)) < 3:
                return
            pixels, (_, period_shift, width_shift, height) = self.pixels(key)
            anchor = anch + side[1] + (height if bottom_pegged else 0)
            mip = sum(depth >= switch for switch in (104, 245, 540))
            width = 1 << width_shift
            first = sum(width >> i for i in range(mip))
            # At ray/texture boundaries either neighbor is legitimate at fixed-point precision.
            # Only score interiors whose expected shade is stable across that footprint.
            reach = max(1, math.ceil(depth / 210))
            shades = set()
            for du in (-reach, 0, reach):
                column = (math.floor(u + du) % (1 << period_shift)) >> (period_shift - width_shift + mip)
                for dv in (-reach, 0, reach):
                    row = math.floor((anchor - z + dv) / 2) % 64
                    shades.add(pixels[(first + column) * 64 + row])
            if len(shades) == 1 and max(shades) < 128:
                shade = shades.pop()
                # The reference ray identifies the visible sidedef independently.
                light = self.sectors[side[-1]][4]
                if key in SHADED and (light < 112 or (light < 224 and not north_south)):
                    return (0, 1, 1, 2)[shade]
                return shade
            return


def check_opening_piers(gb, reference):
    """Measure each visible support against the walls immediately beside it."""
    from itertools import groupby
    gb.tick(4, True)
    luma = gb.screen.ndarray[50:59,:,:3] @ np.array([.2126, .7152, .0722])
    levels = [luma[:,8*x+2:8*x+6].mean() for x in range(20)]
    columns = []
    for col in range(20):
        hit = next(h for h in reference.intersections(reference.start,192,4*col+1.5)
                   if h[6] == 65535)
        if name(hit[7][4]) == "BROWN1":
            columns.append(col)
    rises = []
    for _, group in groupby(enumerate(columns), key=lambda item: item[1]-item[0]):
        xs = [col for _, col in group]
        left, right = xs[0], xs[-1]
        flanks = (levels[left-1] + levels[right+1]) / 2
        rises.append(np.mean(levels[left:right+1]) - flanks)
    assert len(rises) == 4 and min(rises) >= 12, rises
    print("Opening pillar luminance above neighboring walls (0–255):",
          ", ".join(f"{value:.1f}" for value in rises))


def check_hangar_crossing(gb, reference):
    """Drive through the blue recess and check the previously broken metal wall."""
    from io import BytesIO

    initial = BytesIO()
    gb.save_state(initial)
    try:
        # Inspect the geometry behind the objects. A close billboard can now
        # occupy background tiles over the floor and wall being measured.
        for i in range(int.from_bytes(gb.memory[0xc102:0xc104], "little")):
            gb.memory[4, 0xd004+6*i] = 255
        gb.memory[0xc271:0xc273] = [0, 0]
        gb.tick(100, False)
        for target in (1388, 1328, 932):
            gb.button_press("up")
            for _ in range(180):
                if int.from_bytes(gb.memory[0xc184:0xc186], "little") <= target:
                    break
                gb.tick(1, False)
            else:
                raise AssertionError(f"Forward input missed Hangar position {target}")
            gb.button_release("up")
            gb.tick(12, False)
            assert int.from_bytes(gb.memory[0xc182:0xc184], "little") == 1856
            assert gb.memory[0xc197] == 192
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            if target == 1328:
                # The visible foreground is FLAT14. Its new native pattern
                # is a solid, steady blue while the room moves around it.
                assert all(gb.memory[0, page + 12*32 + x] == 119 and
                           gb.memory[1, page + 12*32 + x] & 15 == 11 for x in range(4, 16))
                tile = bytes(gb.memory[1, 0x9000 + 119*16 : 0x9000 + 120*16])
                assert tile == bytes((255, 0)) * 8
        final_y = int.from_bytes(gb.memory[0xc184:0xc186], "little")
        origin = reference.start[0], reference.start[1] + 1616 - final_y
        lanes = []
        for col in range(1, 19):
            hit = reference.intersections(origin, 192, col * 4 + 1.5)[0]
            assert hit[6] == 65535 and name(hit[7][4]) == "STARTAN3"
            # An uninterrupted vertical panel has the same metal finish at
            # every sampled height. Sprite overlays do not change the BG.
            hues = {gb.memory[1, page + 32*row + col] & 7 for row in range(1, 13)}
            assert len(hues) == 1, (col, hues)
            lanes.append(hues.pop())
        assert set(lanes) == {0, 1} and sum(a != b for a, b in zip(lanes, lanes[1:])) == 1
        # Inspect rendered pixels on every refresh. A transient OBJ disable
        # still leaves correct tile data and OAM in memory when read back.
        class Art(dict):
            add = dict.__setitem__

        art = Art()
        add_weapon_art(reference.wad,art)
        pistol = art["gun_1_0"]
        count = pistol[0]
        coords, colors = [], []
        for dx,dy,tile,pal in struct.iter_unpack("<bbBB",pistol[3+33*count:]):
            start = 2+count+16*tile
            bits = np.unpackbits(np.frombuffer(pistol[start:start+32],np.uint8)).reshape(16,2,8)
            ink = bits[:,0] + 2*bits[:,1]
            y,x = np.nonzero(ink)
            visible = y+96+dy < 112
            coords.extend(zip(y[visible]+96+dy,x[visible]+72+dx))
            colors.extend(OBJ[pal,ink[y[visible],x[visible]]] & 248)
        yy,xx = np.array(coords).T
        for frame in range(36):
            gb.tick(1, True)
            assert np.array_equal(gb.screen.ndarray[yy,xx,:3],colors), (
                f"Ready pistol pixels changed on refresh {frame}"
            )
        print("Crossed the carpet by controller. All 18 sampled wall columns kept their finish.")
    finally:
        gb.button_release("up")
        initial.seek(0)
        gb.load_state(initial)


def check(gb, reference):
    gb.set_emulation_speed(0)
    gb.tick(170, False)
    gb.memory[0xc2ff] = 0  # This fixture compares wall art with the IWAD.
    gb.button_press("start")
    gb.tick(9, False)
    gb.button_release("start")
    gb.tick(195, False)
    check_opening_piers(gb, reference)
    check_hangar_crossing(gb, reference)
    total = matches = 0
    sx, sy = reference.start
    views = [(sx, sy, yaw) for yaw in (192, 208, 224, 0, 32, 48, 60, 64, 68, 80, 112, 144, 160)]
    # In Hangar, linedef 5 joins (1280,-3552) and (1152,-3648). Approach
    # its midpoint at an oblique heading, through the same walkable sector.
    approaches = [(1187, -3562, 54), (1194, -3571, 54), (1202, -3581, 54)]
    diagonal_errors = []
    for wx, wy, yaw in views + approaches:
        x, y = 1856 + wx - sx, 1616 - (wy - sy)
        gb.memory[0xc182:0xc186] = list(struct.pack("<HH", x, y))
        gb.memory[0xc197] = yaw
        gb.memory[0xc1a6] = 1
        for _ in range(200):
            gb.tick(1, False)
            if not gb.memory[0xc1a6]:
                break
        assert not gb.memory[0xc1a6] and gb.memory[0xc197] == yaw
        if yaw == 192:
            # Eleven of the twenty Hangar entrance rays used to run out of
            # local grid and leave the far wall open in the center of the view.
            depths = struct.unpack("<40H", bytes(gb.memory[0xc1b8:0xc208]))
            assert max(depths) < 1024, "Opening view lost its distant wall"
            # The low CEIL3_5 panels in sector 38 hide the taller room beyond
            # the pillars. Only the recessed FLAT14 carpet is blue.
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            def plane_at(col, row, palette):
                address = page + 32*row + col
                tile = gb.memory[0,address]
                return (tile < 144 or tile >= 224) and (gb.memory[1,address] & 15) == 8+palette
            assert all(plane_at(col, 3, 5) for col in range(5,15)), "Rear wall pierced the near ceiling"
            # The near blue step now cuts through row nine. Decode the texels
            # so both a partial edge and a full blue tile are scored correctly.
            pixels = background(gb)
            for col in range(7,13):
                assert gb.memory[1, page + 9*32 + col] & 7 == 3
                assert any(pixels[y][col*4+2] in (1,2) for y in range(72,80)), (
                    "Blue recess disappeared behind its step", col)
            assert all(plane_at(col,11, 5) for col in range(7,13)), "Carpet spilled onto the near floor"
        if (wx, wy, yaw) in approaches:
            depths = struct.unpack("<40H", bytes(gb.memory[0xc1b8:0xc208]))[::2]
            for col, actual in enumerate(depths):
                expected = reference.intersections((wx, wy), yaw, col*4 + 1.5)[0][0]
                diagonal_errors.append(abs(actual - expected))
        frame = background(gb)
        if yaw == 0:
            # These rays enter the side of the metal wall beside a strip light.
            # Both WAD lines occupy the same 16-unit collision cell.
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            for col in (17, 18, 19):
                hit = next(h for h in reference.intersections((wx, wy), yaw, 4*col+1.5)
                           if h[6] == 65535)
                assert name(hit[7][4]) == "STARTAN3"
                assert gb.memory[1, page+7*32+col] & 15 in (0, 1)
        if yaw == 64:
            # Decode the wall portion of the partial 8x8 contour tile and
            # compare the visible lintel with the continuous linedef projection.
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            errors = []
            for x in range(8, 72):
                hit = next(h for h in reference.intersections((wx, wy), yaw, x) if h[6] == 65535)
                if name(hit[7][4]) != "DOOR3":
                    continue
                expected_y = round(56 - (hit[3]-41)*(160 * 112 / 168)/hit[0])
                for y in range(40):
                    address = page+(y//8)*32+x//4
                    tile = gb.memory[0, address]
                    if gb.memory[1, address] & 8:
                        continue
                    if tile < 160 or frame[y][x] == (1 if tile >= 224 else 2):
                        errors.append(abs(expected_y-y))
                        break
            assert len(errors) >= 32 and sum(errors)/len(errors) < 1.0, errors
            print(f"Mean door-lintel error {sum(errors)/len(errors):.2f} pixels over {len(errors)} samples.")
        score = tested = 0
        for x in range(1, 80, 2):
            hits = reference.intersections((wx, wy), yaw, x)
            for y in range(2, 112, 3):
                expected = reference.samples(hits, y, eye=41)
                if expected is not None:
                    tested += 1
                    score += expected == frame[y][x]
        print(f"({wx}, {wy}), heading {yaw:3}: {score}/{tested} interior wall samples", flush=True)
        assert tested >= 60 and score / tested >= 0.45, (yaw, score, tested)
        total += tested
        matches += score
    mean_error = sum(diagonal_errors) / len(diagonal_errors)
    assert mean_error < 3.0, mean_error
    print(f"Mean diagonal depth error {mean_error:.2f} map units across {len(diagonal_errors)} rays.")
    assert matches / total >= 0.76, (matches, total)
    print(f"Matched {matches}/{total} stable wall samples across {len(views+approaches)} Hangar views.")


def hangar_spawn_address(rom):
    # Find the unique Hangar spawn independently of the scenery sector count.
    # Only modify the in-memory emulator cartridge.
    signature = struct.pack("<HHB", 1856, 1616, 192)
    data = rom.read_bytes()
    assert data.count(signature) == 1
    return divmod(data.index(signature), 0x4000)


@contextmanager
def hangar_camera(rom, reference, x, y, yaw):
    # Override only the five spawn bytes in this emulator instance.
    bank, offset = hangar_spawn_address(rom)
    sx, sy = reference.start
    gb = PyBoy(str(rom), window="null", sound_emulated=False)
    try:
        gb.memory[bank, 0x4000+offset:0x4005+offset] = struct.pack("<HHB", 1856+x-sx, 1616+sy-y, yaw)
        gb.set_emulation_speed(0)
        gb.tick(180, False)
        gb.memory[0xc2ff] = 0  # Begin paired texture checks with the authored art.
        gb.button("start", 8)
        gb.tick(108, False)
        # PLAY is set before level loading and the first LCD page transfer.
        # Wait for the controller loop before issuing fixture input.
        for _ in range(180):
            if gb.memory[0xc1a4] == 1 and gb.memory[0xc18a] >= 2 and gb.memory[0xff40] & 128:
                break
            gb.tick(1, False)
        else:
            raise AssertionError("The Hangar camera never entered the gameplay loop")
        yield gb
    finally:
        gb.stop(save=False)


def check_recess_sightlines(rom, reference):
    """Check the receding face from the five reported poses against the IWAD."""
    sx, sy = reference.start
    for advance in (0, 9, 18, 27, 36):
        origin = sx, sy + advance
        with hangar_camera(rom, reference, *origin, 192) as gb:
            assert gb.memory[0xc0ba] == 56, "Shallow carpet curbs tilted the horizon"
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            pixels = np.asarray(background(gb))
            samples = []
            for x in range(13, 75, 2):
                visible_bottom = 112
                for z, _, low, _, high, _, far, side, _, along_y in reference.intersections(
                        origin, 192, (x-.5)/2):
                    if far == 65535:
                        break
                    bottom = min(visible_bottom, 56 + (41-low)*(160*112/168)/z)
                    top = 56 + (41-high)*(160*112/168)/z
                    if (along_y and low < high and name(side[3]) == "STEP6"
                            and all(name(reference.sectors[j][2]) == "FLAT14"
                                    for j in (side[-1], reference.sides[far][-1]))
                            and top + .5 < bottom):
                        samples.append((x, round((top+bottom)/2-.5)))
                    visible_bottom = min(bottom, top)
            matches = 0
            for x, y in samples:
                matches += any(gb.memory[1, page+32*(v//8)+x//8] & 7 == 3
                               and pixels[v,x//2] == 3 for v in range(y-2, y+3))
            assert len(samples) >= 8 and matches >= .75*len(samples), (origin, matches, len(samples))
            print(f"Opening approach +{advance}: {matches}/{len(samples)} diagonal samples within two LCD pixels.")


def select_view(gb, mode, return_frames=150):
    """Select a renderer with the normal automap controls."""
    if gb.memory[0xc2ff] == mode:
        return
    gb.button("start", 6)
    gb.tick(100, True)
    for _ in range(len(TITLE_CYCLE) - 1):
        gb.button("a", 6)
        gb.tick(24, True)
        if gb.memory[0xc2ff] == mode:
            break
    assert gb.memory[0xc2ff] == mode
    gb.button("start", 6)
    gb.tick(return_frames, True)


def check_hangar_planes(rom, reference):
    # The first and last three rows at spawn show unobstructed ceiling and
    # paving. The previous solid ceiling and thin grid passed all wall probes.
    with hangar_camera(rom, reference, *reference.start, 192) as gb:
        def planes():
            frame = np.asarray(background(gb))
            return np.stack((frame[:24], frame[-24:]))

        gb.tick(15, True)
        textured = planes()
        for surface, pixels in enumerate(textured):
            assert set(np.unique(pixels)) == {surface, surface+1}
            coverage = (pixels == surface).mean()
            assert .10 < coverage < .75, ("missing panel relief", surface, coverage)
        select_view(gb, 1)
        assert gb.memory[0xc2ff] == 1
        # Flat lighting may vary with distance. At a fixed distance every
        # two-pixel dither cell on a bare plane must repeat horizontally.
        for plane in planes():
            # The rightmost strip can see sky through the open window.
            paving=plane[:,8:-8]
            assert np.array_equal(paving[:,2:],paving[:,:-2])
        select_view(gb, 0)
        assert gb.memory[0xc2ff] == 0 and np.array_equal(textured, planes())
        print("Hangar ceiling and floor retain their relief after a texture-toggle round trip.")


def check_imp_platform(rom, reference):
    # Match the wall crest directly below the imp against the original ledge.
    origin = (3024, -3278)
    yaw = 32
    # An imp fireball can explode against the camera while a mode is being
    # switched. Start each wall measurement without live attackers so the
    # explosion artwork cannot replace the crest's background tiles.
    from test_episode_consistency import Camera, Mission
    data = rom.read_bytes()
    level = Mission(data, reference.wad, 1)
    cam = Camera(data, level, 1)
    monsters = [i for i, actor in enumerate(level.actors) if actor[2] < 6]
    try:
        for mode in (0, 1, 3):
            gb = cam.view(origin[0] - level.ox, level.oy - origin[1], yaw, mode, hidden=monsters)
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            for col in range(5, 9):
                hit = next(h for h in reference.intersections(origin, yaw, 4*col + 1.5)
                           if h[6] != 65535 and reference.sides[h[6]][-1] == 59 and h[4] > h[2])
                eye = reference.sectors[60][0] + 41
                expected = 56 + (eye - hit[4]) * (160*112/168) / hit[0]
                edges = []
                for row in range(14):
                    tile = gb.memory[0, page+row*32+col]
                    if 44 <= tile < 52:
                        edges.append(row*8 + tile-44)
                assert any(abs(y-expected) <= 3 for y in edges), (mode, col, expected, edges)
    finally:
        cam.gb.stop(save=False)
    print("The imp platform crest follows the Doom ledge within three LCD pixels in all three modes.")


def check_flat_computer_room(rom, reference):
    # This oblique view sees a steel return, cabinet fronts, and two
    # carpeted steps behind the actors. In the old flat view the cabinet
    # glass and the walkable carpet used exactly the same LCD color.
    with hangar_camera(rom, reference, 2131, -2518, 220) as gb:
        # Moving actors are composited into the background tiles too. Keep
        # them out of the wall sample when comparing the two texture toggles.
        for index in range(int.from_bytes(gb.memory[0xc102:0xc104], "little")):
            kind = 0xd004 + 6 * index
            if gb.memory[4, kind] < 6:
                gb.memory[4, kind] = 255
        gb.tick(150, True)
        # Deep calls during level setup leave arbitrary data below SP. These
        # 32 bytes used to hold the tail of a texture-coordinate lookup.
        samples = []
        for value in (0, 31):
            assert gb.register_file.SP >= 0xcf00
            gb.memory[0xcee0:0xcf00] = [value] * 32
            gb.memory[0xc1a6] = 2  # redraw the same pose
            gb.tick(32, True)
            samples.append(background(gb))
        assert samples[0] == samples[1], "Stale stack contents changed wall pixels"
        depth = bytes(gb.memory[0xc1b8:0xc208])
        textured_wall = gb.screen.ndarray[20:36, :, :3].copy()
        select_view(gb, 1)
        assert gb.memory[0xc2ff] == 1 and bytes(gb.memory[0xc1b8:0xc208]) == depth
        # Take the median along each column so the one-pixel panel joints
        # don't dominate the comparison between wall and carpet colors.
        wall = np.median(gb.screen.ndarray[16:40, 28:157:8, :3], axis=0)
        floor = gb.screen.ndarray[108, 148, :3].astype(float)
        weights = np.array([.2126, .7152, .0722])
        assert len(np.unique(wall, axis=0)) >= 3, "The cabinet casing or its return vanished"
        assert (wall @ weights).min() - floor @ weights >= 16, "Cabinet front merges with the floor"
        page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
        attrs = np.array(gb.memory[1,page:page+448]).reshape(14,32)[:,:20]
        attrs = (attrs & 15).repeat(8,axis=0).repeat(4,axis=1)
        shades = np.asarray(background(gb))
        # Inside the blue floor tiles, the warm riser occupies only the
        # pixels between the two projected floor heights.
        face = ((attrs == 11) & (shades == 3))[64:112, 48:]
        assert np.count_nonzero(face) >= 16 and np.any(face[1:] != face[:-1]), "Sub-tile risers vanished"
        select_view(gb, 0)
        assert gb.memory[0xc2ff] == 0 and bytes(gb.memory[0xc1b8:0xc208]) == depth
        assert np.array_equal(textured_wall, gb.screen.ndarray[20:36, :, :3])
    # A second rifleman exceeds the hardware sprite budget in this view.
    # His software sprite must retain both skin highlights and the bright
    # cabinet color through the transparent pixels around him.
    with hangar_camera(rom, reference, 2135, -2420, 0) as gb:
        gb.tick(30, True)
        select_view(gb, 1, return_frames=80)
        for _ in range(72):
            frame = gb.screen.ndarray[:, :, :3]
            # His head rises as he approaches the camera. Keep both distances
            # in view while excluding the other rifleman on the left.
            region = frame[16:65, 72:89]
            cabinet = frame[19, 80]
            assert (region == cabinet).all(axis=2).sum() >= 90, "A sprite tile recolored the cabinet"
            skin = (region[:, :, 0] > 200) & (region[:, :, 1] > 140) & (region[:, :, 2] < 160)
            assert skin.sum() >= 12, "The cabinet palette erased the rifleman's face"
            gb.tick(1, True)
    print("Flat cabinets, carpeted risers, soldier transparency, camera depth, and textured restoration passed.")


def check_front_ledge(rom, reference):
    # Test the width of the visible intermediate tread, including viewpoints
    # where the near slab completely hides it. Decode BG pixels below sprites.
    sx, sy = reference.start
    totals = [0, 0]
    for advance in (0,32,64,80,96,112):
        origin = sx, sy+advance
        with hangar_camera(rom, reference, *origin, 192) as gb:
            for flat in range(2):
                if flat:
                    select_view(gb, 1, 120)
                page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
                pixels = background(gb)
                matched = 0
                for x in (65,73,81,89,97):
                    crossings = [h for h in reference.intersections(origin,192,(x-.5)/2)
                                 if h[6] != 65535 and h[2] != h[4]]
                    assert [(h[2],h[4]) for h in crossings[:2]] == [(0,-8),(-8,-16)]
                    outer,inner = [56+(41-h[2])*(160*112/168)/h[0] for h in crossings[:2]]
                    for y in range(round(outer)-4,round(outer)+4):
                        expected = 0 if y+.5 >= outer else 2 if y+.5 >= inner else 1
                        attr = gb.memory[1,page+32*(y//8)+x//8]
                        actual = pixels[y][x//2] if (attr&7)==3 else 0
                        matched += actual == expected
                assert matched >= 35, (advance,flat,matched)
                totals[flat] += matched
    print(f"Dry deck, blue border and carpet: {totals[0]}/240 textured, {totals[1]}/240 flat.")


def check_stairwell(rom, reference):
    """Measure the shaft and the visible STEP6 edges at the reported camera."""
    for x, y, yaw, columns in ((372,-3211,97,range(14,20)), (405,-3232,128,range(8,12))):
        with hangar_camera(rom, reference, x, y, yaw) as gb:
            gb.tick(2, True)
            luma = gb.screen.ndarray[:112,:,:3] @ np.array([.2126,.7152,.0722])
            if yaw == 97:
                # The silver shaft rises overhead from the copper pedestal.
                assert np.sum(luma[10:40,47:63] > 75) >= 80
                faces = [[], []]
                for col in range(20):
                    hit = reference.intersections((x,y), yaw, 4*col+1.5)[0]
                    depth, _, floor, _, top, _, _, side, _, north_south = hit
                    if name(side[3]) == "TEKWALL4" and top > floor:
                        # Stay inside the vertical face, clear of its top,
                        # the floor, and the weapon in the foreground.
                        y0 = round(56 + (33-top+5)*(160*112/168)/depth)
                        y1 = min(83,round(56 + (33-floor-5)*(160*112/168)/depth))
                        faces[north_south].extend(luma[y0:y1,8*col+3:8*col+5].ravel())
                contrast = np.mean(faces[1]) - np.mean(faces[0])
                assert min(map(len,faces)) >= 80 and contrast >= 12, contrast
                print(f"Pedestal face contrast in the marked view: {contrast:.1f}/255.")
            matched = total = 0
            for col in columns:
                hits = reference.intersections((x,y), yaw, 4*col+1.5)
                for depth, _, floor, _, high, _, far, side, _, _ in hits:
                    if far == 65535:
                        break
                    if name(side[3]) != "STEP6" or high <= floor:
                        continue
                    # Both cameras stand on the -8 floor with a 41-unit eye.
                    top = round(56 + (33-high)*(160*112/168)/depth)
                    if 4 <= top <= 102:
                        edge = luma[top-4:top+5,col*8+4]
                        matched += edge.max() >= 75 and np.ptp(edge) >= 18
                        total += 1
            assert matched >= total*.5 and total >= 20, (yaw, matched, total)
            print(f"Stairwell heading {yaw}: {matched}/{total} riser samples with a visible edge.")


def check_stair_motion(rom, reference):
    with hangar_camera(rom, reference, 372, -3232, 128) as gb:
        for button, start, end in (("up",33,145), ("down",145,33)):
            heights = [gb.memory[0xffc2]]
            assert heights[0] == start
            # Brief taps let the camera settle on every riser. A full-speed
            # crossing can span multiple steps between two rendered frames.
            for frame in range(1800):
                if frame % 30 == 0:
                    gb.button(button, 2)
                gb.tick(1,False)
                height = gb.memory[0xffc2]
                if height != heights[-1]:
                    heights.append(height)
                if height == end:
                    break
            assert heights == list(range(start,end,8 if end>start else -8))+[end], heights
            gb.tick(12,False)
            assert gb.memory[0xffc2] == end
        print("Climbed and descended seven risers with eight-unit camera increments.")


@contextmanager
def published_camera(gb, rom):
    """Track the camera actually published by either native LCD presenter.

    Render-buffer cache coordinates can change while that buffer still owns
    the front page. Reading them at a refresh boundary therefore mislabels an
    older stair frame as an already-rendered landing. Capture the pending
    camera at video_present entry and commit it only after its LCDC write.
    """
    rom = Path(rom)
    candidates = (rom.with_suffix(".noi"), Path(str(rom)+".debug/symbols.noi"))
    symbols = next((path for path in candidates if path.is_file()), None)
    assert symbols is not None, ("Matching native symbols required for LCD camera tracking", rom)
    definitions = {}
    for line in symbols.read_text().splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] == "DEF":
            definitions[fields[1]] = int(fields[2], 16)
    begin, end = definitions["_video_present"], definitions["_video_hud"]
    bank, address = begin >> 16, begin & 65535
    assert end >> 16 == bank and end > begin, ("Native presenter symbol order", begin, end)
    offset = bank*0x4000 + address-0x4000 if bank else address
    code = rom.read_bytes()[offset:offset+end-begin]
    commits = [address+i+2 for i in range(len(code)-1) if code[i:i+2] == b"\xe0\x40"]
    assert len(commits) == 2, ("Both LCD presenter paths must be tracked", commits)

    def camera(buffer):
        x = 4*int.from_bytes(gb.memory[buffer, 0xd550:0xd552], "little")-800
        eye = 41+8*int.from_bytes(gb.memory[buffer, 0xd524:0xd526], "little", signed=True)
        return x, eye

    state = {"published": camera(gb.memory[0xc2db])}

    def stage(_):
        # G.pending_buffer, falling back to G.performance_buffer.
        state["staged"] = camera(gb.memory[0xc28a] or gb.memory[0xc289])

    def publish(_):
        state["published"] = state["staged"]

    gb.hook_register(bank, address, stage, None)
    for commit in commits:
        gb.hook_register(bank, commit, publish, None)
    try:
        yield lambda: state["published"]
    finally:
        gb.hook_deregister(bank, address)
        for commit in commits:
            gb.hook_deregister(bank, commit)


def check_stair_corpse(rom, reference):
    """Follow the visible PLAYW0 pixels on every LCD refresh of a real walk."""
    for y, flat in ((-3232, False), (-3232, True), (-3248, False), (-3216, False)):
        with hangar_camera(rom, reference, 405, y, 128) as gb, published_camera(gb, rom) as current_view:
            if flat:
                select_view(gb, 1, 120)
            gb.tick(6, True)
            for button in ("up", "down"):
                gb.button_press(button)
                previous = False
                appearances = visible_refreshes = hidden_checks = landing_checks = 0
                last_view = None
                # Match the lower flight and landing on the full controller route.
                # The displayed frame can trail the live position during movement.
                for _ in range(1050):
                    gb.tick(1, True)
                    x = int.from_bytes(gb.memory[0xc182:0xc184], "little") - 800
                    pixels = gb.screen.ndarray[:112, :, :3]
                    # The corpse is the only object here with this OBJ red.
                    visible = ((pixels[:, :, 0] == 168) & (pixels[:, :, 1] == 64) &
                               (pixels[:, :, 2] == 48)).any()
                    # The flip happens in VBlank after the previous visible
                    # scan. One settled refresh ties LCD pixels to this camera.
                    view_x, eye = current_view()
                    settled = last_view == (view_x, eye)
                    if settled:
                        if 270 <= view_x <= 390 and eye <= 65:
                            assert not visible, ("Corpse leaked through the stair crest", view_x, y, button, flat)
                            hidden_checks += 1
                        if 0 <= view_x <= 135 and eye >= 121:
                            assert visible, ("Corpse missing on the landing", view_x, y, button, flat)
                            landing_checks += 1
                    last_view = (view_x, eye)
                    appearances += int(visible and not previous)
                    visible_refreshes += int(visible)
                    previous = visible
                    # Finish after the LCD shows the far endpoint. The live
                    # player can pass the corpse before that page is displayed.
                    if settled and ((button == "up" and view_x <= -108)
                                    or (button == "down" and view_x >= 555)):
                        break
                else:
                    raise AssertionError(("Stair route did not finish", x, y, button))
                assert appearances == 1 and hidden_checks and landing_checks and not previous, (
                    y, button, flat, appearances, visible_refreshes, hidden_checks, landing_checks)
                gb.button_release(button)
                gb.tick(10, True)
                print(f"Stair corpse at y={y}, {button}, flat={flat}: {visible_refreshes} consecutive refreshes.")


def check_short_riser(rom, reference):
    origin, yaw = (660,-3232), 128
    with hangar_camera(rom,reference,*origin,yaw) as gb:
        pixels = background(gb)
        for col in (9,10):
            hits = reference.intersections(origin,yaw,4*col+1.5)
            spans = [(56+(33-h[4])*(160*112/168)/h[0],56+(33-h[2])*(160*112/168)/h[0])
                     for h in hits if h[6]!=65535 and h[4]>h[2] and name(h[7][3])=="STEP6"]
            top,bottom = next((round(a),round(b)) for a,b in spans if 58<a<60 and 62<b<64)
            assert top//8 == bottom//8
            assert all(pixels[y][col*4+2] == 2 for y in range(top,bottom))
            assert pixels[bottom][col*4+2] == 0, "Short riser covered the tread below it"


def check_landing_return(rom, reference):
    # Start at the armor facing away from the stairs, as when collecting it.
    # A fresh spawn facing the stairs never exercised the old cache boundary.
    for turn_back in (True, False):
        with hangar_camera(rom, reference, -224, -3232, 129) as gb:
            if turn_back:
                gb.button_press("right")
                for _ in range(300):
                    gb.tick(1, False)
                    if gb.memory[0xc197] >= 244 or gb.memory[0xc197] < 8:
                        break
                gb.button_release("right")
                gb.tick(12, False)
                # A held turn can cross the cardinal between displayed
                # views. Finish with single-refresh taps for the exact ray.
                for _ in range(24):
                    heading = gb.memory[0xc197]
                    if not heading: break
                    gb.button("right" if heading > 128 else "left", 1)
                    gb.tick(15, False)
                assert gb.memory[0xc197] == 0
            button = "up" if turn_back else "down"
            floors = []
            gb.button_press(button)
            for _ in range(450):
                gb.tick(1, False)
                zone = gb.memory[0xc1af]
                floor = 8 * struct.unpack("b", bytes([gb.memory[0xc500 + 8*zone]]))[0]
                if not floors or floor != floors[-1]:
                    floors.append(floor)
                x = int.from_bytes(gb.memory[0xc182:0xc184], "little") - 800
                if x >= 365:
                    break
            gb.button_release(button)
            assert x >= 365, (button, x, floors)
            assert floors == [128, 104, 88, 72, 56, 40, 24, 8, -8], floors
    print("Left the armor platform and crossed all seven steps facing both directions.")


def downhill_edge(gb, address, row):
    tile = gb.memory[0,address]
    if gb.memory[1,address] == 64 and (44 <= tile < 52 or 60 <= tile < 68):
        return 8*row + 7 - ((tile-44) & 7)
    return None


def check_stair_lip(rom, reference):
    # Compare the entrance edge on the LCD with its independent WAD projection.
    # From the upper landing the first drop hides the lower steps behind it.
    matched = total = 0
    for x in (-110, -61, 0, 32):
        with hangar_camera(rom, reference, x, -3232, 0) as gb:
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            for col in range(20):
                for depth, _, near, _, far, _, side, *_ in reference.intersections((x,-3232), 0, 4*col+1.5):
                    if side == 65535:
                        break
                    if (near, far) != (104, 88):
                        continue
                    horizon = gb.memory[0xc0ba]
                    y = round(horizon + 41*(160*112/168)/depth)
                    if horizon <= y < 112:
                        total += 1
                        for row in range(14):
                            address = page + 32*row + col
                            edge = downhill_edge(gb, address, row)
                            if edge is not None and abs(edge-y) <= 4:
                                matched += 1
                                break
                    break
    assert total >= 16 and matched >= total*.75, (matched, total)
    print(f"Descending approach: {matched}/{total} entrance-edge samples within four LCD pixels.")


def check_descending_treads(rom, reference):
    # Three different map heights must produce three distinct, exposed screen
    # edges during the descent. The pistol can obscure the center columns.
    origin, yaw = (176, -3232), 0
    floor = reference.intersections(origin, yaw, 39.5)[0][2]
    with hangar_camera(rom, reference, *origin, yaw) as gb:
        gb.tick(2, True)
        lcd = np.asarray(gb.screen.image)
        page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
        exposed = {40:set(), 24:set(), 8:set()}
        for col in range(20):
            for depth, _, near, _, far, _, back, _, _, north_south in reference.intersections(origin, yaw, 4*col+1.5):
                if back == 65535:
                    break
                if not north_south or near not in exposed or near-far != 16:
                    continue
                expected = round(gb.memory[0xc0ba] + (floor+41-near)*(160*112/168)/depth)
                for y in range(max(0,expected-3), min(112,expected+4)):
                    address = page + 32*(y//8) + col
                    edge = lcd[y,8*col+4,:3].astype(int)
                    shadow = lcd[y-1,8*col+4,:3].astype(int)
                    if downhill_edge(gb,address,y//8) == y and (edge-shadow).mean() >= 18:
                        exposed[near].add(y)
        assert all(exposed.values()), exposed
        assert min(exposed[40]) > max(exposed[24]) and min(exposed[24]) > max(exposed[8]), exposed
        # Flatten the live map under the same camera. The horizon must settle,
        # and the original tread edges must disappear even though the existing
        # sector IDs, materials, room, camera position and heading all match.
        for sector in range(len(reference.sectors)):
            gb.memory[0xc500 + 8*sector] = floor//8
        gb.memory[0xc1a6] = 1
        # Terrain pitch advances by simulation ticks. A nearby, now floating
        # actor can increase the LCD refreshes needed for those ticks.
        for _ in range(360):
            gb.tick(1, True)
            if gb.memory[0xc0ba] == 56 and not gb.memory[0xc1a6]:
                break
        gb.tick(12, True)
        assert gb.memory[0xc0ba] == 56
        page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
        assert not any(downhill_edge(gb,page+32*y+x,y) is not None
                       for y in range(7,14) for x in range(5,15))
        print("Three descending edges track actual floor heights and disappear on level ground.")


def check_refinery_steps(rom):
    # This west-facing flight has eight rises and every tread uses the same
    # native floor material. Change only the player start of the emulator ROM.
    from benchmark_fps import tap

    signature = struct.pack("<HHB", 1856, 3040, 192)
    data = rom.read_bytes()
    assert data.count(signature) == 1
    bank, offset = divmod(data.index(signature), 0x4000)
    for yaw in (128, 0):
        gb = PyBoy(str(rom), window="null", sound_emulated=False)
        try:
            gb.set_emulation_speed(0)
            gb.memory[bank,0x4000+offset:0x4005+offset] = struct.pack("<HHB",1416,1704,yaw)
            gb.tick(175,False)
            for button in ("select","right","right","a"):
                tap(gb,button)
            assert gb.memory[0xc196] == 2
            if yaw == 0:
                assert gb.memory[0xc0ba] == 56
                continue
            assert gb.memory[0xc0ba] == 56
            select_view(gb, 0)
            assert gb.memory[0xc0ba] < 56
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            edges = {edge for y in range(14) for x in range(20)
                     if (edge := downhill_edge(gb,page+32*y+x,y)) is not None}
            assert len(edges) >= 3, edges
        finally:
            gb.stop(save=False)
    print("Toxin Refinery's same-material flight keeps its level flat-view camera and its assisted textured descent.")


def check_distant_door(rom, reference):
    with hangar_camera(rom, reference, 2978, -3111, 61) as gb:
        def facing_panel():
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            return [gb.memory[1, page + row*32 + 10] & 15 for row in (5, 6, 7)]

        assert facing_panel() == [1, 1, 1], "The closed bulkhead should hide the lit wall behind it"
        # Hold the same camera and advance the original door sector to its
        # open height. The coarse ray must now reach the lit wall beyond.
        door = 0xc500 + 8*76
        gb.memory[door+1] = 5
        gb.memory[door+3] &= 254
        gb.memory[0xc1a6] = 1
        # Wait for the visible page swap at the same heading. Two short
        # steering pulses can be sampled on different simulation ticks.
        for _ in range(60):
            gb.tick(1, False)
            if facing_panel() == [0, 0, 0]:
                break
        assert gb.memory[0xc197] == 61 and facing_panel() == [0, 0, 0]
        print("The distant bulkhead occluded the exit room only while closed.")


def check_split_jamb(rom, reference):
    origin, yaw = (2997, -4065), 66
    with hangar_camera(rom, reference, *origin, yaw) as gb:
        # The imp beyond the barrels now legitimately covers the lower jamb.
        # Isolate the geometry being compared with the two IWAD linedefs.
        count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
        for i in range(count):
            kind = 0xd004 + 6*i
            if gb.memory[4, kind] < 6:
                gb.memory[4, kind] = 255
        gb.memory[0xc1a6] = 1
        gb.tick(90, True)
        page = 0x9c00 if gb.memory[0xff40]&8 else 0x9800
        depths = struct.unpack("<HH", bytes(gb.memory[0xc1b8+8*4:0xc1bc+8*4]))
        for screen_x, material, measured in zip((66,70), ("STARTAN1","EXITDOOR"), depths):
            hits = reference.intersections(origin,yaw,(screen_x-.5)/2)
            hit = next(hit for hit in hits if hit[6]==65535 or hit[5]<=hit[4])
            visible_material = name(hit[7][4] if hit[6]==65535 else hit[7][2])
            assert visible_material==material and abs(measured-hit[0])<24
        assert depths[0]<depths[1]
        # The two samples share a hardware cell. Inspect both halves of
        # the published pixels and their bronze leaf palette.
        shades = np.asarray(background(gb))[48:64,32:36]
        assert all(gb.memory[1,page+row*32+8]&15==9 for row in (6,7))
        assert shades[:,:2].mean() > shades[:,2:].mean()+.5
        print("Resolved the exit door and its nearer jamb inside one eight-pixel column.")


def check_pool(rom, reference):
    for wx, wy, yaw in ((2984, -3150, 57), (3007, -3414, 63)):
        with hangar_camera(rom, reference, wx, wy, yaw) as gb:
            # Measure the floor itself. A restored corpse or monster can cover
            # a correct dry tile through the software sprite compositor.
            for i in range(int.from_bytes(gb.memory[0xc102:0xc104],"little")):
                gb.memory[4,0xd004+6*i] = 255
            gb.memory[0xc1a6] = 2
            gb.tick(80,True)
            page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
            indices = background(gb)
            scored = {9: [], 14: []}
            for col in range(20):
                rays = [reference.intersections((wx, wy), yaw, col*4 + 1.5 + dx) for dx in (-.75, .75)]
                for row in range(8, 14):
                    # Exclude tile centers where small changes in sampling
                    # can cross a wall edge or a floor-material boundary.
                    materials = {floor_at(reference, hits, row*8 + 3.5 + dy)
                                 for hits in rays for dy in (-1.5, 1.5)}
                    if len(materials) != 1:
                        continue
                    material = materials.pop()
                    expected = {"FLOOR5_2": 9, "NUKAGE3": 14}.get(material)
                    if expected is not None:
                        tile_addr = page + row*32 + col
                        shown = gb.memory[1, tile_addr] & 15
                        # The partial waterline uses both surface colors inside
                        # a single tile. Read its displayed center texel.
                        if shown == 14:
                            if indices[row*8 + 4][col*4 + 2] == 3:
                                shown = 9
                        scored[expected].append(expected == shown)
            for expected, hits in scored.items():
                assert len(hits) >= 10 and sum(hits)/len(hits) >= .88, (wx, wy, expected, hits)
            print(f"Walkway and pool at ({wx}, {wy}): " +
                  ", ".join(f"{sum(h)}/{len(h)}" for h in scored.values()))


def check_exit_switch(rom):
    """Exercise the actual off/on tilemap at fixed Hangar camera positions."""
    bank, offset = hangar_spawn_address(rom)
    for label, x, y, yaw in (("far",3040,-4768,128), ("oblique",2978,-4696,84),
                             ("near",2952,-4768,128), ("away",2952,-4768,0)):
        gb = PyBoy(str(rom), window="null", sound_emulated=False)
        try:
            gb.memory[bank,0x4000+offset:0x4005+offset] = struct.pack("<HHB",x+800,-2000-y,yaw)
            gb.set_emulation_speed(0)
            gb.tick(175,False)
            gb.button("start",8)
            gb.tick(160,True)
            def panel_mask():
                page = 0x9c00 if gb.memory[0xff40]&8 else 0x9800
                tiles = np.array(gb.memory[0,page:page+448]).reshape(14,32)[:,:20]
                attrs = np.array(gb.memory[1,page:page+448]).reshape(14,32)[:,:20]
                cells = ((tiles>=224)|((tiles>=96)&(tiles<=118))) & ((attrs&8)!=0)
                return cells.repeat(8,axis=0).repeat(8,axis=1)
            mask = panel_mask()
            if label == "away":
                assert not mask.any(), "Switch appeared on the wall behind the player"
                continue
            frame = gb.screen.ndarray[:112,:,:3].astype(int)
            r,g,b = frame.transpose(2,0,1)
            red = mask & (r>2*g) & (r>95)
            green = mask & (g>1.25*r) & (g>1.35*b)
            steel = mask & (np.ptp(frame,axis=2)<22) & (g>55)
            assert red.any() and green.any() and steel.any(), label
            assert np.where(red)[0].mean() < np.where(green)[0].mean(), label
            if label == "near":
                # Use the projected lens interiors as visible on the LCD.
                # The original upper red lens dims and lower green lens lights.
                before_red = r[red].mean()
                before_green = g[green].mean()
                gb.button("b",4)
                on_refreshes = 0
                for _ in range(100):
                    gb.tick(1,True)
                    if gb.memory[0xc1a4] != 1:
                        break
                    rgb = gb.screen.ndarray[:112,:,:3]
                    on_refreshes += (rgb[:,:,0][red].mean() < before_red-20 and
                                     rgb[:,:,1][green].mean() > before_green+5)
                assert on_refreshes>=2 and gb.memory[0xc1a4]==5, on_refreshes
                print(f"Both exit-switch lamps changed on screen for {on_refreshes} refreshes before intermission.")
        finally:
            gb.stop(save=False)


def floor_at(reference, hits, y):
    eye = hits[0][2] + 41
    for depth, _, floor, _, next_floor, next_ceil, far, side, _, _ in hits:
        z = eye - (y - 56)*depth/(160 * 112 / 168)
        if z < floor:
            return name(reference.sectors[side[-1]][2])
        if far == 65535 or z > next_ceil or z < next_floor:
            break
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", required=True, type=Path)
    args = parser.parse_args()
    emulator = PyBoy(str(args.rom), window="null", sound_emulated=False)
    try:
        reference = Reference(Wad(args.wad))
        check(emulator, reference)
    finally:
        emulator.stop(save=False)
    check_hangar_planes(args.rom, reference)
    check_recess_sightlines(args.rom, reference)
    check_imp_platform(args.rom, reference)
    check_flat_computer_room(args.rom, reference)
    check_front_ledge(args.rom, reference)
    check_stairwell(args.rom, reference)
    check_short_riser(args.rom, reference)
    check_stair_motion(args.rom, reference)
    check_stair_corpse(args.rom, reference)
    check_landing_return(args.rom, reference)
    check_stair_lip(args.rom, reference)
    check_descending_treads(args.rom, reference)
    check_refinery_steps(args.rom)
    check_distant_door(args.rom, reference)
    check_split_jamb(args.rom, reference)
    check_pool(args.rom, reference)
    check_exit_switch(args.rom)
