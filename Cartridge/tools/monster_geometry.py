"""Build a blockmap of the original linedefs for grounded monster movement."""

import math
import struct

from wall_geometry import level_chunks

# Weapon poses occupy bank 256 and the PCM directory uses 257..273.
DIRECTORY_BANK = 274
PAGE_SIZE = 16384
MAX_RADIUS = 30


def write_monster_geometry(wad, root, combat_grids):
    from combat_maps import append_rows, clearance_rows, visibility_rows
    masks = []
    pages = [bytearray() for _ in range(9)]
    # Each 128-unit block has one pointer to its contiguous list. Share
    # identical lists, and keep every list entirely within one physical bank.
    pages.append(bytearray(b"\x00"))
    for mission in range(9):
        lumps = level_chunks(wad, 1, mission + 1)
        vertices = list(struct.iter_unpack("<hh", lumps["VERTEXES"]))
        ox = (min(x for x, _ in vertices) // 16 - 2) * 16
        oy = (max(y for _, y in vertices) // 16 + 3) * 16
        vertices = [(x - ox, oy - y) for x, y in vertices]
        width = (max(x for x, _ in vertices) // 16 + 10) // 8
        height = (max(y for _, y in vertices) // 16 + 10) // 8
        blocks = [[] for _ in range(width * height)]
        sides = [row[-1] for row in struct.iter_unpack("<hh8s8s8sH", lumps["SIDEDEFS"])]
        for a, b, flags, _, _, right, left in struct.iter_unpack(
            "<7H", lumps["LINEDEFS"]
        ):
            x, y = vertices[a]
            x2, y2 = vertices[b]
            front = sides[right]
            back = 255 if left == 65535 else sides[left]
            if (x, y) == (x2, y2) or (front == back and not flags & 3):
                continue
            dx, dy = x2 - x, y2 - y
            # A reduced normal gives exactly the same side-of-line test.
            divisor = math.gcd(dx, dy)
            nx, ny = dy // divisor, -dx // divisor
            if nx < 0:
                nx, ny = -nx, -ny
            for by in range(
                max(0, (min(y, y2) - MAX_RADIUS) // 128),
                min(height, (max(y, y2) + MAX_RADIUS) // 128 + 1),
            ):
                for bx in range(
                    max(0, (min(x, x2) - MAX_RADIUS) // 128),
                    min(width, (max(x, x2) + MAX_RADIUS) // 128 + 1),
                ):
                    # Reject blocks entirely on one side of a long diagonal.
                    side = nx * (bx * 128 + 64 - x) + ny * (by * 128 + 64 - y)
                    if abs(side) <= (64 + MAX_RADIUS) * (abs(nx) + abs(ny)):
                        # Bias by 32 so every query footprint fits in a byte.
                        # Clamped endpoints outside that window cannot overlap it.
                        bounds = (min(x,x2)-128*bx+32, max(x,x2)-128*bx+32,
                                  min(y,y2)-128*by+32, max(y,y2)-128*by+32)
                        line = struct.pack("<4B2H2h3B",
                            *(max(0,min(255,v)) for v in bounds),
                            min(x,x2), max(y,y2) if ny>0 else min(y,y2),
                            nx,ny,front,back,flags&3)
                        blocks[by * width + bx].append(line)
        shared = {(): (9, 0)}
        for lines in blocks:
            key = tuple(lines)
            if key not in shared:
                assert len(lines) * 15 <= 2048
                data = bytes([len(lines)]) + b"".join(lines)
                if len(pages[-1]) + len(data) > PAGE_SIZE:
                    pages.append(bytearray())
                shared[key] = (len(pages) - 1, len(pages[-1]))
                pages[-1].extend(data)
            page, offset = shared[key]
            pages[mission].extend(
                struct.pack("<BH", (DIRECTORY_BANK + page) & 255, 0xC000 + offset)
            )
        grid = combat_grids[mission]
        assert grid.shape == (8*height,8*width)
        masks.append(clearance_rows(blocks, width))
        append_rows(pages[mission], visibility_rows(grid, len(lumps["SECTORS"])//26))
    assert len(pages) + DIRECTORY_BANK <= 320  # Projected grille columns start in bank 320.
    for i, data in enumerate(pages):
        assert len(data) <= PAGE_SIZE
        body = "\n".join(
            ",".join(map(str, data[k : k + 40])) + "," for k in range(0, len(data), 40)
        )
        (root / "src/data" / f"monster_map{i}.c").write_text(
            f"#pragma bank {DIRECTORY_BANK + i}\n#include <stdint.h>\nconst uint8_t monster_map{i}[]={{\n{body}\n}};\n"
        )
    for path in (root / "src/data").glob("monster_map*.c"):
        if int(path.stem[11:]) >= len(pages):
            path.unlink()
    return masks
