"""Index distant, potentially visible door faces by a 128-unit camera cell."""
import math
import struct
import numpy as np
from wad import name
from wall_geometry import level_chunks


def probe_table(wad):
    declarations, maps, widths, offsets, points = [], [], [], [], []
    samples = []
    for mission in range(1, 10):
        lumps = level_chunks(wad, 1, mission)
        v = np.array(list(struct.iter_unpack("<hh", lumps["VERTEXES"])), dtype=int)
        v[:, 0] -= (v[:, 0].min()//16-2)*16
        v[:, 1] = (v[:, 1].max()//16+3)*16-v[:, 1]
        sides = list(struct.iter_unpack("<hh8s8s8sH", lumps["SIDEDEFS"]))
        sectors = list(struct.iter_unpack("<hh8s8shhh", lumps["SECTORS"]))
        solids, doors = [], []
        for a,b,flags,special,tag,right,left in struct.iter_unpack("<7H", lumps["LINEDEFS"]):
            if left == 65535:
                solids.append((a,b))
                continue
            for near, far in ((right,left),(left,right)):
                fs = sectors[sides[near][-1]]
                bs = sectors[sides[far][-1]]
                if fs[1]>fs[0] and bs[0]==bs[1] and name(sides[near][2]).startswith(("BIGDOOR","DOOR","EXITDOOR")):
                    doors.append((a,b,near==right))
        # Visibility here only selects an extra ray. The live fine/coarse
        # geometry decides what that ray hits, including moving doors.
        a, b = (v[np.asarray(solids)[:,i]] for i in (0,1))
        wx, wy = a.T
        vx, vy = (b-a).T
        w,h = (v.max(axis=0)//16+3+7)//8
        xx,yy = np.meshgrid(np.arange(w)*128+64,np.arange(h)*128+64)
        best = np.full((h,w), 1e8)
        ids = np.zeros((h,w),np.uint8)
        offsets.append(len(points))
        for i,(ia,ib,right) in enumerate(doors):
            da,db = v[ia],v[ib]
            mid=(da+db)//2
            delta=db-da
            points.append((*mid, *(delta//2)))
            dx,dy=mid[0]-xx,mid[1]-yy
            d2=dx*dx+dy*dy
            front=(dx*delta[1]-dy*delta[0])*(1 if right else -1)
            for y,x in zip(*np.where((front>0)&(d2>160**2)&(d2<1250**2)&(d2<best))):
                sx,sy=xx[y,x],yy[y,x]
                rx,ry=mid[0]-sx,mid[1]-sy
                den=rx*vy-ry*vx
                t=(wx-sx)*vy-(wy-sy)*vx
                u=(wx-sx)*ry-(wy-sy)*rx
                sign=np.sign(den)
                if np.any((t*sign>0)&(t*sign<abs(den))&(u*sign>0)&(u*sign<abs(den))):
                    continue
                best[y,x]=d2[y,x]
                ids[y,x]=i+1
        assert len(doors)<32
        for i,(ia,ib,_) in enumerate(doors):
            mid=(v[ia]+v[ib])//2
            octant=np.floor(np.arctan2(mid[1]-yy,mid[0]-xx)*4/math.pi+.5).astype(int)&7
            valid=ids==i+1
            ids[valid]|=(octant[valid]<<5).astype(np.uint8)
        maps.append(len(samples))
        samples.extend(ids.flat)
        widths.append(w)
    def arr(t,n,items):
        return f"static const {t} {n}[]={{"+",".join(map(str,items))+"};"
    def bearings(centers):
        return [round(math.atan((x-80)/80)*256/math.tau) for x in centers]
    declarations.extend([arr("uint8_t","probe_reverse",[int(f"{n:08b}"[::-1],2) for n in range(256)]),
                         arr("int8_t","probe_angle",bearings(range(2,160,4))),
                         arr("int8_t","probe_center",bearings(range(4,160,8)))])
    assert len(samples) <= 16384
    data = "const uint8_t door_probe_pixels[]={" + ",".join(map(str,samples)) + "};"
    return "\n".join(["#ifdef DOOR_PROBE_STORAGE", data, "#else"] + declarations + [arr("uint16_t","probe_maps",maps),
        arr("uint8_t","probe_width",widths),arr("uint16_t","probe_offsets",offsets),
        arr("DoorFace","probe_faces",["{"+",".join(map(str,p))+"}" for p in points]), "#endif"])+"\n"


def angle_table():
    def arr(t,n,items):
        return f"static const {t} {n}[]={{"+",".join(map(str,items))+"};"
    declarations=[]
    # Absolute bearing for deltas in sixteen-unit blocks. At the minimum
    # probe range use eight-unit blocks to retain the same angular accuracy.
    declarations.extend([arr("uint8_t","probe_quadrant",[round(math.atan2(y,x)*256/math.tau)
                          for y in range(64) for x in range(64)]),
                         arr("int16_t","probe_screen",[round(80+80*math.tan(a*math.tau/256))
                          for a in range(-42,43)])])
    return "\n".join(declarations)+"\n"


def shade_table(palette_blob):
    """Nearest native shade for the other half of a split-palette wall tile."""
    colors=np.frombuffer(palette_blob[128:],"<u2").reshape(-1,8,4)
    rgb=np.stack([(colors>>shift)&31 for shift in (0,5,10)],axis=-1).astype(int)
    codes=[]
    for ramp in rgb:
        for source in ramp:
            for target in ramp:
                distance=((source[:,None,:]-target[None,:,:])**2*[2,4,1]).sum(axis=2)
                mapping=distance.argmin(axis=1)
                codes.append(sum(int(x)<<(2*i) for i,x in enumerate(mapping)))
    return "static const uint8_t door_shades[]={"+",".join(map(str,codes))+"};\n"

def billboard_shades(palette_blob):
    """Shade indices for mixing a lit BG tile with the active OBJ colors."""
    def unpack(buffer):
        colors = np.frombuffer(buffer, "<u2").reshape(-1, 4)
        return np.stack([(colors >> shift) & 31 for shift in (0, 5, 10)], axis=-1).astype(int)

    obj = unpack(palette_blob[64:128])
    obj[:, 0] = [3, 3, 3]
    levels = unpack(palette_blob[128:]).reshape(-1, 8, 4, 3)
    def table(name, sources, targets):
        data = []
        for foreground, background in zip(sources, targets):
            for source in foreground:
                for target in background:
                    error = ((source[:, None, :] - target[None, :, :]) ** 2 * [2, 4, 1]).sum(axis=2)
                    data.append(sum(int(v) << (2*i) for i, v in enumerate(error.argmin(axis=1))))
        return f"static const uint8_t {name}[]={{" + ",".join(map(str, data)) + "};\n"
    sprites = [obj] * len(levels)
    return table("bg_to_obj", levels, sprites) + table("obj_to_bg", sprites, levels)
