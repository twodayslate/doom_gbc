"""Preserve original sector identities, teleport destinations and scenery for Episode One."""
from pathlib import Path
import struct
from cartridge_art import metasprite, screen
from PIL import Image
from wall_geometry import level_chunks

# Extra scenery IDs and original Doom sprite names. Existing Thing indices
# stay stable so that object references and the monster simulation keep working.
DECOR = {34: 38, 35: 39, 46: 40, 12: 33}
PATCHES = ["CANDA0","CBRAA0","TREDA0"] + ["TFOG"+c+"0" for c in "ABCDEFGHIJ"]
FIRST_BANK = 401


def donut_targets(level):
    """Return the exact ordered-adjacency targets used by native donuts."""
    sides = [v[-1] for v in struct.iter_unpack('<hh8s8s8sH', level['SIDEDEFS'])]
    lines = list(struct.iter_unpack('<7H', level['LINEDEFS']))
    sectors = list(struct.iter_unpack('<hh8s8s3h', level['SECTORS']))
    edges = [[] for _ in sectors]
    for _a, _b, _flags, _special, _tag, right, left in lines:
        front, back = sides[right], sides[left] if left != 65535 else 255
        edges[front].append((front, back))
        if back != 255 and back != front:
            edges[back].append((front, back))
    result = []
    for tag in {tag for _a, _b, _flags, special, tag, _r, _l in lines if special == 9}:
        for sector, row in enumerate(sectors):
            if row[6] != tag:
                continue
            a, b = edges[sector][0]
            ring = b if a == sector else a
            outer = next(b for a, b in edges[ring] if b not in (255, sector))
            result.append((sector, ring, outer))
    return result

def write_interactions(wad, engine):
    blob = bytearray()
    def put(data):
        offset = len(blob)
        if offset%16384 + len(data) > 16384:
            blob.extend(bytes(16384-offset%16384))
            offset = len(blob)
        assert len(data) <= 16384
        blob.extend(data)
        return "{%d,(const uint8_t *)0x%04x}"%(FIRST_BANK+offset//16384-256,0xc000+offset%16384)
    roots, destinations, additions, starts = [], [], [], []
    adjacency, donuts = [], []
    for number in range(1,10):
        level = level_chunks(wad,1,number)
        verts = list(struct.iter_unpack("<2h",level["VERTEXES"]))
        ox = (min(x for x,_ in verts)//16-2)*16
        oy = (max(y for _,y in verts)//16+3)*16
        sides = [v[-1] for v in struct.iter_unpack("<hh8s8s8sH",level["SIDEDEFS"])]
        lines = list(struct.iter_unpack("<7H",level["LINEDEFS"]))
        edges = [[] for _ in range(len(level["SECTORS"])//26)]
        for _,_,_,_,_,r,l in lines:
            front = sides[r]
            edges[front].append((front,sides[l] if l!=65535 else 255))
            if l!=65535 and sides[l]!=front: edges[sides[l]].append((front,sides[l]))
        pointers, values = [], bytearray()
        for sec,lines_at in enumerate(edges):
            near = list(dict.fromkeys(b if a==sec else a for a,b in lines_at if b!=255 and a!=b))
            assert len(near)<=64
            pointers.append(len(values))
            values.extend([len(near),*near])
        adjacency.append((put(struct.pack("<"+"H"*len(pointers),*pointers)),put(values)))
        segs = list(struct.iter_unpack("<6H",level["SEGS"]))
        sectors = list(struct.iter_unpack("<hh8s8s3h",level["SECTORS"]))
        assert len(sectors) <= 250, "fixed RAM after the sector table"
        donuts.extend((number-1, *target) for target in donut_targets(level))
        leaves = [sides[lines[segs[first][3]][5+segs[first][4]]] for _,first in struct.iter_unpack("<2H",level["SSECTORS"])]
        nodes = list(struct.iter_unpack("<12h2H",level["NODES"]))
        # Hearing, collision and special floors all need the original sector.
        # Collapse only branches whose leaves have the same sector ID.
        refs, packed = [], bytearray()
        def child(idx):
            if idx < 32768: return refs[idx]
            sec = leaves[idx&32767]
            return 32768 + sec
        for x,y,dx,dy,*_,r,l in nodes:
            r,l = child(r),child(l)
            if r == l:
                refs.append(r)
            else:
                refs.append(len(packed))
                packed.extend(struct.pack("<4h2H",x-ox,oy-y,dx,dy,r,l))
        roots.append("{%s,%d}"%(put(packed),refs[-1]))
        starts.append(len(additions))
        for x,y,a,t,f in struct.iter_unpack("<5h",level["THINGS"]):
            if not f&2 or f&16: continue
            if t in DECOR: additions.append((x-ox,oy-y,DECOR[t],0))
            if t == 14:
                node = len(nodes)-1
                while node < 32768:
                    nx,ny,dx,dy,*_,r,l = nodes[node]
                    if not dx: side = dy>0 if x<=nx else dy<0
                    elif not dy: side = dx<0 if y<=ny else dx>0
                    else: side = (y-ny)*dx >= (x-nx)*dy
                    node = l if side else r
                sec = leaves[node&32767]
                destinations.append((number-1,sectors[sec][6],sec,x-ox,oy-y,(-(a//45)*32)&255))
    assert len(donuts) == 1
    starts.append(len(additions))
    images, shapes = [], []
    for patch in PATCHES:
        im = wad.patch(patch)
        for h in (12,22,36,48):
            sprite = metasprite(im, max(2,min(48,round(h*im.height/24))),40)
            images.append(put(sprite))
            shapes.append(sprite[0]*16+sprite[1])
    finale = put(screen(wad.patch("HELP2").convert("RGB").resize((160,144),Image.Resampling.BOX)))
    assert FIRST_BANK+(len(blob)-1)//16384 < 416
    for i,start in enumerate(range(0,len(blob),16384)):
        values = blob[start:start+16384]
        src = "#pragma bank %d\n#include <stdint.h>\nconst uint8_t interactions%d[]={\n"%(FIRST_BANK+i,i)
        src += "\n".join(",".join(map(str,values[k:k+32]))+"," for k in range(0,len(values),32))
        (engine/f"src/data/interactions{i}.c").write_text(src+"\n};\n")
    def array(ctype, name, records):
        return "static const "+ctype+" "+name+"[]={"+",".join(records)+"};\n"
    def rows(values): return ["{"+",".join(map(str,row))+"}" for row in values]
    data = "static const Rom finale = "+finale+";\n"
    data += array("SectorTree","trees",roots)
    data += array("Neighbors","neighbors",["{"+a+","+b+"}" for a,b in adjacency])
    data += array("Donut","donuts",rows(donuts))
    data += array("Teleport","destinations",rows(sorted(destinations,key=lambda t:(t[0],t[2]))))
    data += array("Thing","decor",rows(additions))+array("uint8_t","decor_start",map(str,starts))
    data += array("Rom","pictures",images)+array("uint8_t","shapes",map(str,shapes))
    (engine/"include/interactions.inc").write_text(data)

if __name__ == "__main__":
    import sys
    from wad import Wad
    write_interactions(Wad(sys.argv[1]),Path(__file__).resolve().parents[1]/"plugins/phobos/engine")
