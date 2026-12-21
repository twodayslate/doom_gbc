"""Drive the retail Hangar route through combat and the exit. Requires the shareware IWAD."""

import argparse
from collections import deque
import math
from pathlib import Path
import struct
import sys

import numpy as np
from pyboy import PyBoy

from benchmark_fps import REFRESH_HZ, ROOT, displayed_tiles, tap

sys.path.insert(0, str(ROOT / "tools"))
from import_episode import mapdata
from status_panel import interaction_tiles, ARM_BASE
from wad import Wad


def navigation(wad):
    class Output(dict):
        def add(self, key, data):
            self[key] = data

    assets = Output()
    level = mapdata(Wad(wad), 1, assets)
    key, width, height = level[:3]
    ids = np.frombuffer(assets[key + "index"], "<u2").reshape(height, width)
    blocks = b"".join(assets[name] for name in level[-1])
    cells = np.frombuffer(blocks, np.uint8).reshape(-1, 8, 8)[ids]
    cells = cells.transpose(0, 2, 1, 3).reshape(height * 8, width * 8)
    sectors = list(struct.iter_unpack("<bbbBBBBB", assets[key + "sectors"]))
    actions = struct.iter_unpack("<HHBBBB", assets[key + "actions"])
    goal = next((x, y) for x, y, kind, *_ in actions if kind == 11)

    # The navigation grid stores sector centers. Exclude centers at which
    # the marine's 32-unit-wide square would overlap an original solid line.
    from wall_geometry import level_chunks
    lumps = level_chunks(Wad(wad), 1, 1)
    vertices = list(struct.iter_unpack("<hh", lumps["VERTEXES"]))
    ox = (min(x for x,y in vertices)//16-2)*16
    oy = (max(y for x,y in vertices)//16+3)*16
    blocked = set()
    for a,b,flags,_,_,_,back in struct.iter_unpack("<7H", lumps["LINEDEFS"]):
        if back != 65535 and not flags & 1:
            continue
        ax,ay = vertices[a][0]-ox,oy-vertices[a][1]
        bx,by = vertices[b][0]-ox,oy-vertices[b][1]
        dx,dy = bx-ax,by-ay
        for cy in range((min(ay,by)-16)//16,(max(ay,by)+16)//16+1):
            for cx in range((min(ax,bx)-16)//16,(max(ax,bx)+16)//16+1):
                x,y = 16*cx+8,16*cy+8
                if (min(ax,bx)-16 < x < max(ax,bx)+16 and min(ay,by)-16 < y < max(ay,by)+16
                        and abs(dx*(y-ay)-dy*(x-ax)) < 16*(abs(dx)+abs(dy))):
                    blocked.add((cx,cy))
    for x, y, kind, _ in struct.iter_unpack("<HHBB", assets[key + "objects"]):
        if kind not in (20,21,27):
            continue
        radius = 26 if kind == 20 else 32
        for cy in range((y-radius)//16, (y+radius)//16+1):
            for cx in range((x-radius)//16, (x+radius)//16+1):
                if max(abs(cx*16+8-x),abs(cy*16+8-y)) < radius:
                    blocked.add((cx,cy))

    def reachable(a, b):
        if not (0 <= b[0] < width * 8 and 0 <= b[1] < height * 8):
            return False
        target = cells[b[1], b[0]]
        if b in blocked or target == 255 or cells[a[1], a[0]] == 255:
            return False
        s = sectors[target]
        return (s[1] - s[0] >= 6 or s[3] & 1) and s[0] - sectors[cells[a[1], a[0]]][
            0
        ] <= 3

    return goal, reachable


def next_waypoint(x, y, goal, reachable):
    start = (x // 16, y // 16)
    queue = deque([start])
    previous = {start: None}
    while queue:
        at = queue.popleft()
        if math.dist((at[0] * 16 + 8, at[1] * 16 + 8), goal) < 42:
            break
        for dx, dy in ((0, -1), (1, 0), (-1, 0), (0, 1)):
            nxt = at[0] + dx, at[1] + dy
            if nxt not in previous and reachable(at, nxt):
                previous[nxt] = at
                queue.append(nxt)
    else:
        # At a diagonal wall the marine can stand inside a cell whose center
        # the navigation grid rejects. Steer back toward the nearest open center.
        if not reachable(start, start):
            neighbors = [(start[0] + dx, start[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            centers = [(cx * 16 + 8, cy * 16 + 8) for cx, cy in neighbors
                       if reachable((cx, cy), (cx, cy))]
            if centers:
                return min(centers, key=lambda target: math.dist((x, y), target))
        raise RuntimeError("No walkable route to exit")
    path = []
    while at != start:
        path.append((at[0] * 16 + 8, at[1] * 16 + 8))
        at = previous[at]
    if not path or math.dist((x, y), goal) < 45:
        return goal
    path.reverse()
    waypoint = path[0]
    for target in path[1:10]:
        steps = max(1, math.ceil(math.dist((x, y), target) / 4))
        prev_x, prev_y = x, y
        for step in range(1, steps + 1):
            tx = x + (target[0] - x) * step / steps
            ty = y + (target[1] - y) * step / steps
            if not reachable((int(prev_x//16), int(prev_y//16)),
                             (int(tx//16), int(ty//16))):
                break
            prev_x, prev_y = tx, ty
        else:
            waypoint = target
            continue
        break
    return waypoint


def benchmark(rom, wad, start_delay=0):
    goal, reachable = navigation(wad)
    gb = PyBoy(str(rom), window="null", sound_emulated=False)

    def word(addr):
        return gb.memory[addr] | (gb.memory[addr + 1] << 8)

    try:
        gb.set_emulation_speed(0)
        gb.tick(175 + start_delay, False)
        tap(gb, "start")
        held = set()
        page = gb.memory[0xFF40] & 8
        background = displayed_tiles(gb)
        frames = flips = changed = changed_view = last_flip = 0
        previous_view = None
        intervals = []
        open_label = interaction_tiles()[0]
        prompt_address = 0x8000 + ARM_BASE * 16
        saw_open_prompt = False
        door_heights = {}
        previous = (word(0xC182), word(0xC184))
        for step in range(2200):
            # PyBoy can stop between the SM83's two byte stores at a page
            # boundary. Hangar has no teleport on this route and one input
            # step moves at most 16 units per axis. Unwrap the low byte
            # against the last sample if the high byte still belongs to it.
            pose = []
            for addr, last in zip((0xC182, 0xC184), previous):
                value = word(addr)
                delta = (value-last+128) % 256-128
                if abs(value-last) > 128 and abs(delta) <= 32:
                    value = last+delta
                pose.append(value)
            x, y = previous = tuple(pose)
            target = next_waypoint(x, y, goal, reachable)
            yaw = round(math.atan2(target[1] - y, target[0] - x) * 256 / math.tau)
            turn = (yaw - gb.memory[0xC197] + 128) % 256 - 128
            keys = set()
            for i in range(min(6,gb.memory[0xc23e])):
                actor,depth,screen,kind,_,_ = struct.unpack("<HHhBBb",bytes(gb.memory[0xc208+9*i:0xc211+9*i]))
                if kind<6 and not actor&0x8000 and gb.memory[4,0xd005+6*actor] and depth and abs(screen-80)<5+1450//depth:
                    keys.add("a")
                    break
            if abs(turn) > 4:
                keys.add("right" if turn > 0 else "left")
            if abs(turn) < 16:
                keys.add("up")
            if (step % 4 == 0 and abs(turn) < 5) or (target == goal and step % 2 == 0):
                keys.add("b")
            if math.dist((x, y), goal) < 34:
                # At the switch, stop advancing but finish aiming at its
                # linedef. The last movement tick can leave it beside the ray.
                keys.discard("up")
                keys.discard("a")
                if step % 2 == 0:
                    keys.add("b")
            # A second use reverses a manual door while it is opening.
            if gb.memory[0xC1B1] != 255 and target != goal:
                keys.discard("b")
            for key in held - keys:
                gb.button_release(key)
            for key in keys - held:
                gb.button_press(key)
            held = keys
            tick = word(0xC18A)
            # Input is sampled even while a crowded frame is rendering.
            # Steer at least every four LCD refreshes so the driver can
            # release a turn or press Use before it passes the doorway.
            for _ in range(4):
                gb.tick(1, True)
                frames += 1
                # Include hardware sprites and the gun in the visible 3D
                # frame. Retain the separate background-only measurement.
                view = gb.screen.ndarray[:112].tobytes()
                if previous_view is not None and view != previous_view:
                    changed_view += 1
                previous_view = view
                door = gb.memory[0xC1B1]
                if door != 255:
                    door_heights.setdefault(door, set()).add(gb.memory[0xC501 + door*8])
                if not saw_open_prompt:
                    saw_open_prompt = bytes(gb.memory[1, prompt_address:prompt_address+len(open_label)]) == open_label
                if gb.memory[0xC1A4] != 1:
                    if gb.memory[0xC1A4] == 6:
                        raise RuntimeError(
                            f"Marine died at ({x}, {y}) after {frames} refreshes "
                            f"and {changed_view} visible changes. Route incomplete."
                        )
                    assert gb.memory[0xC1A4] == 5, "Expected Hangar intermission"
                    assert saw_open_prompt, "The door prompt did not reach its visible HUD tiles"
                    assert any(len(h) >= 3 for h in door_heights.values()), "A door failed to rise in steps"
                    print(
                        f"{flips} published views, {changed} distinct backgrounds, {frames} refreshes"
                    )
                    print(
                        f"{flips * REFRESH_HZ / frames:.2f} published FPS, {changed * REFRESH_HZ / frames:.2f} distinct FPS"
                    )
                    print(f"{changed_view*REFRESH_HZ/frames:.2f} distinct gameplay FPS including actors and weapon")
                    print(
                        f"Median gap {np.median(intervals):g} refreshes, longest {max(intervals)}"
                    )
                    for key in held:
                        gb.button_release(key)
                    gb.tick(160, False)
                    tap(gb, "start")
                    assert gb.memory[0xC196] == 1 and gb.memory[0xC1A4] == 1, (
                        "Expected Nuclear Plant"
                    )
                    return changed * REFRESH_HZ / frames
                next_page = gb.memory[0xFF40] & 8
                if page != next_page:
                    flips += 1
                    intervals.append(frames - last_flip)
                    last_flip = frames
                    current = displayed_tiles(gb)
                    changed += current != background
                    background, page = current, next_page
                if tick != word(0xC18A):
                    break
        raise RuntimeError("The controller did not reach the exit")
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument(
        "--min-fps",
        type=float,
        help="Require this average distinct background frame rate",
    )
    parser.add_argument("--start-delay", type=int, default=0, help="Extra title-screen refreshes before pressing Start")
    args = parser.parse_args()
    if args.start_delay < 0:
        parser.error("--start-delay must be nonnegative")
    fps = benchmark(args.rom, args.wad, args.start_delay)
    if args.min_fps is not None and fps < args.min_fps:
        raise SystemExit(
            f"{fps:.2f} distinct FPS is below the {args.min_fps:g} FPS target"
        )
