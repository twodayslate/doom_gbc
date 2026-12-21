"""Check each reused shot projection against live actor records during a sustained turn."""
import argparse
import csv
import re
import struct
from pathlib import Path

from benchmark_equipment import firing_run
from benchmark_sprite_splits import Camera, Mission, Wad, encounter
from test_sprite_visibility import position


def projected(gb, reach, sine):
    gx, gy = position(gb)
    yaw = gb.memory[0xc197]
    cs, sn = sine[(yaw+64) % 256], sine[yaw]
    n = int.from_bytes(gb.memory[0xc102:0xc104], "little")
    actors = bytes(gb.memory[4, 0xd000:0xd000+6*n])
    for i, (x, y, kind, hp) in enumerate(struct.iter_unpack("<HHBB", actors)):
        if (hp >= 128 if kind == 20 else kind >= 6 or not hp):
            continue
        dx, dy = x-gx, y-gy
        if abs(dx) > reach+32 or abs(dy) > reach+32:
            continue
        radius = {3: 30, 4: 24, 20: 10}.get(kind, 20)
        depth = (dx*cs+dy*sn)//64
        side = (dy*cs-dx*sn)//64
        if -radius <= depth <= reach+radius and abs(side) <= depth//8+2*radius:
            yield (0xd000+6*i, depth, side, radius*(abs(cs)+abs(sn))//64)


def check(path, wad, timings_only):
    rom = path.read_bytes()
    if not timings_only:
        symbols = Path(str(path)+".debug/symbols.noi").read_text()
        address = int(re.search(r"^DEF _player_hitscan 0x(\w+)", symbols, re.M)[1], 16)
        bank, pc = divmod(address, 65536)
    inc = Path(__file__).resolve().parents[1] / "plugins/phobos/engine/include/sin128.inc"
    sine = tuple(map(int, re.findall(r"-?\d+", inc.read_text().split("={", 1)[1])))
    assert len(sine) == 256
    for mission in range(1, 10):
        level = Mission(rom, wad, mission)
        camera = Camera(rom, level, mission, sound=True)
        try:
            x,y,yaw = encounter(level)[2:]
            gb = camera.view(x,y,yaw,1)
            gb.memory[0xc198:0xc19a] = [3, 63]
            gb.memory[0xc19d:0xc1a0] = [200, 200, 200]
            calls = reused = total_targets = 0

            failures = []

            def check_shot():
                nonlocal calls, reused, total_targets
                calls += 1
                count, reach = struct.unpack("<HH", bytes(gb.memory[0xce8c:0xce90]))
                if reach != 2048:
                    return
                expected = list(projected(gb, reach, sine))
                assert count == len(expected), (mission, count, len(expected))
                raw = bytes(gb.memory[3, 0xa400:0xa400+8*count]) if count else b""
                actual = [row[:4] for row in struct.iter_unpack("<HhhBB", raw)]
                assert actual == expected, (mission, actual, expected)
                reused += 1
                total_targets += count

            def before_shot(_):
                try:
                    check_shot()
                except Exception as exc:
                    failures.append(exc)

            if not timings_only:
                gb.hook_register(bank, pc, before_shot, None)
            _, _, visible_fps, peripheral_fps, ammo, _ = firing_run(gb, 720)
            if failures:
                raise failures[0]
            checks = ("", "", "") if timings_only else (calls, reused, total_targets)
            yield mission, *checks, visible_fps, peripheral_fps, ammo
        finally:
            camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timings-only", action="store_true", help="Benchmark older ROMs without the projection cache")
    args = parser.parse_args()
    with args.output.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(("mission", "shots", "saved_lists_checked", "projected_targets_checked",
                      "visible_fps", "peripheral_fps", "net_ammo_spent"))
        rows = list(check(args.rom, Wad(args.wad), args.timings_only))
        if not args.timings_only:
            assert sum(r[2] for r in rows) > 0
        out.writerows(rows)
