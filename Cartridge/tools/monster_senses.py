"""Pack spawn headings and the sector connections used by Doom's P_NoiseAlert."""
import struct
from wall_geometry import level_chunks


def write_monster_senses(wad, root, types, masks):
    from combat_maps import append_rows
    for mission in range(9):
        lumps = level_chunks(wad, 1, mission + 1)
        sectors = len(lumps["SECTORS"]) // 26
        sides = [s[-1] for s in struct.iter_unpack("<hh8s8s8sH", lumps["SIDEDEFS"])]
        verts=list(struct.iter_unpack("<hh",lumps["VERTEXES"]))
        ox=(min(x for x,_ in verts)//16-2)*16
        oy=(max(y for _,y in verts)//16+3)*16
        bounds=[[] for _ in range(sectors)]
        edges = [dict() for _ in range(sectors)]
        for va, vb, flags, _, _, right, left in struct.iter_unpack("<7H", lumps["LINEDEFS"]):
            for side in (right,left):
                if side!=65535: bounds[sides[side]].extend((verts[va],verts[vb]))
            if left == 65535 or right == 65535 or not flags & 4:
                continue
            a, b = sides[right], sides[left]
            if a == b:
                continue
            blocked = int(bool(flags & 64))
            for x, y in ((a, b), (b, a)):
                edges[x][y] = min(edges[x].get(y, 1), blocked)
        headings = []
        solid_count=0
        for _, _, angle, kind, flags in struct.iter_unpack("<5h", lumps["THINGS"]):
            if not flags & 2 or flags & 16: continue
            if kind in types and (types[kind]<6 or types[kind] in (20,21,27)) or kind in (2034,2038,85,86):
                solid_count+=1
            if kind in types and types[kind] < 6:
                headings.append(((-angle // 45) % 8) | (flags & 8))
        assert solid_count<=307 and len(headings)<=128
        data = bytearray(headings).ljust(128 + 2 * sectors, b"\0")
        for i, row in enumerate(edges):
            struct.pack_into("<H", data, 128 + 2*i, len(data))
            data.append(len(row))
            for target, blocked in sorted(row.items()):
                data.extend((target, blocked))
        # Sector sound origins are the centers of the original linedef bounds.
        # Store the table directly after the adjacency.
        centers=len(data)
        for points in bounds:
            xx,yy=zip(*(points or [(ox,oy)]))
            data.extend(struct.pack("<HH",(min(xx)+max(xx))//2-ox,oy-(min(yy)+max(yy))//2))
        # Offset lives at the end of the fixed-size spawn heading directory.
        assert len(headings)<=126
        struct.pack_into("<H",data,126,centers)
        append_rows(data, masks[mission])
        rows = [",".join(map(str, data[i:i+32])) + "," for i in range(0, len(data), 32)]
        path = root / "src/data" / f"senses{mission}.c"
        path.write_text(f"#pragma bank {440 + mission}\n#include <stdint.h>\n"
                        f"const uint8_t senses{mission}[]={{\n" + "\n".join(rows) + "\n};\n")
