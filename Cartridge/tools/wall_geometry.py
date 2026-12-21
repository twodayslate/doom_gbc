"""Read level lumps and collect their wall materials."""

import struct

from wad import name


def level_chunks(wad, episode, mission):
    key = f"E{episode}M{mission}"
    i = next(i for i, lump in enumerate(wad.lumps) if lump[0] == key)
    return dict(wad.lumps[i + 1:i + 11])


def thin_wall_cells(vertices, lines, grid):
    """Seal sub-cell voids between two opposed one-sided walls.

    Intersect the original walls with links between open cell centers. An
    exit and re-entry on the same link means the void fits between samples.
    Use the cell nearest the middle of that void for both physics and rays.
    """
    from collections import defaultdict
    import math

    crossings = defaultdict(list)
    for a,b,_,_,_,_,back in lines:
        if back != 65535:
            continue
        for axis in (0,1):
            u,v = vertices[a][axis],vertices[a][1-axis]
            end_u,end_v = vertices[b][axis],vertices[b][1-axis]
            for row in range(math.ceil((min(v,end_v)-8)/16),math.ceil((max(v,end_v)-8)/16)):
                crossing = u+(16*row+8-v)*(end_u-u)/(end_v-v)
                col = math.ceil((crossing-8)/16)-1
                y,x = (row,col) if axis==0 else (col,row)
                if grid[y,x] != 255 and grid[y+axis,x+1-axis] != 255:
                    crossings[axis,row,col].append((crossing, end_v>v))
    cells = set()
    for (axis,row,col),hits in crossings.items():
        hits.sort()
        for (u,forward),(v,backward) in zip(hits,hits[1:]):
            # Moving right leaves the front of a downward directed wall.
            # Moving down leaves the front of a leftward directed wall.
            if forward != (axis==0) or backward == forward:
                continue
            nearest = col+(u+v>=2*(16*col+16))
            cells.add((row,nearest) if axis==0 else (nearest,row))
    return cells


def used_textures(wad):
    textures = set()
    for i in range(1, 10):
        for side in struct.iter_unpack("<hh8s8s8sH", level_chunks(wad, 1, i)["SIDEDEFS"]):
            textures.update(name(s) for s in side[2:5] if name(s) != "-")
    return sorted(textures)


def stair_flights(lines, sides, sectors):
    """Return the foot and treads of linked STEP6 risers with continuous paving."""
    rises = set()
    for *_, right, left in lines:
        if left == 65535:
            continue
        for front, back in ((right,left), (left,right)):
            low, high = sides[front][-1], sides[back][-1]
            if (name(sides[front][3]) == "STEP6" and
                    0 < sectors[high][0] - sectors[low][0] <= 24 and
                    sectors[low][2] == sectors[high][2]):
                rises.add((low, high))
    bases = {low for low, _ in rises}
    tops = {high for _, high in rises}
    flights = [(low, high) for low, high in rises if low in tops or high in bases]
    return {s for edge in flights for s in edge}, {high for _, high in flights}


def terrain_regions(wad):
    """Conservative look-ahead bounds for static steps and moving sectors."""
    tables = []
    names = []
    for mission in range(1, 10):
        chunks = level_chunks(wad, 1, mission)
        vertices = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        ox = (min(x for x,_ in vertices)//16-2)*16
        oy = (max(y for _,y in vertices)//16+3)*16
        vertices = [(x-ox, oy-y) for x,y in vertices]
        sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
        sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
        width = (max(x for x,_ in vertices)//16+10)//8
        height = (max(y for _,y in vertices)//16+10)//8
        row_bytes = (width+7)//8
        mask = bytearray(height*row_bytes)
        boundaries = []
        up, down = {}, {}
        for a,b,_,_,_,right,left in struct.iter_unpack("<7H", chunks["LINEDEFS"]):
            if left == 65535:
                continue
            high, low = sides[right][-1], sides[left][-1]
            if sectors[high][0] < sectors[low][0]:
                high,low = low,high
            rise = sectors[high][0]-sectors[low][0]
            moving = bool(sectors[high][6] or sectors[low][6])
            if not (0 < rise <= 24 or moving):
                continue
            boundaries.append((a,b,high,low,moving))
            if rise:
                up.setdefault(low,set()).add(high)
                down.setdefault(high,set()).add(low)
        # Height ordering makes these graphs acyclic. Two shallow curbs
        # surrounding a recess keep a level horizon throughout the approach.
        highest = {i:s[0] for i,s in enumerate(sectors)}
        lowest = highest.copy()
        for i in sorted(highest,key=highest.get,reverse=True):
            highest[i] = max([highest[i]]+[highest[j] for j in up.get(i,())])
        for i in sorted(lowest,key=lowest.get):
            lowest[i] = min([lowest[i]]+[lowest[j] for j in down.get(i,())])
        for a,b,high,low,moving in boundaries:
            # The camera follows a flight. An isolated curb can still produce
            # a rendered edge, but requires no look-ahead work in the camera.
            if not moving and ((high not in up and low not in down) or highest[high]-lowest[low]<24):
                continue
            (ax,ay),(bx,by) = vertices[a],vertices[b]
            for y in range(max(0,(min(ay,by)-224)//128), min(height,(max(ay,by)+224)//128+1)):
                for x in range(max(0,(min(ax,bx)-224)//128), min(width,(max(ax,bx)+224)//128+1)):
                    mask[y*row_bytes+x//8] |= 1<<(x%8)
        key = f"terrain_{mission}"
        tables.append(f"static const uint8_t {key}[]={{"+",".join(map(str,mask))+"};")
        names.append(key)
    tables.append("static const uint8_t *const terrain_regions[]={"+",".join(names)+"};")
    return "\n".join(tables)+"\n"
