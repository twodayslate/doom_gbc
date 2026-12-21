"""Check sprite visibility against the native OAM, VRAM, and the displayed wall depths."""
import argparse
import io
import math
import re
import struct
from pathlib import Path

import numpy as np
from pyboy import PyBoy
from test_cartridge import ROOT, MODE, SpriteFrames, position, sprite_slot, tap
from test_walls import Reference, Wad, hangar_camera, select_view


def world_pixels(gb):
    """Decode the opaque pixels of each world sprite in LCD coordinates."""
    result = {}
    for y, x, tile, attr in struct.iter_unpack("4B", bytes(gb.memory[0xfe00:0xfea0])):
        bank = (attr >> 3) & 1
        if not y or (not bank and tile < 88):
            continue
        slot, _ = sprite_slot(bank, tile)
        data = gb.memory[bank, 0x8000+16*tile:0x8020+16*tile]
        for row in range(16):
            ink = data[2*row] | data[2*row+1]
            for col in range(8):
                px, py = x-8+col, y-16+row
                if 0 <= px < 160 and 0 <= py < 144 and ink & (128 >> col):
                    result.setdefault(slot, set()).add((px, py))
    return result


def place_actors(gb, actors):
    # Controlled fixtures in the emulator's copy of Hangar. Use the real
    # detector, projection, sprite allocator and hardware compositor.
    x, y = position(gb)
    for i, (dx, dy, kind, health) in enumerate(actors):
        gb.memory[4, 0xd000+6*i:0xd006+6*i] = struct.pack("<HHBB", x+dx, y+dy, kind, health)
    if actors:
        gb.memory[4, 0xd900:0xd900+2*len(actors)] = struct.pack("<"+"H"*len(actors), *range(len(actors)))
    gb.memory[0xc271:0xc273] = struct.pack("<H", len(actors))
    gb.memory[0xccf0:0xccf2] = [255,255]  # A relocated Thing invalidates cached contacts.


def set_thinker(gb, actor, *, target=65535, state=0, delay=200, step=0, heading=0):
    """Give a staged Thing its own thinker and start it at a known point in the cycle."""
    idx = gb.memory[1, 0xd280+actor]
    if idx == 255:
        idx = gb.memory[0xcd38]
        gb.memory[0xcd38] = idx+1
        gb.memory[1, 0xd280+actor] = idx
    gb.memory[1, 0xd680+3*idx:0xd683+3*idx] = struct.pack("<HB", target, 0)
    gb.memory[1, 0xda80+3*idx:0xda83+3*idx] = [state, delay, 0]
    gb.memory[1, 0xde80+3*idx:0xde83+3*idx] = [heading, 0, step]


def set_actors(gb, actors):
    place_actors(gb, actors)
    gb.tick(180, True)


