"""Audit native map data and render all three view modes throughout Episode One."""

import argparse
import io
import math
import struct
from collections import Counter, deque
from itertools import zip_longest
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from benchmark_fps import REFRESH_HZ
from benchmark_turn import sweep
from PIL import Image
from pyboy import PyBoy
from test_cartridge import position, tap
from test_walls import ROOT, Wad, level_chunks

# The native test helpers above add the project tools to the import path.
from import_episode import TYPES  # isort: skip

WALK = {2, 4, 5, 8, 16, 22, 35, 36, 39, 52, 76, 82, 86, 88, 90, 91, 97, 98, 124}
MANUAL = {1, 26, 27, 28, 31, 32, 33, 34}
SWITCH = {7, 9, 11, 18, 20, 23, 51, 62, 63, 70, 103}
KEY = {26: 1, 32: 1, 27: 2, 34: 2, 28: 4, 33: 4}


def pc_actions():
    """PC thinker destinations recorded after an isolated use, cross, or shot."""
    actions = {}
    for row in (Path(__file__).parent / "fixtures/episode-actions.txt").read_text().splitlines():
        mission, line, special, *fields = row.split()
        moves = []
        for field in fields:
            sector, plane, goal, speed = field.split(",")
            moves.append((int(sector), plane, int(goal), int(speed)))
        actions[int(mission), int(line)] = int(special), moves
    assert len(actions) == 427
    return actions


PC_ACTIONS = pc_actions()


