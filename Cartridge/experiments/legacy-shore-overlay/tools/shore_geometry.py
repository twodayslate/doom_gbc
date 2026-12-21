"""Retain every original Doom boundary between the dry path and hazard floor."""
import math
import struct

from wad import name
from wall_geometry import level_chunks


def shoreline_index(wad):
    segments, offsets, counts, drops = [], [], [], []
    for mission in range(1, 10):
        lumps = level_chunks(wad, 1, mission)
        vertices = list(struct.iter_unpack("<hh", lumps["VERTEXES"]))
        ox = (min(x for x, _ in vertices)//16-2)*16
        oy = (max(y for _, y in vertices)//16+3)*16
        vertices = [(x-ox, oy-y) for x, y in vertices]
        sides = list(struct.iter_unpack("<hh8s8s8sH", lumps["SIDEDEFS"]))
        sectors = list(struct.iter_unpack("<hh8s8shhh", lumps["SECTORS"]))
        lines, level_drops = [], set()
        for a, b, _, _, _, rt, lt in struct.iter_unpack("<7H", lumps["LINEDEFS"]):
            if lt == 65535:
                continue
            sr, sl = sides[rt][-1], sides[lt][-1]
            for dry, wet, va, vb in ((sr, sl, a, b), (sl, sr, b, a)):
                if (name(sectors[dry][2]) == "FLOOR5_2" and
                        name(sectors[wet][2]).startswith(("NUK", "SLIME"))):
                    level_drops.add(sectors[dry][0]-sectors[wet][0])
                    ax, ay = vertices[va]
                    bx, by = vertices[vb]
                    divisor = math.gcd(bx-ax, by-ay)
                    lines.append((ax, ay, bx, by, (ay-by)//divisor, (bx-ax)//divisor, dry))
        # The native pass reserves ten SRAM raster rows. Do not silently
        # truncate newly imported geometry to a single preferred boundary.
        assert len(lines) <= 10, (mission, len(lines))
        assert all(-128 <= n <= 127 for line in lines for n in line[4:6])
        assert len({sectors[line[6]][0] for line in lines}) <= 1
        assert len(level_drops)<=1, (mission,level_drops)
        drops.append(next(iter(level_drops),0))
        offsets.append(len(segments))
        counts.append(len(lines))
        segments.extend(lines)
    return ("#ifdef SHORE_RISER_FAR\n"
            +"const uint8_t shoreRiserBottom[][56]={"
            +",".join("{"+",".join(str(min(112,56+(y-56)*(41+drop)//41)) for y in range(56,112))+"}" for drop in drops)+"};\n"
            +"#else\n"
            +"static const uint16_t shoreOffset[]={"+",".join(map(str, offsets))+"};\n"
            +"static const uint8_t shoreCount[]={"+",".join(map(str, counts))+"};\n"
            +"static const Shore shoreLines[]={"
            +",".join("{"+",".join(map(str, line))+"}" for line in segments)+"};\n"
            +"static const uint16_t shoreClipDepth[]={"
            +",".join(str(4373//q) if q else "65535" for q in range(58))+"};\n"
            +"static const uint8_t shoreDrop[]={"+",".join(map(str,drops))+"};\n"
            +"#endif\n")
