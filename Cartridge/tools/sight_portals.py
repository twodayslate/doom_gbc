"""Optical sector samples along impassable, open two-sided linedefs."""
import math
import struct
import numpy as np
from wall_geometry import level_chunks


def sight_cells(wad, mission):
    chunks = level_chunks(wad, 1, mission)
    verts = list(struct.iter_unpack('<2h', chunks['VERTEXES']))
    ox = (min(x for x,y in verts)//16-2)*16
    oy = (max(y for x,y in verts)//16+3)*16
    lines = list(struct.iter_unpack('<7H',chunks['LINEDEFS']))
    sides = list(struct.iter_unpack('<hh8s8s8sH',chunks['SIDEDEFS']))
    nodes = list(struct.iter_unpack('<12h2H',chunks['NODES']))
    segs = list(struct.iter_unpack('<6H',chunks['SEGS']))
    leaves = [sides[lines[segs[first][3]][5+segs[first][4]]][-1]
              for _,first in struct.iter_unpack('<2H',chunks['SSECTORS'])]
    def sector_at(x,y):
        node = len(nodes)-1
        while not node & 0x8000:
            nx,ny,dx,dy,*_,right,left = nodes[node]
            node = left if (x-nx)*dy <= (y-ny)*dx else right
        return leaves[node&0x7fff]
    transparent, opaque = {}, set()
    for a,b,flags,_,_,right,left in lines:
        front = sides[right]
        if left != 65535 and not flags & 1:
            continue
        ax,ay = verts[a]; bx,by = verts[b]
        length = math.hypot(bx-ax,by-ay)
        if length <= 10: continue
        t=np.arange(0,1.00001,1/max(1,math.ceil(length/5)))
        xs=((ax-ox+t*(bx-ax))//16).astype(int)
        ys=((oy-ay+t*(ay-by))//16).astype(int)
        cells=set(zip(xs,ys))
        mids=[] if left==65535 else [s[4].rstrip(b'\0').decode() for s in (front,sides[left])]
        if left == 65535 or any(m!='-' and wad.texture(m,alpha=True).getchannel('A').getextrema()[0]==255 for m in mids):
            opaque.update(cells)
            continue
        if not any(v.rstrip(b'\0') != b'-' for side in (front,sides[left]) for v in side[2:5]):
            continue
        for x,y in cells:
            sector=sector_at(ox+x*16+8,oy-y*16-8)
            if sector in (front[-1],sides[left][-1]):
                transparent[x,y]=sector
    return sorted((y,x,s) for (x,y),s in transparent.items() if (x,y) not in opaque)


def write_sight_portals(wad,engine,canonical_maps):
    groups=[sight_cells(wad,m) for m in range(1,10)]
    # The hot swap loop uses an eight-bit count. Bound every possible 64x64
    # cache placement, including windows whose origin lies outside the map.
    for cells in filter(None, groups):
        grid=np.zeros((max(y for y,x,s in cells)+1,max(x for y,x,s in cells)+1),np.int32)
        for y,x,s in cells: grid[y,x]=1
        sums=np.pad(grid,64).cumsum(0).cumsum(1)
        assert (sums[64:,64:]+sums[:-64,:-64]-sums[:-64,64:]-sums[64:,:-64]).max() <= 255
    text=[]; starts=[0]
    # Only the optical pass reads these IDs. Physical sectors stay unchanged.
    assert len(canonical_maps)==len(groups)
    for cells,aliases in zip(groups,canonical_maps):
        starts.append(starts[-1]+len(cells))
        text.extend('{%d,%d,%d}'%(y,x,aliases[sector]) for y,x,sector in cells)
    assert starts[-1]<65535
    # Full world cell coordinates can exceed one byte in the largest maps.
    (engine/'include/sight_portals.inc').write_text(
        'static const uint16_t starts[]={'+','.join(map(str,starts))+'};\n'
        +'static const SightCell cells[]={\n'+',\n'.join(text)+'\n};\n')
