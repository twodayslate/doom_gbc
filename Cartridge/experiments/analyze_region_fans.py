"""Measure potential same-sector camera regions for a direct opaque-wall fan.

This performs an exact offline geometry analysis. It does not alter the game,
generate native renderer assets, or measure frame rate.
"""

import argparse
import csv
import struct
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from room_spans import DETAIL_PANELS, DETAIL_PREFIXES, room_record
from wad import Wad, name
from wall_geometry import level_chunks, used_textures


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def convex_hull(points):
    points = sorted(set(points))
    lower, upper = [], []
    for point in points:
        while len(lower) > 1 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) > 1 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def inside_sector(point, lines):
    """Even-odd boundary classification, using exact intersection coordinates."""
    x, y = point
    odd = False
    for a, b, *_ in lines:
        if (a[1] > y) != (b[1] > y):
            crossing = Fraction((b[0] - a[0]) * (y - a[1]), b[1] - a[1]) + a[0]
            if x < crossing:
                odd = not odd
    return odd


def segment_enters_hull(a, b, hull):
    """Clip a boundary segment to the convex hull and test its open interior.

    A boundary lying on the hull edge is allowed. A boundary crossing or
    enclosed by the hull rejects it, including internal sector boundaries.
    """
    lower, upper = Fraction(0), Fraction(1)
    for i, vertex in enumerate(hull):
        next_vertex = hull[(i + 1) % len(hull)]
        start = cross(vertex, next_vertex, a)
        delta = cross(vertex, next_vertex, b) - start
        if delta > 0:
            lower = max(lower, Fraction(-start, delta))
        elif delta < 0:
            upper = min(upper, Fraction(-start, delta))
        elif start < 0:
            return False
        if upper <= lower:
            return False
    t = (lower + upper) / 2
    point = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return all(cross(hull[i], hull[(i + 1) % len(hull)], point) > 0
               for i in range(len(hull)))


def contained_in_sector(hull, lines):
    center = (Fraction(sum(p[0] for p in hull), len(hull)),
              Fraction(sum(p[1] for p in hull), len(hull)))
    if not inside_sector(center, lines):
        return False
    return not any(segment_enters_hull(a, b, hull) for a, b, *_ in lines)


def read_boundaries(wad, mission):
    chunks = level_chunks(wad, 1, mission)
    vertices = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
    ox = min(x for x, _ in vertices) // 16 * 16 - 32
    oy = max(y for _, y in vertices) // 16 * 16 + 48
    vertices = [(x - ox, oy - y) for x, y in vertices]
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    boundaries = defaultdict(list)
    for ai, bi, _, action, _, right, left in struct.iter_unpack("<7H", chunks["LINEDEFS"]):
        for si, other, a, b in ((right, left, vertices[ai], vertices[bi]),
                                (left, right, vertices[bi], vertices[ai])):
            if si != 65535 and a != b:
                boundaries[sides[si][-1]].append((a, b, name(sides[si][4]), action, other))
    return sectors, boundaries


def eligible_walls(lines, materials, textures):
    for a, b, texture, action, other in lines:
        if ((a[0] != b[0] and a[1] != b[1]) or other != 65535 or action
                or texture not in materials or texture.startswith(DETAIL_PREFIXES)
                or texture in DETAIL_PANELS or textures[texture][0] >= 256):
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        plane = a[0] if dy else a[1]
        if plane % 16:
            continue
        span = abs(dx) + abs(dy)
        if span > 16:
            yield span, a, b, texture


def analyze(wad):
    materials = used_textures(wad)
    rows, regions = [], []
    for mission in range(1, 10):
        sectors, boundaries = read_boundaries(wad, mission)
        for sector_id, sector in enumerate(sectors):
            lines = boundaries[sector_id]
            current = room_record(lines, sector, materials, wad.textures)
            current_active = any(current[8 + 4 * j + 2] != 255 for j in range(4))
            sources = sorted(eligible_walls(lines, materials, wad.textures), reverse=True)
            area = count = 0
            if sources:
                xs = sorted({p[0] for a, b, *_ in lines for p in (a, b)})
                ys = sorted({p[1] for a, b, *_ in lines for p in (a, b)})
                for xa, xb in zip(xs, xs[1:]):
                    for ya, yb in zip(ys, ys[1:]):
                        if xb - xa < 8 or yb - ya < 8:
                            continue
                        rectangle = [(xa, ya), (xb, ya), (xb, yb), (xa, yb)]
                        if not contained_in_sector(rectangle, lines):
                            continue
                        found = sum(contained_in_sector(convex_hull(rectangle + [a, b]), lines)
                                    for _, a, b, _ in sources)
                        if found:
                            count += 1
                            area += (xb - xa) * (yb - ya)
                            regions.append((mission, sector_id, xa, xb, ya, yb, found))
            rows.append((mission, sector_id, int(current_active), count, area))
        mission_rows = [row for row in rows if row[0] == mission]
        print("mission", mission, "sectors", len(mission_rows),
              "old", sum(row[2] for row in mission_rows),
              "candidate_sectors", sum(row[3] > 0 for row in mission_rows),
              "added_sectors", sum(row[3] > 0 and not row[2] for row in mission_rows),
              "regions", sum(row[3] for row in mission_rows), flush=True)
    return rows, regions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows, regions = analyze(Wad(args.wad))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as stream:
        output = csv.writer(stream)
        output.writerow(("mission", "sector", "old", "regions", "coverage_area"))
        output.writerows(rows)
    details = args.output.with_name(args.output.stem + "-regions.csv")
    with details.open("w", newline="") as stream:
        output = csv.writer(stream)
        output.writerow(("mission", "sector", "x0", "x1", "y0", "y1", "walls"))
        output.writerows(regions)


if __name__ == "__main__":
    main()
