"""Plan the 64-cell simulation window around sight lines to raised platforms.

A 128-unit anchor can remain active for 12 fine cells in either direction.
Sample walkable viewpoints spaced 64 units apart and retain all anchors
that could own each viewpoint. The table only moves the physical window.
The cartridge still traces live walls, lifts and doors for every image.
"""
from collections import defaultdict
from itertools import product
import struct
from wall_geometry import level_chunks


def offsets(wad, mission, grid, types):
    chunks = level_chunks(wad, 1, mission)
    verts = list(struct.iter_unpack('<hh', chunks['VERTEXES']))
    ox = (min(x for x,y in verts)//16-2)*16
    oy = (max(y for x,y in verts)//16+3)*16
    heights = [(f,c) for f,c,*_ in struct.iter_unpack('<hh8s8s3h',chunks['SECTORS'])]
    heights += [(0,0)] * (256-len(heights))
    actors = [((x-ox)//16,(oy-y)//16) for x,y,_,kind,flags in
              struct.iter_unpack('<5h',chunks['THINGS'])
              if types.get(kind,255)<6 and flags & 2 and not flags & 16]
    h,w = grid.shape
    # Only block placement needs a sight estimate. Requiring a continuous
    # path to the torso avoids reserving cells for unrelated rooms.
    cells = [[heights[i] for i in row] for row in grid.tolist()]
    def clear(x,y,eye,tx,ty,target):
        dx,dy = tx-x,ty-y
        n = max(abs(dx),abs(dy))
        for i in range(1,n):
            f,c = cells[y+(dy*i+n//2)//n][x+(dx*i+n//2)//n]
            z = eye*n + (target-eye)*i
            if not f*n < z < c*n:
                return False
        return True

    # Each anchor sees a set of possible targets. Test every legal shift.
    seen = defaultdict(dict)
    for tx,ty in actors:
        floor,ceil = cells[ty][tx]
        if floor+56>ceil:
            continue
        for y in range(max(2,ty-44),min(h,ty+45),4):
            for x in range(max(2,tx-44),min(w,tx+45),4):
                f,c = cells[y][x]
                if f+56>c or not clear(x,y,f+41,tx,ty,floor+32):
                    continue
                # Anchor*8-12 <= cell <= anchor*8+11.
                for by in range((y-4)//8,(y+12)//8+1):
                    for bx in range((x-4)//8,(x+12)//8+1):
                        if 0<=bx<w//8 and 0<=by<h//8:
                            group = seen[bx,by]
                            group[tx,ty] = group.get((tx,ty),False) or floor-f>24
    result = {}
    # Keep four cells of player clearance at either travel limit. The
    # sealed ring is never treated as a usable sector. Prefer the smallest
    # move that brings the most raised targets in range, with a margin.
    for (bx,by),group in seen.items():
        local = [(x-8*bx,y-8*by,raised) for (x,y),raised in group.items()]
        def covers(x,y):
            return -31<=x<=30 and -31<=y<=30
        if not any(raised and not covers(x,y) for x,y,raised in local):
            continue
        def score(shift):
            dx,dy = shift
            gain=margin=0
            for x,y,raised in local:
                u,v = x-8*dx,y-8*dy
                if covers(u,v):
                    gain += int(raised)
                    margin += int(raised and -29<=u<=28 and -29<=v<=28)
                elif covers(x,y):
                    return (-1,0,0)
            return (gain,margin,-abs(dx)-abs(dy))
        best = max(product(range(-2,3),repeat=2),key=score)
        if score(best)[0]>score((0,0))[0]:
            assert 0 <= bx+best[0] < w//8 and 0 <= by+best[1] < h//8
            result[bx,by] = best
    return result


def write_windows(wad,engine,grids,types):
    groups=[offsets(wad,m,g,types) for m,g in enumerate(grids,1)]
    starts=[0]
    records=[]
    for group in groups:
        for (x,y),(dx,dy) in sorted(group.items(),key=lambda p:p[0][::-1]):
            assert 0 <= x < 256 and 0 <= y < 256
            records.append('{%d,%d,%d}'%(y*256+x,dx,dy))
        starts.append(len(records))
    assert len(starts)==10 and starts[-1]<65535
    (engine/'include/ledge_windows.inc').write_text(
        'static const uint16_t window_starts[]={'+','.join(map(str,starts))+'};\n'
        +'static const WindowShift window_shifts[]={\n'+',\n'.join(records)+'\n};\n')
    return groups
