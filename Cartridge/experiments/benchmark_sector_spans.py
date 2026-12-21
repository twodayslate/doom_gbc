"""Measure complete LCD playfield changes while turning in the episode's original rooms."""
import argparse
import csv
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from benchmark_live_turns import measure
from test_episode_consistency import Camera, Mission, Wad


def cameras(level, number, rom, room_table):
    offset = level.spawn[0] * 16384 + level.spawn[1]
    x, y, yaw = struct.unpack_from("<HHB", rom, offset)
    for direction in ("right", "left"):
        yield "start", int(level.grid[y // 16, x // 16]), x, y, yaw, direction
    for sector, (floor, ceiling, *_) in enumerate(level.native):
        start = (449 + number) * 16384 + 24 * sector
        x0, x1, y0, y1 = struct.unpack_from("<4H", room_table, start)
        faces = struct.iter_unpack("4B", room_table[start + 8:start + 24])
        lengths = [(end - begin) * 4 for begin, end, material, _ in faces if material != 255]
        dx, dy = x1 - x0, y1 - y0
        if len(lengths) < 2 or min(dx, dy) < 64 or sum(lengths) < dx + dy:
            continue
        x, y = (x0 + x1) // 2, (y0 + y1) // 2
        if ceiling - floor >= 7 and level.grid[y // 16, x // 16] == sector:
            yield "plain room", sector, x, y, 32, "right"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, nargs="+", required=True)
    parser.add_argument("--room-table-rom", type=Path, required=True,
                        help="A sector-span ROM containing the episode's nine wall directories.")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refreshes", type=int, default=360)
    parser.add_argument("--missions", type=int, nargs="+", choices=range(1, 10), default=range(1, 10))
    parser.add_argument("--starts-only", action="store_true")
    args = parser.parse_args()
    wad = Wad(args.wad)
    table = args.room_table_rom.read_bytes()
    with args.output.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(("rom", "mission", "camera", "sector", "x", "y", "yaw", "direction",
                      "refreshes", "world_flips", "distinct_frames", "visible_fps", "longest_hold", "status"))
        for path in args.rom:
            data = path.read_bytes()
            for n in args.missions:
                level = Mission(data, wad, n)
                for kind, sector, x, y, yaw, direction in cameras(level, n, data, table):
                    if args.starts_only and kind != "start":
                        continue
                    cam = Camera(data, level, n, sound=True)
                    try:
                        gb = cam.view(x, y, yaw, 1)
                        gb.tick(90, True, True)
                        result = (*measure(gb, direction, args.refreshes), "complete")
                    except RuntimeError as error:
                        if str(error) != "Left gameplay during a turn":
                            raise
                        result = ("", "", "", "", "left gameplay")
                    finally:
                        cam.gb.stop(save=False)
                    out.writerow((path.stem, n, kind, sector, x + level.ox, level.oy - y, yaw, direction,
                                  args.refreshes, *result))
                    f.flush()


if __name__ == "__main__":
    main()
