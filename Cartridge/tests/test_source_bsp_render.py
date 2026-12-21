"""Original-linedef ray oracle for the low-resolution geometry renderer.

No production BSP traversal, transformed endpoint cache, grid lookup, projection
helper or plane table defines the reference.  Analytic original-WAD crossings
and live sector heights determine the first surface at each ray/band.
Original Doom's shared-sky and directed upper-texture rules are explicit.
Only band cores away from projected geometry transitions are scored strictly.
Actual LCD tile pixels are decoded independently; shared ink2/3 patterns remain
an explicit ambiguity, not an inferred semantic match.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw

FOCAL, HORIZON = 320/3, 56
INK_PAIRS = ((1,1),(0,1),(1,2),(1,2),(2,2),(2,3),(3,3),(0,0))
PALETTE = np.array(((32,40,48),(72,96,112),(144,168,160),(224,232,200)),np.uint8)
CASES = (
    ("entrance",1056,-3616,64,()),
    ("stairs-bottom",405,-3232,128,()),
    ("stairs-top",120,-3232,128,()),
    ("toxic-walkway",3024,-3278,28,()),
    ("door-closed",1460,-2496,0,()),
    ("door-open",1460,-2496,0,(4,)),
    ("computer",2131,-2518,220,()),
)


def original_map(path):
    raw = path.read_bytes()
    _magic,count,directory = struct.unpack_from("<4sII",raw)
    lumps = [(label.rstrip(b"\0").decode(),raw[offset:offset+size])
             for offset,size,label in struct.iter_unpack("<II8s",raw[directory:directory+16*count])]
    index = next(i for i,(label,_) in enumerate(lumps) if label=="E1M1")
    return dict(lumps[index+1:index+11])


class LinedefOracle:
    def __init__(self,chunks):
        self.vertices = list(struct.iter_unpack("<2h",chunks["VERTEXES"]))
        self.lines = list(struct.iter_unpack("<7H",chunks["LINEDEFS"]))
        self.sides = list(struct.iter_unpack("<hh8s8s8sH",chunks["SIDEDEFS"]))
        self.sectors = list(struct.iter_unpack("<hh8s8s3h",chunks["SECTORS"]))
        self.polygons = defaultdict(list)
        for line in self.lines:
            a,b,*_,right,left = line
            near = self.sides[right][-1]
            far = self.sides[left][-1] if left!=65535 else 255
            if near==far:
                continue
            self.polygons[near].append((self.vertices[a],self.vertices[b]))
            if far!=255:
                self.polygons[far].append((self.vertices[a],self.vertices[b]))

    def sector_at(self,x,y):
        owners = []
        for sector,edges in self.polygons.items():
            inside = False
            for (ax,ay),(bx,by) in edges:
                if (ay>y)!=(by>y) and x<ax+(y-ay)*(bx-ax)/(by-ay):
                    inside = not inside
            if inside:
                owners.append(sector)
        if len(owners)!=1:
            raise ValueError(("original polygon camera ownership",x,y,owners))
        return owners[0]

    def ray(self,x,y,yaw,col,heights=None):
        angle = -yaw*math.tau/256
        screen = (4+8*col-80)/80
        rx = math.cos(angle)+screen*math.sin(angle)
        ry = math.sin(angle)-screen*math.cos(angle)
        hits = []
        for line_id,line in enumerate(self.lines):
            a,b,_flags,_special,_tag,right,left = line
            ax,ay = self.vertices[a]; bx,by = self.vertices[b]
            dx,dy = bx-ax,by-ay
            denominator = rx*dy-ry*dx
            if abs(denominator)<1e-10:
                continue
            t = ((ax-x)*dy-(ay-y)*dx)/denominator
            u = ((ax-x)*ry-(ay-y)*rx)/denominator
            if t<=1e-6 or not -1e-9<=u<=1+1e-9:
                continue
            camera_cross = dx*(y-ay)-dy*(x-ax)
            near_side,far_side = (right,left) if camera_cross<=0 else (left,right)
            if near_side==65535:
                continue
            near = self.sides[near_side][-1]
            far = self.sides[far_side][-1] if far_side!=65535 else 255
            middle = self.sides[near_side][4].rstrip(b"\0") not in (b"",b"-")
            hits.append(dict(t=t,u=u,line=line_id,near=near,far=far,masked=far!=255 and middle,
                             axis=int(abs(dy)>abs(dx)),
                             has_upper=self.sides[near_side][2].rstrip(b"\0") not in (b"",b"-"),
                             near_sky=self.sectors[near][3].rstrip(b"\0")==b"F_SKY1",
                             far_sky=far!=255 and self.sectors[far][3].rstrip(b"\0")==b"F_SKY1"))
        hits.sort(key=lambda hit:(hit["t"],hit["line"]))
        owner = self.sector_at(x,y)
        height = heights if heights is not None else [(s[0],s[1]) for s in self.sectors]
        active,endpoint_tie = [],False
        for hit in hits:
            if hit["near"]!=owner:
                continue
            if hit["far"]==owner and not hit["masked"]:
                continue
            active.append(hit)
            endpoint_tie |= min(abs(hit["u"]),abs(1-hit["u"]))<1e-6
            if hit["far"]==255:
                break
            far_floor,far_ceil = height[hit["far"]]
            near_floor,near_ceil = height[owner]
            if far_ceil<=far_floor or far_ceil<=near_floor or far_floor>=near_ceil:
                break
            owner=hit["far"]
        return dict(hits=active,owner=self.sector_at(x,y),heights=height,endpoint_tie=endpoint_tie)

    @staticmethod
    def surface(ray,eye,pixel_y):
        owner,start = ray["owner"],0.0
        vertical = (HORIZON-pixel_y)/FOCAL
        for hit in ray["hits"]:
            floor,ceiling = ray["heights"][owner]
            far_floor,far_ceiling = (ray["heights"][hit["far"]]
                                     if hit["far"]!=255 else (floor,ceiling))
            closed = (hit["far"]==255 or far_ceiling<=far_floor
                      or far_ceiling<=floor or far_floor>=ceiling)
            double_sky = not closed and hit.get("near_sky",False) and hit.get("far_sky",False)
            # Original Doom R_StoreWallRange assigns worldtop=worldhigh
            # across two skies. A physical near-sector cap would wrongly
            # hide a higher adjacent outdoor volume or create a fake soffit.
            if double_sky:
                ceiling=far_ceiling
            planes = []
            if vertical:
                for kind,z in (("floor",floor),("ceiling",ceiling)):
                    t=(z-eye)/vertical
                    if start+1e-6<t<hit["t"]-1e-6:
                        planes.append((t,kind))
            if planes:
                t,kind=min(planes)
                ink = (7 if t>=512 else 1 if t>=256 else 0 if t>=128 else 2) if kind=="floor" else 0
                return dict(kind=kind,sector=owner,ink=ink,depth=t,line=-1)
            z=eye+vertical*hit["t"]
            if hit["far"]==255:
                ink=5-hit["axis"]-int(hit["t"]>=288)
                return dict(kind="wall",sector=owner,ink=ink,depth=hit["t"],line=hit["line"])
            far_floor,far_ceil=ray["heights"][hit["far"]]
            if far_ceil<=far_floor or far_ceil<=floor or far_floor>=ceiling:
                ink=5-hit["axis"]-int(hit["t"]>=288)
                return dict(kind="wall",sector=owner,ink=ink,depth=hit["t"],line=hit["line"])
            if z<far_floor:
                return dict(kind="riser",sector=owner,ink=6,depth=hit["t"],line=hit["line"])
            if z>far_ceil:
                if double_sky or not hit.get("has_upper",True):
                    # No upper column is drawn. The original ceiling plane
                    # fills this exposed band; keep the source reason visible
                    # rather than invent a physical opaque vertical wall.
                    return dict(kind="ceiling",sector=hit["far"],ink=0,depth=hit["t"],line=-1,
                                source_rule="double_sky" if double_sky else "missing_directed_upper")
                return dict(kind="soffit",sector=owner,ink=7,depth=hit["t"],line=hit["line"])
            owner,start=hit["far"],hit["t"]
        return dict(kind="unbounded",sector=owner,ink=0,depth=0,line=-1)

    @staticmethod
    def terminal(ray,eye):
        top,bottom=0.0,112.0
        owner=ray["owner"]
        for hit in ray["hits"]:
            floor,ceiling=ray["heights"][owner]
            project=lambda h: HORIZON+(eye-h)*FOCAL/hit["t"]
            if (hit["far"]!=255 and hit.get("near_sky",False) and hit.get("far_sky",False)
                    and ray["heights"][hit["far"]][1]>ray["heights"][hit["far"]][0]):
                ceiling=ray["heights"][hit["far"]][1]
            top,bottom=max(top,project(ceiling)),min(bottom,project(floor))
            if hit["far"]==255:
                return dict(depth=hit["t"],line=hit["line"],narrow=bottom-top<8)
            far_floor,far_ceil=ray["heights"][hit["far"]]
            if far_ceil<=far_floor or far_ceil<=floor or far_floor>=ceiling:
                return dict(depth=hit["t"],line=hit["line"],narrow=bottom-top<8)
            if far_ceil>=ceiling or hit.get("has_upper",True):
                top=max(top,project(far_ceil))
            bottom=min(bottom,project(far_floor))
            if top>=bottom:
                return dict(depth=hit["t"],line=hit["line"],narrow=True)
            owner=hit["far"]
        return dict(depth=0,line=-1,narrow=True)

    def reference(self,x,y,yaw,eye,heights=None):
        rays=[self.ray(x,y,yaw,col,heights) for col in range(20)]
        bands=np.zeros((20,28),np.uint8)
        core=np.zeros((20,28),bool)
        expected=[]
        for col,ray in enumerate(rays):
            column=[]
            for band in range(28):
                pixel_y=4*band+2
                center=self.surface(ray,eye,pixel_y)
                column.append(center)
                bands[col,band]=center["ink"]
                probes=[self.surface(ray,eye,pixel_y+dy) for dy in (-2.25,2.25)]
                key=lambda item:(item["kind"],item["sector"],item["line"])
                stable=all(key(p)==key(center) for p in probes)
                # Keep expected shade transitions out of strict shade checks,
                # but do not exclude ordinary walls/floors merely for distance.
                stable &= all(p["ink"]==center["ink"] for p in probes)
                core[col,band]=stable and center["kind"]!="unbounded" and not ray["endpoint_tie"]
            expected.append(column)
        return bands,core,expected,[self.terminal(ray,eye) for ray in rays],rays


def lcd_indices(gb):
    page=0x9c00 if gb.memory[0xff40]&8 else 0x9800
    result=np.zeros((112,160),np.uint8)
    for ty in range(14):
        for tx in range(20):
            tile=gb.memory[0,page+ty*32+tx]
            attr=gb.memory[1,page+ty*32+tx]
            bank=(attr>>3)&1
            address=0x8000+16*tile if gb.memory[0xff40]&16 else 0x9000+16*(tile if tile<128 else tile-256)
            raw=bytes(gb.memory[bank,address:address+16])
            for row in range(8):
                source_row=7-row if attr&64 else row
                low,high=raw[2*source_row:2*source_row+2]
                for col in range(8):
                    bit=col if attr&32 else 7-col
                    result[8*ty+row,8*tx+col]=((low>>bit)&1)|(((high>>bit)&1)<<1)
    return result


def decoded_allowsets(indices):
    values=[]
    for col in range(20):
        column=[]
        for band in range(28):
            colors=set(map(int,indices[4*band:4*band+4,8*col:8*col+8].flat))
            column.append({ink for ink,pair in enumerate(INK_PAIRS) if set(pair)==colors})
        values.append(column)
    return values


def bands_image(bands):
    pixels=np.zeros((112,160),np.uint8)
    for col in range(20):
        for band in range(28):
            pair=INK_PAIRS[int(bands[col,band])]
            for y in range(4*band,4*band+4):
                phase=0x22 if y&1 else 0x88
                for x in range(8):
                    pixels[y,8*col+x]=pair[1] if phase&(1<<(7-x)) else pair[0]
    return Image.fromarray(PALETTE[pixels])


def compare(expected,core,allowsets,depths,terminals):
    failures=[]; structural=[]; counts=Counter(); depth_failures=[]
    semantic_inks={"wall":{3,4,5},"riser":{6},"soffit":{7},"ceiling":{0},"floor":{0,1,2,7}}
    for col in range(20):
        for band in range(28):
            if not core[col,band]:
                counts["boundary_or_endpoint_excluded"]+=1
                continue
            sample=expected[col][band]
            counts["core"]+=1
            counts["core_"+sample["kind"]]+=1
            counts["ambiguous_pattern"]+=len(allowsets[col][band])>1
            if sample["ink"] not in allowsets[col][band]:
                failures.append(dict(column=col,band=band,expected=sample,actual_inks=sorted(allowsets[col][band])))
            if not semantic_inks[sample["kind"]]&allowsets[col][band]:
                structural.append(dict(column=col,band=band,expected=sample,actual_inks=sorted(allowsets[col][band])))
    for col,terminal in enumerate(terminals):
        if terminal["narrow"] or terminal["depth"]<=0:
            counts["depth_excluded"]+=1
            continue
        error=abs(depths[2*col]-terminal["depth"])
        tolerance=max(4.0,terminal["depth"]*.025)
        counts["depth_checked"]+=1
        if error>tolerance or depths[2*col]!=depths[2*col+1]:
            depth_failures.append(dict(column=col,actual=depths[2*col:2*col+2],expected=terminal,error=error,tolerance=tolerance))
    return dict(counts=dict(counts),ink_failures=failures,structural_failures=structural,depth_failures=depth_failures)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wad",type=Path,required=True)
    parser.add_argument("--rom",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--source-canvas",action="store_true")
    parser.add_argument("--canvas-address", type=lambda n:int(n,0), default=0xa800, help="Use 0xa700 for the rapid geometry canvas")
    parser.add_argument("--strict",action="store_true")
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    oracle=LinedefOracle(original_map(args.wad))
    camera=None
    if args.rom:
        from test_episode_consistency import Camera,Mission,Wad
        from test_ledge_visibility import finish_pages
        raw=args.rom.read_bytes(); mission=Mission(raw,Wad(args.wad),1)
        camera=Camera(raw,mission,1,readiness_refreshes=600)
    reports=[]
    try:
        for name,x,y,yaw,opened in CASES:
            owner=oracle.sector_at(x,y)
            heights=[list(s[:2]) for s in oracle.sectors]
            eye=heights[owner][0]+41
            if camera:
                gb=camera.view(x-mission.ox,mission.oy-y,yaw,1,geometry=True,opened=opened)
                finish_pages(gb)
                native_sectors=bytes(gb.memory[0xc500:0xc500+8*len(oracle.sectors)])
                heights=[list(struct.unpack_from("<bb",native_sectors,8*i)) for i in range(len(oracle.sectors))]
                heights=[[8*f,8*c] for f,c in heights]
                eye=struct.unpack("<b",bytes([gb.memory[0xc2d9]]))[0]*8+41
            else:
                for sector in opened:
                    heights[sector][1]=max(s[1] for s in oracle.sectors if s[0]==heights[sector][0])
            bands,core,expected,terminal,rays=oracle.reference(x,y,yaw,eye,heights)
            bands_image(bands).resize((640,448),Image.Resampling.NEAREST).save(args.out/f"{name}-reference.png")
            row=dict(case=name,pose=[x,y,yaw],eye=eye,source_owner=owner,core=int(core.sum()),
                     unsupported_masked_lines=sorted({h["line"] for ray in rays for h in ray["hits"] if h["masked"]}))
            if camera:
                indices=lcd_indices(gb); allowed=decoded_allowsets(indices)
                depths=list(struct.unpack("<40H",bytes(gb.memory[0xc1b8:0xc208])))
                row.update(compare(expected,core,allowed,depths,terminal))
                row["native_source_owner"]=gb.memory[0xc1af]
                row["readiness"]=camera.last_readiness
                actual=Image.fromarray(gb.screen.ndarray[:112,:,:3].copy())
                actual.resize((640,448),Image.Resampling.NEAREST).save(args.out/f"{name}-native.png")
                if args.source_canvas:
                    canvas=np.frombuffer(bytes(gb.memory[3,args.canvas_address:args.canvas_address+560]),np.uint8).reshape(20,28)
                    row["canvas_publication_mismatches"]=[(c,b,int(canvas[c,b]),sorted(allowed[c][b])) for c in range(20) for b in range(28) if int(canvas[c,b]) not in allowed[c][b]]
                    row["canvas_core_mismatches"]=[(c,b,int(canvas[c,b]),int(bands[c,b])) for c in range(20) for b in range(28) if core[c,b] and canvas[c,b]!=bands[c,b]]
                    np.savez_compressed(args.out/f"{name}-capture.npz",canvas=canvas,lcd=indices,reference=bands,core=core,depths=depths)
                comparison=Image.new("RGB",(1280,480),(240,240,240))
                comparison.paste(bands_image(bands).resize((640,448),Image.Resampling.NEAREST),(0,32))
                comparison.paste(actual.resize((640,448),Image.Resampling.NEAREST),(640,32))
                draw=ImageDraw.Draw(comparison)
                draw.text((8,10),f"Original linedef/plane oracle: {name}",fill=(0,0,0))
                draw.text((648,10),f"Actual native geometry: {args.rom.name}",fill=(0,0,0))
                comparison.save(args.out/f"{name}-comparison.png")
            reports.append(row)
            print(json.dumps({k:v for k,v in row.items() if k not in ("ink_failures","structural_failures","depth_failures","canvas_publication_mismatches","canvas_core_mismatches")}),flush=True)
    finally:
        if camera:
            camera.gb.stop(save=False)
    report=dict(rom=str(args.rom) if args.rom else None,rom_sha256=hashlib.sha256(args.rom.read_bytes()).hexdigest() if args.rom else None,
                reference="Original WAD directed linedefs and analytic planes with original Doom shared-sky/upper-texture rules; no BSP/grid/projection tables",cases=reports,
                limitations=["Band cores exclude2.25px transition neighborhoods and exact endpoint-tie rays.","LCD ink2 and3 have identical physical patterns; allowsets preserve ambiguity.","Masked middle transparency is unsupported by this geometric oracle; crossing lines are reported.","Fixed-camera diagnostic fixtures; this is not movement/audio/actor validation."])
    (args.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    if args.strict and any(r.get("ink_failures") or r.get("depth_failures") or r.get("canvas_core_mismatches") or r.get("canvas_publication_mismatches") for r in reports):
        raise SystemExit("Original-linedef geometry oracle found mismatches; see report.json")


if __name__=="__main__":
    main()
