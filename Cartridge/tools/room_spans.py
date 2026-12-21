"""Compile uninterrupted opaque walls of rectangular Doom sectors for the span renderer."""
import math
import struct
from collections import defaultdict

from performance_art import SHADED
from wad import name
from wall_geometry import level_chunks, used_textures

NO_WALL = (0, 0, 255, 0)
CLOSED_FROM, CLOSED_TO = 16, 32
DETAIL_PREFIXES = ("SW", "DOOR", "BIGDOOR", "STEP", "COMP", "SUPPORT", "LITE")
DETAIL_PANELS = {"STARG3", "STARTAN1", "STARTAN3"}


def room_record(lines, sector, materials, textures):
    faces = [NO_WALL] * 4
    if not lines:
        return bytes(8) + bytes(NO_WALL) * 4
    xs, ys = zip(*(point for a, b, *_ in lines for point in (a, b)))
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bounds = struct.pack("<4H", x0, x1, y0, y1)
    no_spans = bounds + bytes(NO_WALL) * 4
    if not (0 < x1 - x0 <= 508 and 0 < y1 - y0 <= 508):
        return no_spans

    # Portals, grilles and self-referencing linedefs must also lie on the
    # rectangle. The native lookup can bypass a ray only inside this boundary.
    ranges = [[] for _ in faces]
    for a, b, texture, action, other in lines:
        if a == b:
            continue
        if a[0] == b[0] and a[0] in (x0, x1):
            side = int(a[0] == x1)
            lo, hi = sorted((a[1] - y0, b[1] - y0))
        elif a[1] == b[1] and a[1] in (y0, y1):
            side = 2 + int(a[1] == y1)
            lo, hi = sorted((a[0] - x0, b[0] - x0))
        else:
            return no_spans
        ranges[side].append((lo, hi, texture, action, other))

    selected = [None] * 4
    for side, runs in enumerate(ranges):
        end = 0
        plain = []
        for lo, hi, texture, action, other in sorted(runs):
            if lo != end:
                return no_spans
            end = hi
            if other != 65535 or action or texture not in materials:
                continue
            if texture.startswith(DETAIL_PREFIXES) or texture in DETAIL_PANELS or textures[texture][0] >= 256:
                continue
            if plain and plain[-1][1:] == (lo, texture):
                plain[-1] = (plain[-1][0], hi, texture)
            else:
                plain.append((lo, hi, texture))
        if end != (y1 - y0 if side < 2 else x1 - x0):
            return no_spans
        if not plain:
            continue
        lo, hi, texture = max(plain, key=lambda run: run[1] - run[0])
        selected[side] = (lo, hi)
        vertical = side < 2
        light = sector[4]
        dim = texture in SHADED and (light < 112 or (light < 224 and not vertical))
        if texture == "BROWNGRN" and name(sector[2]) in ("FLOOR5_2", "NUKAGE3"):
            dim = vertical
        faces[side] = ((lo + 3) // 4, hi // 4, materials.index(texture), 1 + 2 * vertical - dim)

    # A closed corner requires two fully opaque rectangle sides. Their nearer
    # support-plane intersection stays on the finite rectangle. Partial runs
    # keep their angular clearance even when they happen to touch a corner:
    # extending one can otherwise expose an opening farther along its neighbor.
    corners = (((2, 0), (3, 0)), ((2, 1), (3, 1)),
               ((0, 0), (1, 0)), ((0, 1), (1, 1)))
    extents = (y1 - y0, y1 - y0, x1 - x0, x1 - x0)
    for side, run in enumerate(selected):
        if run is None:
            continue
        flags = 0
        for end, (neighbor, neighbor_end) in enumerate(corners[side]):
            other = selected[neighbor]
            if (run == (0, extents[side]) and extents[side] % 4 == 0 and
                    other == (0, extents[neighbor]) and extents[neighbor] % 4 == 0):
                flags |= CLOSED_TO if end else CLOSED_FROM
        faces[side] = (*faces[side][:3], faces[side][3] | flags)
    return bounds + bytes(value for face in faces for value in face)


def write_table(directory, symbol, bank, rows):
    contents = ",\n".join(",".join(map(str, row)) for row in rows)
    (directory / f"{symbol}.c").write_text(
        f"#pragma bank {bank}\n#include <gbdk/platform.h>\nBANKREF({symbol})\n"
        f"const uint8_t {symbol}[]={{\n{contents}\n}};\n"
    )


def write_room_spans(wad, root):
    directory = root / "plugins/phobos/engine/src/data"
    materials = used_textures(wad)
    for mission in range(1, 10):
        chunks = level_chunks(wad, 1, mission)
        vertices = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        ox = min(x for x, _ in vertices) // 16 * 16 - 32
        oy = max(y for _, y in vertices) // 16 * 16 + 48
        points = [(x - ox, oy - y) for x, y in vertices]
        sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
        sectors = struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"])
        lines = defaultdict(list)
        for a, b, _, action, _, right, left in struct.iter_unpack("<7H", chunks["LINEDEFS"]):
            for side, other in ((right, left), (left, right)):
                if side != 65535:
                    lines[sides[side][-1]].append((points[a], points[b], name(sides[side][4]), action, other))
        records = (room_record(lines[i], sector, materials, wad.textures) for i, sector in enumerate(sectors))
        write_table(directory, f"room_spans_{mission}", 449 + mission, records)

    # Full supporting-plane arcs share one 16 KiB bank. Runtime interpolates
    # adjacent distance rows and retains the nearest certified finite face.
    radial = ([min(255, round(d / max(1e-9, math.cos(a * math.tau / 256)))) for a in range(-64, 64)]
              for d in range(128))
    write_table(directory, "room_radial", 459, radial)