def check_soldier_tiles(gb):
    """Compare the native OBJ and background paths at every tile alignment."""
    gb.tick(100, True)
    initial = io.BytesIO()
    gb.save_state(initial)
    count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
    for i in range(count):
        gb.memory[4, 0xd004 + 6*i] = 255
    cleared = io.BytesIO()
    gb.save_state(cleared)

    def scene(actors, crowded=False, clock=1):
        cleared.seek(0)
        gb.load_state(cleared)
        place_actors(gb, actors)
        if actors:
            set_thinker(gb, 0, step=0 if clock == 1 else 2)
        gb.memory[0xc1a6] = 1  # Request the world page for this camera.
        if crowded:
            # Reserve all ten OBJ positions on each scanline in the cached
            # idle gun budget. The same soldier must now go through the native
            # background compositor, with no other visible art to obscure him.
            lines = 0xd700 if gb.memory[0xc282] == 0 else 0xda00
            lo, hi = (0, 128) if crowded is True else crowded
            gb.memory[5, lines+lo:lines+hi] = [10] * (hi - lo)
            gb.memory[5, lines+129] = 10
        for _ in range(115):
            gb.tick(1, True)
        return gb.screen.ndarray[:112, :, :3].copy()

    empty = scene([])
    for kind in (0, 1):
        for clock in (1, 5):
            alignments = set()
            for dx in range(20, 50):
                actor = [(dx, -128, kind, 80)]
                solo = scene(actor, clock=clock)
                pixels = world_pixels(gb)[1]
                mask = np.zeros(empty.shape[:2], dtype=bool)
                for x, y in pixels:
                    mask[y, x] = True
                crowded = scene(actor, crowded=True, clock=clock)
                assert gb.memory[5, 0xd6ff] == 1 and not world_pixels(gb)
                center, _, width = struct.unpack("<hhH", bytes(gb.memory[3, 0xa003:0xa009]))
                alignments.add((center - width // 2) % 8)
                # The CGB shares one palette over a mixed 8x8 tile. A fully
                # transparent tile must display its original pixels exactly.
                occupied = mask.reshape(14, 8, 20, 8).any(axis=(1, 3))
                outside = ~occupied.repeat(8, axis=0).repeat(8, axis=1)
                assert np.array_equal(crowded[outside], empty[outside]), (kind, clock, dx)
                # Even inside a shared tile, identical source shades must map
                # to identical LCD colors. Check the soldier and the empty
                # space between his limbs independently, above the gun.
                for ty, tx in zip(*np.where(occupied)):
                    region = np.s_[ty*8:min(ty*8+8, 78), tx*8:tx*8+8]
                    for layer in (mask[region], ~mask[region]):
                        colors = solo[region][layer]
                        actual = crowded[region][layer]
                        if len(colors):
                            pairs = np.column_stack((colors, actual))
                            assert len(np.unique(colors, axis=0)) == len(np.unique(pairs, axis=0)), (
                                "Damaged pixels in a mixed tile", kind, clock, dx, tx, ty)
                matches = np.all(crowded[mask] == solo[mask], axis=1)
                assert matches.mean() >= .60, ("Soldier lost its shading", kind, clock, dx, matches.mean())
                if len(alignments) == 8:
                    break
            assert len(alignments) == 8, (kind, clock, alignments)
    # Saturate only the scanline passing through the head. Lower strips
    # must stay in OAM and rejected strips must still appear on the LCD.
    soldier = [(24, -128, 0, 80)]
    solo = scene(soldier)
    full = world_pixels(gb)[1]
    line = min(y for x, y in full) + 2
    mixed = scene(soldier, crowded=(line, line + 1))
    hardware = world_pixels(gb)[1]
    assert hardware < full and hardware, "A saturated line evicted the entire soldier"
    assert gb.memory[5, 0xd6ff] == 1, "Missing software strips"
    assert all(np.array_equal(mixed[y, x], solo[y, x]) for x, y in hardware)
    missing = full - hardware
    assert sum(np.any(mixed[y, x] != empty[y, x]) for x, y in missing) >= len(missing) * .7
    initial.seek(0)
    gb.load_state(initial)
    print("Rifleman and shotgunner retained their silhouettes across both walk poses and all eight tile alignments.")


def check_rocket_art(gb, wad):
    from cartridge_art import metasprite

    patch = wad.patch("MISLA5")
    for size, band in enumerate((12, 22, 36, 48)):
        index = (30 + 31) * 4 + size
        pointer = 0xd280 + 3 * index
        bank, address = struct.unpack("<BH", bytes(gb.memory[5, pointer:pointer + 3]))
        expected = metasprite(patch, round(band * patch.height / 24), 40)
        assert bytes(gb.memory[bank, address:address + len(expected)]) == expected, (
            "Player rocket rear view", size)


def check_visibility(gb, wad):
    tap(gb, "start")
    check_soldier_tiles(gb)
    initial = io.BytesIO()
    gb.save_state(initial)

    def scene(actors):
        initial.seek(0)
        gb.load_state(initial)
        set_actors(gb, actors)
        return world_pixels(gb)

    def visible(actors):
        scene(actors)
        return gb.screen.ndarray[:112, :, :3].copy()

    empty = visible([])
    # This near barrel previously required a whole software billboard. Its
    # visible strips fit into OAM even with the pistol occupying the foreground.
    close_barrel = scene([(0, -44, 20, 0)])
    assert len(set().union(*close_barrel.values())) > 950, "Close barrel failed to use hardware"
    assert gb.memory[5, 0xd6ff] == 0, "Unnecessary software copy of the near barrel"
    left_barrel, right_barrel = (-20, -44, 20, 0), (20, -44, 20, 0)
    both_visible = np.any(visible([left_barrel, right_barrel]) != empty, axis=2)
    for actor in (left_barrel, right_barrel):
        single = np.any(visible([actor]) != empty, axis=2)
        assert single.any() and both_visible[single].all(), "Lost part of a second close barrel"

    for kind in (20, 10, 13, 0, 27):
        for side in (-1, 1):
            rendered = visible([(side*98, -96, kind, 0)])
            ys, xs = np.where(np.any(rendered != empty, axis=2))
            assert len(xs), ("Early screen-edge disappearance", kind, side)
            patch = {20:"BAR1A0",10:"BKEYA0",13:"SHOTA0",0:"POSSL0",27:"ELECA0"}[kind]
            width, _, offset, _ = struct.unpack_from("<4h",wad.data[patch])
            center = 80+side*98*80/96
            # The actual patch origin can be far to one side of its center.
            # A four-pixel tolerance includes DMA tile palette spill.
            left = center-offset*80/96-4
            right = center+(width-offset)*80/96+4
            assert min(xs)>=max(0,int(left)) and max(xs)<=min(159,int(right)), (kind,side,(left,right),(min(xs),max(xs)))

    # Verify the actual LCD across both rendering layers. In these fixtures
    # the three projected silhouettes are disjoint, so composing the three
    # single-object images gives an independent pixel-for-pixel reference.
    pillars = [(-44,-92,27,0), (44,-94,27,0)]
    barrel = (-6,-96,20,0)
    reference = empty.copy()
    for actor in [*pillars, barrel]:
        solo = visible([actor])
        mask = np.any(solo != empty, axis=2)
        assert np.count_nonzero(mask) > 100
        assert not np.any(reference[mask] != empty[mask]), actor
        reference[mask] = solo[mask]
    assert np.array_equal(visible([*pillars, barrel]), reference), "Crowding changed sprite scale or detail"

    # BAR1A0 is 23 x 32 world units. Perspective is 80 horizontal LCD
    # pixels and 107 vertical pixels at one unit of camera-space distance.
    reference = Reference(wad)
    _, patch_height, _, patch_top = struct.unpack_from("<4h", wad.data["BAR1A0"])
    for z in (96, 128, 192, 256):
        # An isolated clipped barrel may occupy a compact OBJ cache slot.
        # Its projected silhouette is independent of the allocator's slot ID.
        pixels = set().union(*scene([(22, -z, 20, 0)]).values())
        xs, ys = zip(*pixels)
        assert abs((max(xs)-min(xs)+1) - 23*80/z) <= 1.5, z
        # The last position is inside the blue recess. Reconstruct its
        # elevation and the foreground sill directly from the IWAD lines.
        hits = reference.intersections(reference.start, 192, (80+22*80/z)/2)
        front = [h for h in hits if h[0] <= z + 1e-6]
        floor = front[-1][4] if front else 0
        # Points on a sector boundary inherit the front or back sector
        # according to their original BSP subsector.
        if front and abs(front[-1][0]-z) < 1e-6:
            floor = struct.unpack("b", bytes([gb.memory[0xc210]]))[0] * 8
            assert floor in (front[-1][2], front[-1][4])
        top = 56 + (41-floor-patch_top)*107/z
        bottom = top + patch_height*107/z
        for depth, _, near_floor, _, far_floor, *_ in front:
            if near_floor > far_floor and floor < near_floor:
                bottom = min(bottom, 56 + (41-near_floor)*107/depth)
        if z < 256:
            assert abs(max(ys)-min(ys)+1 - patch_height*107/z) <= 2, z
        else:
            assert abs(max(ys)+1-bottom) <= 2, (z, bottom, max(ys)+1)
        if z == 256:
            assert bottom-top < patch_height*107/z-1, "The sill should conceal the barrel base"

    # Move a barrel behind the left face of the opening piers, one projected
    # pixel at a time. Compare the visible silhouette to the SAME converted
    # pose in a clear lane, translated by its actual camera projection.
    clear = set().union(*scene([(-224, -256, 20, 0)]).values())
    origin = int.from_bytes(gb.memory[0xc20c:0xc20e], "little", signed=True)
    depth = struct.unpack("<40H", bytes(gb.memory[0xc1b8:0xc208]))
    covered = partial = 0
    for dx in range(-212, -140, 3):
        groups = scene([(dx, -256, 20, 0)])
        cx = int.from_bytes(gb.memory[0xc20c:0xc20e], "little", signed=True)
        full = {(x+cx-origin, y) for x, y in clear}
        want = {(x,y) for x,y in full if depth[x//4] >= 254}
        actual = set().union(*groups.values())
        assert actual == want, ("Pier failed to clip barrel", dx, cx)
        partial += 0 < len(want) < len(full)
        covered += not want
    assert partial >= 5 and covered >= 2, (partial, covered)

    # Six closer objects are completely behind the pier. A visible object
    # beyond them must still use an available hardware slot.
    hidden = [(-154,-256,20,0)] * 6
    assert scene(hidden + [(0,-268,13,0)]), "Hidden objects displaced an unobstructed pickup"
    scene(hidden + [(0,-268,20,1)])  # One hit point isolates targeting from barrel durability.
    gb.button("a", 8)
    gb.tick(40, False)
    assert gb.memory[4, 0xd000 + 6*6 + 4] == 255, "The visible seventh barrel could not be hit"

    for kind, address, full in ((6,0xc19d,200),(7,0xc19e,50),(8,0xc19b,100),(9,0xc19c,100)):
        initial.seek(0)
        gb.load_state(initial)
        gb.memory[address] = full
        set_actors(gb, [(0,-22,kind,0)])
        assert gb.memory[4,0xd004] == kind, ("Unusable pickup disappeared", kind)
        gb.memory[address] = full-1
        gb.button("up",8)
        gb.tick(30, False)
        assert gb.memory[4,0xd004] == 255 and gb.memory[address] == full

    scene([])  # A rocket without an autoaim target travels level.
    gb.memory[0xc198] = 4
    gb.memory[0xc19f] = 1
    gb.button("a", 8)
    observed = set()
    for _ in range(125):
        gb.tick(1, True)
        if not gb.memory[0xc23e]:
            continue
        _, z, _, kind, _, height = struct.unpack("<HHhBBb", bytes(gb.memory[0xc208:0xc211]))
        if kind == 31 and 25 <= z <= 320:
            assert height == 3, ("Projectile followed the local floor", z, height)
            if gb.memory[0xc250] == 31:
                pixels = world_pixels(gb).get(1, set())
                if pixels:
                    assert max(y for x,y in pixels) < 112
                    observed.add(z)
    assert observed and min(observed) <= 96 < max(observed), observed
    print(f"Both screen edges, crowded OAM, {partial} partial pier silhouettes, fully hidden sprites, pickups and launch height passed.")


def check_episode(rom, wad, reference=None):
    if reference is None:
        reference = SpriteFrames(wad)
    native = PyBoy(str(rom), window="null", sound_emulated=False)
    try:
        native.set_emulation_speed(0)
        native.tick(180,False)
        title = io.BytesIO()
        native.save_state(title)
        tap(native, "start")
        native.memory[0xc199] = 63
        native.memory[0xc19d:0xc1a0] = [200,50,50]
        for _ in range(6):
            tap(native, "select", 100)
            weapon = native.memory[0xc198]
            idle = {f"gun_{weapon}_0"}
            if weapon == 5:
                idle.add("gun_5_3")
            # Wait for the raised weapon to reach the LCD. A fixed wait
            # can end between its first ready state and the next OAM DMA.
            for _ in range(140):
                gunposes = set(reference.check(native)[0])
                if gunposes & idle:
                    break
                native.tick(1,False)
            else:
                raise AssertionError(("Weapon never reached idle",weapon,gunposes))
            native.button_press("a")
            for frame in range(48):
                native.tick(1,False)
                names, _ = reference.check(native)
                gunposes.update(names)
            native.button_release("a")
            native.tick(20, False)
            gunposes.update(reference.check(native)[0])
            if weapon == 5:  # The original saw alternates two idle and two attack frames.
                assert gunposes & {"gun_5_0", "gun_5_3"} and {"gun_5_1", "gun_5_2"} <= gunposes
            else:
                assert {f"gun_{weapon}_0", f"gun_{weapon}_1"} <= gunposes, (weapon,gunposes)
        print("All six weapons retained their idle and firing artwork.")
        title.seek(0)
        native.load_state(title)
        tap(native, "select")
        menu = io.BytesIO()
        native.save_state(menu)
        for mission in range(9):
            menu.seek(0)
            native.load_state(menu)
            for _ in range(mission):
                tap(native, "right")
            tap(native, "a", 165)
            assert native.memory[MODE] == 1 and native.memory[0xc196] == mission, (
                mission, native.memory[MODE], native.memory[0xc196])
            count = peak = 0
            # Include every LCD refresh, even when the background is stationary.
            for buttons, duration in ((("a","up"),70), (("right","a"),115),
                                      (("left",),155), (("down","a"),90), ((),30)):
                for button in buttons:
                    native.button_press(button)
                for _ in range(duration):
                    native.tick(1,False)
                    if native.memory[MODE] != 1:
                        break
                    _, load = reference.check(native)
                    peak = max(peak, load)
                    count += 1
                for button in buttons:
                    native.button_release(button)
            assert count > 100, (mission, count)
            print(f"E1M{mission+1}: {count} gameplay refreshes, peak {peak} sprites per scanline.", flush=True)
    finally:
        native.stop(save=False)


def check_computer_room_soldiers(rom, reference):
    """Track each rifleman on the displayed LCD at their map positions while the camera turns."""
    for flat in (False, True):
        for turning in (False, True):
            with hangar_camera(rom, reference, 2089, -2426, 0) as gb:
                px, py = position(gb)
                actors = []
                count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
                for i in range(count):
                    address = 0xd000 + 6*i
                    x, y, kind, hp = struct.unpack("<HHBB", bytes(gb.memory[4, address:address+6]))
                    if kind == 0 and hp and 0 < x-px < 240 and abs(y-py) < 100:
                        actors.append(address)
                assert len(actors) == 2
                positions = [bytes(gb.memory[4,a:a+4]) for a in actors]
                for a in actors:
                    set_thinker(gb, (a-0xd000)//6)
                if flat:
                    select_view(gb, 1, 100)
                assert bool(gb.memory[0xc2ff]) == flat
                # Hold the two real spawns through the render comparison. AI
                # pursuit can carry a soldier out of the camera entirely.
                for frame in range(360):
                    for a, xy in zip(actors, positions):
                        gb.memory[4,a:a+4] = xy
                        if frame % 40 == 0:
                            set_thinker(gb, (a-0xd000)//6, step=(frame//40 % 2)*2)
                    if turning and frame in (40, 115, 190, 265):
                        gb.button("right" if frame in (40, 265) else "left", 4)
                    gb.tick(1, True)
                    angle = gb.memory[0xc197] * math.tau / 256
                    cs, sn = math.cos(angle), math.sin(angle)
                    coords = [struct.unpack("<HH", bytes(gb.memory[4, a:a+4])) for a in actors]
                    assert max(abs(a-b) for a, b in zip(*coords)) >= 40, "Riflemen walked into each other"
                    centers = sorted(round(80 + 80*((y-py)*cs - (x-px)*sn) / ((x-px)*cs + (y-py)*sn))
                                     for x, y in coords)
                    # The blue cabinets and carpet have no skin highlights.
                    # Inspect disjoint regions above the pistol, including LCD
                    # refreshes between game updates and across walk/attack poses.
                    rgb = gb.screen.ndarray[10:78, :, :3].astype(int)
                    red, green, blue = rgb.transpose(2, 0, 1)
                    skin = (red > 180) & (green > 95) & (green < 210) & (blue < 170) & (red-blue > 65)
                    left, right = centers
                    middle = (left+right)//2
                    regions = (skin[:, max(0,left-10):min(left+6, middle)], skin[:, max(right-10, middle+1):right+6])
                    assert all(region.sum() >= 5 for region in regions), (flat, turning, frame, centers)
    print("Both Hangar riflemen visible on all 1,440 LCD refreshes, standing and turning, textures on and off.")


def check_overflow_attack(rom, wad, symbols):
    address = int(re.search(r"DEF _restore_sprite_batch (0x[0-9a-fA-F]+)", symbols.read_text())[1], 16)
    ref = Reference(Wad(wad))
    with hangar_camera(rom, ref, *ref.start, 192) as gb:
        gb.tick(36, False)
        # Six nearer items place the firing rifleman in the overflow batch.
        place_actors(gb, [(10, -176, 0, 100)] + [(12*i-30, -82-9*i, 6, 0) for i in range(6)])
        set_thinker(gb, 0, target=65534, state=2, delay=14)
        poses = []
        # Original monster shots spread and can miss. Observe the soldier's
        # own attack cue, which is emitted on every real discharge.
        fired = False

        def sample(_):
            for i in range(gb.memory[0xc23e]):
                start = 0xc208+9*i
                actor, _, _, kind, pose, _ = struct.unpack("<HHhBBb", bytes(gb.memory[start:start+9]))
                if actor == 0 and kind == 0:
                    poses.append((pose, fired))

        gb.hook_register(address >> 16, address & 65535, sample, None)
        for _ in range(240):
            gb.tick(1, True)
            slots = (0xcd00, 0xcd08, *range(0xce10,0xce40,8))
            fired |= any(gb.memory[a] and gb.memory[a+5] == 1 and
                         bytes(gb.memory[0xce40+2*i:0xce42+2*i]) == bytes(2)
                         for i,a in enumerate(slots))
            if fired and not any(shot for _,shot in poses):
                gb.button("right", 2)
            if any(p == 2 and shot for p,shot in poses):
                break
        assert (2, False) in poses and (2, True) in poses, poses
    print("The seventh actor kept its firing pose throughout its attack while turning.")


def check_zigzag_monsters(rom, reference):
    # Both enemies chase the player from their real map spawns. Compare
    # occupied positions to the original polygons, independent of the GBC grid.
    def inside(x, y, sector):
        crossings = 0
        for a, b, _, _, _, right, left in reference.lines:
            near = reference.sides[right][-1]
            far = reference.sides[left][-1] if left != 65535 else None
            if (near == sector) == (far == sector):
                continue
            ax, ay = reference.vertices[a]
            bx, by = reference.vertices[b]
            if (ay > y) != (by > y) and x < ax + (y-ay)*(bx-ax)/(by-ay):
                crossings += 1
        return crossings % 2

    origin_x, origin_y = reference.start[0]-1856, reference.start[1]+1616
    with hangar_camera(rom, reference, 3024, -3278, 32) as gb:
        paths = [set(), set()]
        for frame in range(1200):
            gb.memory[0xc19b] = 100
            gb.tick(1, False)
            for path, index, sector in zip(paths, (2, 4), (59, 60)):
                addr = 0xd000 + index*6
                x, y = struct.unpack("<HH", bytes(gb.memory[4, addr:addr+4]))
                pos = origin_x+x, origin_y-y
                if pos in path:
                    continue
                assert inside(*pos, sector), ("Enemy left its original platform", index, frame, pos)
                path.add(pos)
        assert all(len(path) >= 4 for path in paths), ("Enemy stopped pursuing", [len(p) for p in paths])

    # The unflagged side of the same pool has a legal 24-unit drop.
    # Put one live rifleman on the dry side and let him pursue across it.
    with hangar_camera(rom, reference, 3213, -3512, 96) as gb:
        px, py = position(gb)
        place_actors(gb, [(3154-origin_x-px, origin_y+3600-py, 0, 20)])
        set_thinker(gb, 0, target=65534, state=1, delay=1)
        for _ in range(900):
            gb.tick(1, False)
            x, y = struct.unpack("<HH", bytes(gb.memory[4, 0xd000:0xd004]))
            if inside(origin_x+x, origin_y-y, 57):
                break
        else:
            raise AssertionError("A legal 24-unit descent into the pool was blocked")
    print("Hangar imp and rifleman kept their ledge and walkway for 1,200 refreshes. "
          "A rifleman crossed the unflagged 24-unit drop.")


def check_hangar_landmarks(rom, wad):
    reference = Reference(Wad(wad))
    check_computer_room_soldiers(rom, reference)
    check_zigzag_monsters(rom, reference)
    with hangar_camera(rom, reference, 414, -3232, 128) as gb:
        gb.tick(100, True)
        complete = gb.screen.ndarray[:112, :, :3].copy()
        # Remove only the two map decorations and retain the same camera,
        # gun and other things. Each should contribute a tall visible edge.
        count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
        for i in range(count):
            if gb.memory[4, 0xd004+6*i] == 27:
                gb.memory[4, 0xd004+6*i] = 255
        gb.tick(180, True)
        changed = np.any(complete != gb.screen.ndarray[:112, :, :3], axis=2)
        for half in (changed[:, :80], changed[:, 80:]):
            assert np.count_nonzero(half) > 80 and np.any(half, axis=1).sum() > 20
    with hangar_camera(rom, reference, *reference.start, 64) as gb:
        gb.memory[0xc271:0xc273] = [0, 0]
        gb.memory[0xc198] = 4
        gb.memory[0xc19f] = 1
        start_y = position(gb)[1]
        wall_depth = int.from_bytes(gb.memory[0xc1b8+40:0xc1ba+40], "little")
        gb.button("a", 8)
        for _ in range(75):
            gb.tick(1, True)
            _, y, kind, life = struct.unpack("<HHBB", bytes(gb.memory[4,0xdde0:0xdde6]))
            if kind == 32 and life and gb.memory[0xc250] == 32 and world_pixels(gb).get(1):
                assert 0 < y - start_y < wall_depth, ("Impact entered the wall", y, wall_depth)
                break
        else:
            raise AssertionError("Rocket impact never became visible on the Hangar wall")
    print("Both Hangar stair pillars and the near face of the rocket impact passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--symbols", type=Path, help="Matching native symbols for the overflow attack probe")
    args = parser.parse_args()
    gb = PyBoy(str(args.rom), window="null", sound_emulated=False)
    try:
        gb.set_emulation_speed(0)
        gb.tick(180,False)
        check_visibility(gb, Wad(args.wad))
        check_rocket_art(gb, Wad(args.wad))
    finally:
        gb.stop(save=False)
    check_hangar_landmarks(args.rom, args.wad)
    if args.symbols:
        check_overflow_attack(args.rom, args.wad, args.symbols)
    check_episode(args.rom, args.wad)