class Mission:
    def __init__(self, rom, wad, number):
        c = level_chunks(wad, 1, number)
        self.vertices = list(struct.iter_unpack("<hh", c["VERTEXES"]))
        self.lines = list(struct.iter_unpack("<7H", c["LINEDEFS"]))
        sides = [row[-1] for row in struct.iter_unpack("<hh8s8s8sH", c["SIDEDEFS"])]
        self.sectors = list(struct.iter_unpack("<hh8s8shhh", c["SECTORS"]))
        things = list(struct.iter_unpack("<5h", c["THINGS"]))
        sx, sy, angle, _, _ = next(row for row in things if row[3] == 1)
        self.ox = (min(x for x, _ in self.vertices) // 16 - 2) * 16
        self.oy = (max(y for _, y in self.vertices) // 16 + 3) * 16
        spawn = struct.pack("<HHB", sx - self.ox, self.oy - sy, round(-angle * 256 / 360) % 256)
        self.edges = np.array(
            [
                (
                    self.vertices[a][0] - self.ox,
                    self.oy - self.vertices[a][1],
                    self.vertices[b][0] - self.vertices[a][0],
                    self.vertices[a][1] - self.vertices[b][1],
                    r,
                    l,
                )
                for a, b, _, _, _, r, l in self.lines
            ]
        ).T
        self.records = [
            (
                *self.vertices[a],
                *self.vertices[b],
                kind,
                tag,
                sides[right],
                255 if left == 65535 else sides[left],
            )
            for a, b, _, kind, tag, right, left in self.lines
            if kind
        ]
        # Bind the fixture to the compiled level descriptor and its ROM pointers.
        objects = [row for row in things if row[3] in TYPES and row[4] & 2 and not row[4] & 16]
        header = struct.pack("<HHB", len(objects), len(self.records), len(self.sectors)) + spawn
        assert rom.count(header) == 1, number
        start = rom.index(header) - 2
        self.spawn = divmod(start + 7, 0x4000)

        def pointer(offset):
            bank, addr = struct.unpack_from("<BH", rom, start + offset)
            # The compact engine stores the same tagged data in low banks.
            upper = bool(addr & 0x8000) and not (len(rom) == 4194304 and rom[0x148] == 7)
            return (bank + (256 if upper else 0)) * 0x4000 + addr % 0x4000

        width, height = rom[start : start + 2]
        ids = np.frombuffer(rom, "<u2", width * height, pointer(16)).reshape(height, width)
        blocks = [
            np.frombuffer(rom, np.uint8, 64, pointer(34 + 3 * (i // 128)) + (i % 128) * 64)
            for i in range(int(ids.max()) + 1)
        ]
        self.grid = (
            np.array(blocks)[ids]
            .reshape(height, width, 8, 8)
            .transpose(0, 2, 1, 3)
            .reshape(8 * height, 8 * width)
        )
        self.sector_table = pointer(19)
        self.native = list(
            struct.iter_unpack("<bbbBBBBB", rom[pointer(19) : pointer(19) + 8 * len(self.sectors)])
        )
        for i, (ax, ay, bx, by, k, t, f, b) in enumerate(self.records):
            assert struct.unpack_from("<HHBBBB", rom, pointer(25) + 8 * i) == (
                (ax + bx) // 2 - self.ox,
                (2 * self.oy - ay - by) // 2,
                k,
                t,
                f,
                b,
            )
        self.thing_table = pointer(22)
        self.actors = list(
            struct.iter_unpack("<HHBB", rom[self.thing_table : self.thing_table + 6 * len(objects)])
        )
        tags = {r[-1] for r in self.sectors} | {r[5] for r in self.records}
        assert len(tags) == len({t & 255 for t in tags}), "native sector tags alias"
        for native, source in zip(self.native, self.sectors):
            floor, ceiling, flat, ceil, _, special, tag = source
            assert native[:2] == tuple(max(-127, min(127, h // 8)) for h in (floor, ceiling))
            assert bool(native[3] & 2) == (ceil.rstrip(bytes(1)) == b"F_SKY1")
            assert bool(native[3] & 4) == (special in (4, 5, 7, 16))
            assert bool(native[3] & 16) == flat.startswith((b"NUK", b"SLIME", b"FWATER", b"SWATER"))
            assert native[6] == tag & 255
        reference = Counter((x - self.ox, self.oy - y, TYPES[t]) for x, y, _, t, _ in objects)
        actual = Counter(
            struct.unpack_from("<HHB", rom, pointer(22) + 6 * i) for i in range(len(objects))
        )
        assert actual == reference
        self.objects = len(objects)
        self.open = np.array(
            [s[1] - s[0] >= 6 for s in self.native] + [False] * (256 - len(self.native))
        )[self.grid]

        # Ask the original Doom BSP which sector contains each walkable native cell.
        nodes = list(struct.iter_unpack("<12h2H", c["NODES"]))
        segs = list(struct.iter_unpack("<6H", c["SEGS"]))
        leaves = [
            sides[self.lines[segs[first][3]][5 + segs[first][4]]]
            for _, first in struct.iter_unpack("<2H", c["SSECTORS"])
        ]
        yy, xx = np.where(self.open)
        x, y = self.ox + 16 * xx + 8, self.oy - 16 * yy - 8
        raw = np.empty(len(x), int)

        def descend(node, indices):
            if not indices.size:
                return
            if node & 0x8000:
                raw[indices] = leaves[node & 0x7FFF]
                return
            nx, ny, dx, dy, *_, right, left = nodes[node]
            side = (x[indices] - nx) * dy <= (y[indices] - ny) * dx
            descend(left, indices[side])
            descend(right, indices[~side])

        descend(len(nodes) - 1, np.arange(len(x)))
        self.raw = np.full(self.grid.shape, -1, dtype=int)
        # Exact BSP partition ties can select the other side of a raster cell.
        native_heights = np.array([s[:2] for s in self.native])
        source_heights = np.array([s[:2] for s in self.sectors]) // 8
        inside = (source_heights[raw] == native_heights[self.grid[yy, xx]]).all(axis=1)
        self.raw[yy[inside], xx[inside]] = raw[inside]

    def face_depths(self, x, y, yaw):
        """Unobstructed, nearly face-on one-sided walls with unambiguous interiors."""
        angle = math.tau * yaw / 256
        cs, sn = math.cos(angle), math.sin(angle)
        ax, ay, dx, dy, _right, left = self.edges
        wx, wy = ax - x, ay - y
        for col in range(20):
            lateral = (8 * col + 4 - 80) / 80
            rx, ry = cs - sn * lateral, sn + cs * lateral
            denom = rx * dy - ry * dx
            with np.errstate(divide="ignore", invalid="ignore"):
                z = (wx * dy - wy * dx) / denom
                t = (wx * ry - wy * rx) / denom
            hit = np.where((t >= 0) & (t < 1) & (z > 0), z, np.inf)
            j = np.argmin(hit)
            if (
                32 <= hit[j] <= 240
                and left[j] == 65535
                and denom[j] > 0
                and min(t[j], 1 - t[j]) * math.hypot(dx[j], dy[j]) >= 24
                and abs(denom[j]) >= 0.85 * math.hypot(dx[j], dy[j])
            ):
                # The fixed-point ray starts on a four-unit grid inside an
                # eight-pixel column. At a grazing corner that footprint can
                # genuinely see the foreground jamb as well as the rear wall.
                alternatives = [hit[j]]
                for ox, oy, du in (
                    (4, 0, 0),
                    (-4, 0, 0),
                    (0, 4, 0),
                    (0, -4, 0),
                    (0, 0, 2),
                    (0, 0, -2),
                    (-4, -4, 2),
                    (-4, 4, -2),
                    (4, -4, 2),
                    (4, 4, -2),
                    (-4, -4, -2),
                    (-4, 4, 2),
                    (4, -4, -2),
                    (4, 4, 2),
                ):
                    ux, uy = rx - sn * du / 80, ry + cs * du / 80
                    det = ux * dy - uy * dx
                    with np.errstate(divide="ignore", invalid="ignore"):
                        depth = ((wx - ox) * dy - (wy - oy) * dx) / det
                        along = ((wx - ox) * uy - (wy - oy) * ux) / det
                    alternatives.append(
                        np.min(np.where((along >= 0) & (along < 1) & (depth > 0), depth, np.inf))
                    )
                yield col, hit[j], alternatives

    def steps(self):
        """One clear approach per pair of source sectors with a walkable rise."""
        result = {}
        for axis in (0, 1):
            dy, dx = (1, 0) if axis == 0 else (0, 1)
            here = self.raw[:-1, :-1]
            there = self.raw[dy : dy + here.shape[0], dx : dx + here.shape[1]]
            for y, x in zip(*np.where((here >= 0) & (there >= 0) & (here != there))):
                a, b = here[y, x], there[y, x]
                low, high = self.sectors[a], self.sectors[b]
                if (
                    not 0 < abs(low[0] - high[0]) <= 24
                    or min(low[1], high[1]) - max(low[0], high[0]) < 56
                ):
                    continue
                sig = tuple(sorted((a, b)))
                if sig in result or not all(
                    self.raw[y + i * dy, x + i * dx] == (a if i <= 0 else b)
                    for i in (-2, -1, 0, 1, 2, 3)
                ):
                    continue
                result[sig] = (x * 16 + 8, y * 16 + 8, dx, dy)
        return result.values()

    def rooms(self):
        # Disconnected parts of a sector get independent camera positions.
        raw = self.raw.copy()
        for row, col in zip(*np.where(raw >= 0)):
            sector = raw[row, col]
            if sector < 0:
                continue
            todo = deque([(row, col)])
            raw[row, col] = -1
            cells = []
            while todo:
                y, x = todo.popleft()
                cells.append((y, x))
                for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if raw[yy, xx] == sector:
                        todo.append((yy, xx))
                        raw[yy, xx] = -1
            cy, cx = np.mean(cells, axis=0)
            row, col = min(cells, key=lambda p: (p[0] - cy) ** 2 + (p[1] - cx) ** 2)

            # Face into the room. Prefer a floor transition when two directions
            # have the same unobstructed length.
            def sight(direction, row=row, col=col):
                dx, dy = direction
                height = self.native[self.grid[row, col]][0]
                transitions = 0
                for i in range(1, 25):
                    y, x = row + i * dy, col + i * dx
                    if not self.open[y, x]:
                        break
                    transitions += self.native[self.grid[y, x]][0] != height
                return (i, transitions)

            dx, dy = max(
                ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)), key=sight
            )
            yield (
                int(sector),
                col * 16 + 8,
                row * 16 + 8,
                round(math.atan2(dy, dx) * 256 / math.tau) % 256,
            )


class Camera:
    def __init__(self, rom, mission, number, *, sound=False, readiness_refreshes=180):
        if not isinstance(readiness_refreshes, int) or readiness_refreshes < 1:
            raise ValueError("readiness_refreshes must be a positive integer")
        self.readiness_refreshes = readiness_refreshes
        self.last_readiness = None
        self.m = mission
        self.bank, self.offset = mission.spawn
        self.gb = PyBoy(io.BytesIO(rom), window="null", sound_emulated=sound)
        gb = self.gb
        gb.set_emulation_speed(0)
        gb.tick(180, False)
        tap(gb, "select")
        for _ in range(number - 1):
            tap(gb, "right")
        self.menu = io.BytesIO()
        gb.save_state(self.menu)
        self.number = number

    def view(self, x, y, yaw, flat, opened=(), hidden=(), lowered=(), geometry=False,
             *, replay_spawn=None):
        gb = self.gb
        self.menu.seek(0)
        gb.load_state(self.menu)
        addr = 0x4000 + self.offset
        gb.memory[self.bank, addr : addr + 5] = struct.pack("<HHB", x, y, yaw)
        gb.memory[0xC2FF] = flat
        overrides = []
        for actor in hidden:
            bank, offset = divmod(self.m.thing_table + 6 * actor + 4, 0x4000)
            addr_s = 0x4000 + offset
            overrides.append((bank, addr_s, bytes([gb.memory[bank, addr_s]])))
            gb.memory[bank, addr_s] = 255
        for sector,height in lowered:
            bank, offset = divmod(self.m.sector_table + 8*sector, 0x4000)
            address = 0x4000 + offset
            overrides.append((bank,address,bytes([gb.memory[bank,address]])))
            gb.memory[bank,address] = (height//8)&255
        for sector in opened:
            bank, offset = divmod(self.m.sector_table + 8 * sector, 0x4000)
            addr_s = 0x4000 + offset
            original = bytes(gb.memory[bank, addr_s : addr_s + 4])
            overrides.append((bank, addr_s, original))
            floor, _ceil, top, flags = self.m.native[sector][:4]
            gb.memory[bank, addr_s + 1] = max(top, floor + 7) % 256
            gb.memory[bank, addr_s + 3] = flags & ~1
        if geometry:
            gb.button("b", 6)
        gb.button("a", 6)
        gb.tick(82, False)
        for waited in range(self.readiness_refreshes):
            # Wait for the raised weapon to reach hardware OAM. The renderer
            # can still be drawing its first ready frame after the state changes.
            if (gb.memory[0xC1A4] == 1 and gb.memory[0xC18A] >= 2
                    and (geometry or gb.memory[0xcd60] == 0) and gb.memory[0xFF40] & 128
                    and (gb.memory[0xc2fe] == 1 if geometry else gb.memory[0xfe00] != 0)):
                break
            gb.tick(1, False)
        else:
            self.last_readiness = {"ready": False, "limit_refreshes": self.readiness_refreshes,
                                   "wait_refreshes": self.readiness_refreshes,
                                   "standard_deadline_missed": True}
            raise AssertionError(("load", self.number, x, y, yaw, flat, self.last_readiness))
        self.last_readiness = {"ready": True, "limit_refreshes": self.readiness_refreshes,
                               "wait_refreshes": waited, "standard_deadline_missed": waited >= 180}
        for bank, addr_s, original in overrides:
            gb.memory[bank, addr_s : addr_s + len(original)] = original
        gb.tick(2, True)
        # A command replay can begin during the last LCD refreshes of setup.
        # In that case sample the actual spawn before the first pop_command.
        spawn = position(gb) if replay_spawn is None else replay_spawn()
        assert spawn == (x, y) and gb.memory[0xC196] == self.number - 1, (self.number,(x,y),spawn,gb.memory[0xC196])
        return gb


def measure(gb):
    # The renderer temporarily replaces both half-column depths while it
    # samples a distant door jamb. Read only after the world page is published.
    page = gb.memory[0xff40] & 8
    gb.memory[0xc1a6] = 1
    for _ in range(180):
        gb.tick(1, True)
        if gb.memory[0xff40] & 8 != page:
            break
    else:
        raise AssertionError("World page never reached the LCD")
    rgb = gb.screen.ndarray[:112, :, :3]
    assert np.ptp(rgb.astype(int)) > 0, "blank playfield"
    oam = np.frombuffer(bytes(gb.memory[0xFE00:0xFEA0]), np.uint8).reshape(-1, 4)
    lines = np.arange(144)
    count = ((oam[:, 0, None].astype(int) - 16 <= lines) & (lines < oam[:, 0, None])).sum(axis=0)
    assert count.max() <= 10 and (oam[:, 0] > 0).any(), ("sprite allocation", oam.tolist())
    return (gb.memory[0xC1AF], gb.memory[0xC0BA], bytes(gb.memory[0xC1B8:0xC208]))


def approaches(m, record, opened=()):
    ax, ay, bx, by, _kind, _, _, _ = record
    ax, bx, ay, by = ax - m.ox, bx - m.ox, m.oy - ay, m.oy - by
    span = math.hypot(bx - ax, by - ay)
    dx, dy = (bx - ax) / span, (by - ay) / span
    yaw = round(math.atan2(-dx, dy) * 256 / math.tau) % 256
    walkable = m.open | np.isin(m.grid, opened) if opened else m.open
    for t in (0.5, 0.25, 0.75, 0.1, 0.9):
        cx, cy = ax + t * (bx - ax), ay + t * (by - ay)
        for dist in (24, 16, 32, 48, 56, 12):
            x, y = round(cx - dy * dist), round(cy + dx * dist)
            if not walkable[y // 16, x // 16]:
                continue
            if any(
                not walkable[round(cy + dx * k) // 16, round(cx - dy * k) // 16]
                for k in range(12, dist, 4)
            ):
                continue
            yield x, y, yaw


def check_action(cam, m, i, rec):
    ax, ay, bx, by, kind, tag, front, back = rec
    directions = [rec]
    if kind in WALK and kind not in (39, 97):
        directions.append((bx, by, ax, ay, *rec[4:]))

    lowered = []
    if kind in WALK and back != 255:
        for sec,other in ((front,back),(back,front)):
            floor = m.sectors[sec][0]
            other_floor = m.sectors[other][0]
            if floor-other_floor <= 24:
                continue
            # Some walk lines surround a raised lift. Use only floor heights
            # reached by a real original trigger on this map.
            for (n,_),(_,moves) in PC_ACTIONS.items():
                if n != cam.number:
                    continue
                if any(dest==sec and plane!="D" and goal<floor and abs(goal-other_floor)<=24
                       for dest,plane,goal,_ in moves):
                    lowered = [(dest,goal) for dest,plane,goal,_ in moves if plane!="D"]
                    break
    def trials():
        opened = tuple(
            dict.fromkeys(s for s in (front, back) if s != 255 and m.native[s][1] - m.native[s][0] < 6)
        )
        for setup in [(), opened] if opened and kind in WALK else [()]:
            for pos in zip_longest(*(approaches(m, d, setup) for d in directions)):
                for camera in pos:
                    if camera:
                        yield (*camera, setup)

    def used():
        return bool(gb.memory[0xC298 + i // 8] & (1 << (i % 8)))

    def heights():
        return [
            (gb.memory[0xC500 + 8 * s], gb.memory[0xC501 + 8 * s])
            for s, sector in enumerate(m.sectors)
            if tag and sector[6] == tag
        ]

    def expected_motion():
        original_type, moves = PC_ACTIONS[cam.number, i]
        assert original_type == kind
        targets = {}
        for sector, plane, goal, _ in moves:
            data = 0xC500 + 8 * sector
            address = data + (plane == "D")
            expected = max(-127, min(127, goal // 8)) & 255
            if gb.memory[address] != expected:
                targets[address] = (gb.memory[address], expected, plane, sector)
        if kind == 35:
            for sector, row in enumerate(m.sectors):
                if row[6] == tag:
                    address = 0xC507 + 8 * sector
                    old = gb.memory[address]
                    if old & 3:
                        targets[address] = (old, old & ~3, "light", sector)
        return targets

    def record_changes():
        for address, (initial, goal, plane, sector) in tuple(required.items()):
            value = gb.memory[address]
            if value == initial:
                continue
            if value != goal:
                if plane == "D":
                    mode = gb.memory[7, 0xDD00 + sector]
                    dest = gb.memory[0xC500 + 8*sector + (0 if mode in (2, 3) else 2)]
                elif plane == "light":
                    dest = value
                else:
                    assert gb.memory[6, 0xD006 + 8*sector], ("floor stopped early", sector, value, goal)
                    dest = gb.memory[2, 0xB300 + sector]
                assert dest == goal, ("PC destination", sector, plane, dest, goal)
            del required[address]

    def press(button, frames=30):
        gb.button(button, 6)
        for _ in range(frames):
            gb.tick(1, False)
            record_changes()

    def ceiling():
        return gb.memory[0xC501 + 8 * back]

    def validate():
        if kind in MANUAL:
            initial = ceiling()
            if KEY.get(kind):
                press("b")
                assert ceiling() == initial, "opened without key"
                gb.memory[0xC19A] = KEY[kind]
            press("b", 65)
            assert ceiling() != initial, "door stayed shut"
            # A moving sector must be the same sector that the player
            # and renderer encounter when crossing the original door face.
            assert np.any(m.grid == back), "door sector missing from the geometry grid"
            if (m.sectors[back][0] - m.sectors[front][0] > 24 or
                    PC_ACTIONS[cam.number,i][1][0][2] - max(m.sectors[back][0],m.sectors[front][0]) < 56):
                # A raised shutter can open an actual high window.
                return None
            gb.button_press("up")
            entered = False
            for _ in range(900):
                gb.tick(1, False)
                if gb.memory[0xC1AF] == back:
                    entered = True
                    break
            gb.button_release("up")
            assert entered, "door moved but could not be entered"
        elif kind in SWITCH or kind == 46:
            if kind == 46:
                press("b")
                assert not used(), "B activated shoot switch"
            press("a" if kind == 46 else "b", 25)
            assert used(), "no switch activation"
            if kind in (11, 51):
                gb.tick(120, False)
                assert gb.memory[0xC1A4] == 5, "no intermission"
                ammo = gb.memory[0xC19D]
                tap(gb, "start", 160)
                destination = 9 if kind == 51 else 4 if cam.number == 9 else cam.number + 1
                assert gb.memory[0xC196] + 1 == destination and gb.memory[0xC1A4] == 1
                assert gb.memory[0xC19D] == ammo, "inventory lost at intermission"
        else:
            # Standing in reach and pressing Use must leave walk triggers
            # alone. Crossing a one-shot line must then consume that line.
            initial = heights()
            press("b")
            assert not used(), "B activated walk trigger"
            if not any(k in SWITCH and t == tag for *_, k, t, _, _ in m.records):
                assert heights() == initial, "B changed walk-trigger geometry"
            gb.button_press("up")
            crossing = False
            ax, ay, bx, by, *_ = rec

            def side(px, py):
                return (bx - ax) * (py - (m.oy - ay)) + (by - ay) * (px - (ax - m.ox))

            before = side(x, y)
            changed = False
            for _ in range(150):
                gb.tick(1, False)
                px, py = position(gb)
                record_changes()
                crossing |= (side(px, py) < 0) != (before < 0) or math.hypot(px - x, py - y) > 400
                changed |= heights() != initial
                if crossing and not required and (changed or used() or math.hypot(px - x, py - y) > 128):
                    break
            gb.button_release("up")
            gb.tick(15, False)
            if not crossing:
                return "blocked crossing"
            if kind in (39, 97):
                assert math.hypot(px - x, py - y) > 128, "no teleport"
                destination = {5: (2432, 2576, 192), 8: (3536, 240, 0), 9: (416, 688, 128)}[cam.number]
                assert (px, py, gb.memory[0xC197]) == destination, ("teleporter landing", px, py, destination)
            elif kind < 72:
                assert used(), "crossing did not activate"
            elif kind in (76, 86, 88, 90, 91, 98):
                assert tag and initial, "missing tagged sectors"
                if kind == 76 and any(f != c for f, c in initial):
                    assert changed, "timed door did not close"
            if kind in (16, 76) and any(f != c for f, c in initial):
                gb.tick(160, False)
                assert all(f == c for f, c in heights()), "timed door failed to close"
                # Keep the player alive during the thirty-second geometry check.
                for _ in range(35):
                    gb.memory[0xc19b] = 200
                    gb.tick(60, False)
                assert heights() == initial, "timed door failed to reopen"
        record_changes()
        if required:
            # A 0.25-unit/tic stair takes 32 Doom tics to cross the first
            # visible eight-unit boundary. Keep sampling the live sector after
            # releasing Use, for the interval implied by the PC mover speed.
            speeds = [speed for _, _, _, speed in PC_ACTIONS[cam.number, i][1] if speed]
            if speeds:
                for _ in range(math.ceil(32 / min(speeds) * 60 / 35) + 8):
                    gb.tick(1, False)
                    record_changes()
                    if not required:
                        break
        assert not required, ("tagged geometry stayed still", sorted(required))
        return None

    reason = None
    # Walking into a live opponent or an explosive barrel can genuinely
    # block a line. Recheck an obstructed trigger after clearing those Things.
    for cleared, (x, y, yaw, setup) in ((clear,t) for clear in (False,True) for t in trials()):
        hidden = tuple(j for j,(ax,ay,k,_) in enumerate(m.actors)
                       if cleared and (k<6 or k==20) and max(abs(ax-x),abs(ay-y))<240)
        gb = cam.view(x, y, yaw, False, setup, hidden, lowered)
        required = expected_motion()
        try:
            outcome = validate()
        except AssertionError as exc:
            reason = (i, kind, (x, y, yaw), str(exc))
            if "B activated" in str(exc) or "without key" in str(exc):
                break
            continue
        if not outcome:
            return True, bool(setup or hidden or lowered), None
    return False, False, reason


def action_tests(cam, m):
    passed = staged = 0
    skipped, failed = [], []
    for i, rec in enumerate(m.records):
        kind = rec[4]
        assert kind in WALK | MANUAL | SWITCH | {46, 48}
        if kind == 48:
            continue  # Texture scrolling is passive.
        ok, opened, reason = check_action(cam, m, i, rec)
        if ok:
            passed += 1
            staged += opened
        elif reason:
            failed.append(reason)
        else:
            skipped.append((i, kind))
    return passed, skipped, failed, staged


def check_landmarks(cam, m, number):
    if number == 5:
        # The right stone wall recedes into the Phobos Lab corridor. Compare
        # whole LCD tiles so each sample includes every phase of the dither.
        gb = cam.view(-968 - m.ox, m.oy - 1016, 64, True)
        frame = gb.screen.ndarray[40:48, :, :3]
        wall = [frame[:, 8*x:8*(x+1)].mean() for x in (13, 15, 17, 19)]
        assert all(b > a + 3 for a, b in zip(wall, wall[1:])), ("flat corridor", wall)
        # The near riser is separated from the side wall by visible floor.
        # Its foot used to erase the contour, leaving three whole-tile steps.
        lower = gb.screen.ndarray[56:96, 116:158, :3].mean(axis=2) < 100
        assert lower.any(axis=0).all()
        edge = lower.argmax(axis=0)
        assert len(set(edge)) >= 8 and edge[-1] > edge[0] + 8, ("corridor edge", edge)
    if number == 9:
        # Courtyard sector 77's ceiling meets sector 72's floor at 88.
        # Neither sector is a closed door. Their common linedef is solid.
        assert m.sectors[77][1] == m.sectors[72][0] == 88
        x, y = 2392 - m.ox, m.oy - 104
        def center_depths(flat, opened):
            gb = cam.view(x, y, 128, flat, opened=opened)
            return struct.unpack("<40H", bytes(gb.memory[0xC1B8:0xC208]))[16:24:2]

        for flat in (0, 1, 3):
            assert all(abs(z - (2392 - 1920)) <= 8 for z in center_depths(flat, ()))
            # Raising the live ceiling opens the same rays onto the back room.
            assert min(center_depths(flat, (77,))) > 550
    if number == 2:
        # Nuclear Plant's impact switch. The second viewpoint is behind a wall.
        for x, opens in ((704, True), (1000, False)):
            gb = cam.view(x, 3184, 128, False)
            door = 0xC501 + 188 * 8
            before = gb.memory[door]
            gb.button("a", 6)
            gb.tick(100, True)
            assert (gb.memory[door] != before) == opens, "shoot switch ignored wall occlusion"
    if number == 4:
        gb = cam.view(3384, 584, 128, False)
        actual = struct.unpack("<40H", bytes(gb.memory[0xC1B8:0xC208]))
        assert all(abs(actual[2 * col] - 144) <= 16 for col in range(4, 10)), (
            "thin wall leaked into rear room"
        )
        gb.button_press("up")
        gb.tick(240, False)
        assert position(gb)[0] >= 3240, "player crossed the thin wall"
        gb.button_release("up")
    if number == 7:
        # The source switch center is (1232,2160,44) in cartridge coordinates.
        for x in (1424, 1482, 1552):
            for flat in (0, 1):
                gb = cam.view(x, 2160, 128, flat)
                page = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
                tiles = np.array(gb.memory[0, page : page + 448]).reshape(14, 32)[:, 8:12]
                attrs = np.array(gb.memory[1, page : page + 448]).reshape(14, 32)[:, 8:12]
                yy, _ = np.where(
                    ((tiles >= 224) | ((tiles >= 96) & (tiles <= 118))) & ((attrs & 8) != 0)
                )
                floor = m.native[gb.memory[0xC1AF]][0] * 8
                expected = gb.memory[0xC0BA] - (44 - floor - 41) * 107 / (x - 1232)
                assert yy.size and abs(np.mean(yy * 8 + 4) - expected) <= 5, (
                    x,
                    flat,
                    expected,
                    yy.tolist(),
                )

    if number == 8:
        # Exercise the ending through the two real Baron records. Stage their
        # last hit in a clear firing lane so this tests the completion rule.
        ids = [i for i, (_, _, kind, _) in enumerate(m.actors) if kind == 4]
        assert len(ids) == 2
        _, _, x, y, yaw = encounter(m)
        gb = cam.view(x, y, yaw, False)
        assert gb.memory[0xC23F] == 2
        angle = yaw * math.tau / 256
        for j, i in enumerate(ids):
            dx, dy = round((80 + 32 * j) * math.cos(angle)), round((80 + 32 * j) * math.sin(angle))
            start = 0xD000 + 6 * i
            page = 0xBF00 + i//4
            shift = 2*(i%4)
            high = gb.memory[2, page]
            assert gb.memory[4,start+5] + 255*((high >> shift)&3) == 1000
            gb.memory[2,page] = high & ~(3 << shift)
            gb.memory[4, start : start + 6] = struct.pack("<HHBB", x + dx, y + dy, 4, 1)
        gb.memory[4, 0xD900:0xD904] = struct.pack("<HH", *ids)
        gb.memory[0xC271:0xC273] = [2, 0]
        sector = next(i for i, row in enumerate(m.sectors) if row[6] == 666)
        floor = 0xC500 + 8*sector
        original = gb.memory[floor]
        gb.tick(40, False)
        gb.button_press("a")
        for _ in range(600):
            gb.tick(1, False)
            if not gb.memory[0xC23F]:
                break
        gb.button_release("a")
        assert not gb.memory[0xC23F] and gb.memory[0xC1A4] == 1 and gb.memory[floor] == original
        gb.tick(950,False)
        assert gb.memory[0xC1A4] == 1 and gb.memory[floor] != original, "boss floor did not lower"
        gb = cam.view(3536, 240, 0, False)
        gb.memory[0xC19B] = 30
        gb.tick(190,False)
        assert gb.memory[0xC1A4] == 7 and 0 < gb.memory[0xC19B] <= 10, "E1M8 final room"
        tap(gb, "start")
        assert gb.memory[0xC1A4] == 3


def encounter(m):
    """Find a real pair with separated silhouettes and a clear same-floor approach."""
    enemies = [(i, x, y, k) for i, (x, y, k, _) in enumerate(m.actors) if k < 6]
    candidates = []
    for a, (i, ax, ay, ak) in enumerate(enemies):
        for j, bx, by, bk in enemies[a + 1 :]:
            width = math.hypot(bx - ax, by - ay)
            if not 40 <= width <= 260:
                continue
            for distance in (164, -164, 200, -200, 116, -116, 244, -244):
                px = round((ax + bx) / 2 + (by - ay) * distance / width)
                py = round((ay + by) / 2 - (bx - ax) * distance / width)
                if not (
                    0 < px < m.grid.shape[1] * 16
                    and 0 < py < m.grid.shape[0] * 16
                    and m.open[py // 16, px // 16]
                ):
                    continue
                floor = m.native[m.grid[py // 16, px // 16]][0]
                clear = True
                for ex, ey in ((ax, ay), (bx, by)):
                    zones = m.grid[
                        np.linspace(py, ey, 32).astype(int) // 16,
                        np.linspace(px, ex, 32).astype(int) // 16,
                    ]
                    if any(
                        z == 255 or abs(m.native[z][0] - floor) > 2 or m.native[z][1] - floor < 7
                        for z in zones
                    ):
                        clear = False
                        break
                if clear:
                    yaw = (
                        round(math.atan2((ay + by) / 2 - py, (ax + bx) / 2 - px) * 256 / math.tau) % 256
                    )
                    clutter = sum(math.hypot(x - px, y - py) < 180 for x, y, _, _ in m.actors)
                    candidates.append((clutter, abs(width - 120), i, j, px, py, yaw))
    assert candidates, "No clear pair on this map"
    return min(candidates)[2:]


def check_map_and_turn(cam, m, x, y, yaw):
    gb = cam.view(x, y, yaw, False)
    tap(gb, "start")
    assert gb.memory[0xC1A4] == 2
    height, width = (n * 16 for n in m.grid.shape)
    scale = min(150 / width, 109 / height)
    expected = (
        round((160 - width * scale) / 2) + x * round(scale * 65536) // 65536,
        round(15 + (109 - height * scale) / 2) + y * round(scale * 65536) // 65536,
    )
    my, mx = gb.memory[0xFE00:0xFE02]
    assert (mx - 1, my - 9) == expected, ("misplaced map arrow", cam.number, expected, mx, my)
    tap(gb, "a")
    tap(gb, "start", 160)
    assert gb.memory[0xC2FF] and position(gb) == (x, y) and gb.memory[0xC197] == yaw
    rates = []
    for flat in (False, True):
        for button in ("left", "right"):
            gb = cam.view(x, y, yaw, flat)
            frames, _, changed, _ = sweep(gb, button)
            assert position(gb) == (x, y) and changed
            rates.append(changed * REFRESH_HZ / frames)
    print(
        f"E1M{cam.number} encounter turn FPS (textured left/right, flat left/right): "
        + " ".join(f"{r:.2f}" for r in rates),
        flush=True,
    )


def check_encounter(cam, m):
    i, j, x, y, yaw = encounter(m)
    check_map_and_turn(cam, m, x, y, yaw)
    pictures = []
    verified = 0
    for flat in (False, True):
        runs = []
        for hidden in ((), (i,), (j,)):
            gb = cam.view(x, y, yaw, flat, hidden=hidden)
            frames = []
            for _ in range(36):
                gb.tick(1, True)
                frames.append(gb.screen.ndarray[:112, :, :3].copy())
            runs.append(np.stack(frames))
        pictures.append(Image.fromarray(runs[0][0]))
        # Removing one actor at a time must change pixels in its own half
        # of the view. The other actor and all map decoration stay loaded.
        for actor, absent in zip((i, j), runs[1:]):
            ax, ay, _, _ = m.actors[actor]
            angle = yaw * math.tau / 256
            lateral = (ay - y) * math.cos(angle) - (ax - x) * math.sin(angle)
            roi = slice(0, 75) if lateral < 0 else slice(85, 160)
            a = runs[0][:, :93, roi].astype(np.int16)
            b = absent[:, :93, roi].astype(np.int16)
            counts = (np.max(np.abs(a - b), axis=3) >= 48).sum(axis=(1, 2))
            assert counts.min() >= 5, (
                cam.number,
                actor,
                x,
                y,
                yaw,
                flat,
                "missing silhouette",
                counts.tolist(),
            )
        verified += len(runs[0])
    return pictures, verified


def audit(args):
    path, wad, number, out, only_actions = args
    rom = path.read_bytes()
    m = Mission(rom, Wad(wad), number)
    cam = Camera(rom, m, number)
    rooms = [] if only_actions else list(m.rooms())
    samples = []
    errors = []
    fight_frames = 0
    climbs = 0
    try:
        for sec, x, y, yaw in rooms:
            values = []
            for mode in (0, 1, 3):
                gb = cam.view(x, y, yaw, mode)
                values.append(measure(gb))
                assert gb.memory[0xC1AF] == m.grid[y // 16, x // 16], (number, x, y, "collision sector")
            depth = struct.unpack("<40H", values[0][2])
            for col, expected, footprint in m.face_depths(x, y, yaw):
                error = min(abs(depth[2 * col] - z) for z in footprint)
                errors.append((error, x, y, yaw, col, round(expected), depth[2 * col]))
            assert (values[1] == values[2] and values[1][1] == 56
                    and values[0][::2] == values[1][::2]), (
                number,
                sec,
                x,
                y,
                yaw,
                "geometry differs with textures",
                values[0][:2],
                values[1][:2],
                values[2][:2],
            )
        if not only_actions:
            for x, y, dx, dy in m.steps():
                for reverse in (0, 1):
                    sign = 1 - 2 * reverse
                    sx, sy = x + (32 if reverse else -16) * dx, y + (32 if reverse else -16) * dy
                    yaw = (64 if dy else 0) + 128 * reverse
                    gb = cam.view(sx, sy, yaw, reverse)
                    # Isolate floor geometry for this crossing. Several map
                    # Things occupy the tested tread, including a solid lamp.
                    for actor in range(int.from_bytes(gb.memory[0xc102:0xc104],"little")):
                        addr = 0xd000 + actor*6
                        ax,ay,k,_ = struct.unpack("<HHBB",bytes(gb.memory[4,addr:addr+6]))
                        if (k<6 or k in (20,21,27,39,40)) and max(abs(ax-sx),abs(ay-sy))<128:
                            gb.memory[4,addr+4] = 255
                    gb.button_press("up")
                    teleported = False
                    for _ in range(180):
                        gb.tick(1, False)
                        px, py = position(gb)
                        if abs(px - sx) + abs(py - sy) > 200:
                            # A real teleport line overrides this floor crossing.
                            teleported = True
                            break
                        if sign * ((px - sx) * dx + (py - sy) * dy) >= 32:
                            break
                    else:
                        raise AssertionError((number, sx, sy, yaw, "blocked step", position(gb)))
                    gb.button_release("up")
                    gb.tick(30, False)
                    if not teleported:
                        px, py = position(gb)
                        assert gb.memory[0xC1AF] == m.grid[py // 16, px // 16]
                        climbs += 1
            check_landmarks(cam, m, number)
            samples, fight_frames = check_encounter(cam, m)
        if errors:
            worst = max(errors)
            print(
                f"E1M{number}: {len(errors)} original wall probes, worst error {worst[0]:.1f} map units",
                flush=True,
            )
            assert worst[0] <= 16, (number, "wall depth outside native grid tolerance", worst)
        actions, skipped, failed, staged = action_tests(cam, m)
        print(
            f"E1M{number} controls: {actions} passed ({staged} with a prerequisite cleared), skipped={skipped}, failed={failed}",
            flush=True,
        )
        if out and rooms:
            canvas = Image.new("RGB", (320, 144))
            for i, pic in enumerate(samples):
                canvas.paste(pic, (i * 160, 0))
            canvas.save(out / f"E1M{number}.png")
    finally:
        cam.gb.stop(save=False)
    stats = (
        len(rooms),
        len({p[0] for p in rooms}),
        len(m.sectors),
        len(m.records),
        m.objects,
        climbs,
        len(errors),
        fight_frames,
        actions,
        len(skipped),
        len(failed),
    )
    print(
        f"E1M{number}: {stats[0]} room positions, {stats[1]}/{stats[2]} source sectors, "
        f"{stats[3]} special lines, {stats[4]} objects",
        flush=True,
    )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--mission", type=int, choices=range(1, 10))
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--actions-only", action="store_true")
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(exist_ok=True, parents=True)
    levels = [args.mission] if args.mission else range(1, 10)
    with Pool(args.jobs) as workers:
        totals = np.sum(
            workers.map(
                audit, [(args.rom, args.wad, n, args.capture, args.actions_only) for n in levels]
            ),
            axis=0,
        )
    print(
        "Totals (positions, sampled sectors, source sectors, lines, objects, step crossings, wall rays, paired-enemy frames, controller passes, skipped, failures):",
        *totals,
    )
    assert not any(totals[-2:]), "Unverified controller lines or regressions above"
