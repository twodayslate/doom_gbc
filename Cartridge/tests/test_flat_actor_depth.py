"""Measure projected OBJ silhouettes against source-patch dimensions and anchors."""
import argparse
import io
import struct
from pathlib import Path
import numpy as np
from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_sprite_visibility import place_actors, set_thinker, world_pixels
from cartridge_art import world_patch_groups
from episode_pickups import ITEMS
from interaction_data import PATCHES


def run(rom,wad):
    data=rom.read_bytes()
    m=Mission(data,wad,1); cam=Camera(data,m,1)
    groups,items=world_patch_groups()
    objects=items+list(ITEMS.values())+PATCHES
    errors=[]
    try:
        for mode in (1,3):
            g=cam.view(1056-m.ox,m.oy+3616,192,mode)
            for i in range(len(m.actors)): g.memory[4,0xd004+i*6]=255
            state=io.BytesIO();g.save_state(state)
            for kind in [0,1,2,3,4,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,27,28,33,34,35,36,37,38,39,40]:
                # Keep these scale samples on the same clear floor as the camera.
                # The recessed barrel and stairwell tests exercise cropped poses.
                for distance in (132,184,202):
                    state.seek(0);g.load_state(state)
                    # Use original floor placement and the same world projection as play.
                    place_actors(g,[(0,-distance,kind,20 if kind<6 else 0)])
                    if kind < 6:
                        set_thinker(g, 0)
                    g.memory[0xc1a6]=1
                    for _ in range(45):
                        g.memory[0xc283:0xc285]=[1,0];g.tick(1,True)
                    _,z,x,k,pose,fl=struct.unpack('<HHhBBb',bytes(g.memory[0xc208:0xc211]))
                    assert (k,z)==(kind,distance),(kind,distance,k,z)
                    name=groups[k][0]+groups[k][pose+1] if k<6 else objects[k-6]
                    if name not in wad.data: name=next(key for key in wad.data if key.startswith(name[:4]))
                    w,h,left,top=struct.unpack_from('<4h',wad.data[name])
                    px=world_pixels(g)
                    if not px: continue  # Large objects use software. Other regressions exercise that path.
                    pixels=set.union(*px.values());xs,ys=zip(*pixels)
                    eye_y=56+(m.native[g.memory[0xc1af]][0]-fl)*8*107/z+41*107/z
                    want=(x-left*80/z,eye_y-top*107/z,x+(w-left)*80/z,eye_y+(h-top)*107/z)
                    actual=(min(xs),min(ys),max(xs)+1,max(ys)+1)
                    want=np.clip(want,[0,0,0,0],[160,112,160,112])
                    err=max(abs(want-actual))
                    errors.append(err)
                    assert err<=max(3.5, .075*max(w*80/z,h*107/z)),(kind,name,z,actual,want,err)
    finally: cam.gb.stop(save=False)
    print(f'{len(errors)} live OBJ silhouettes, median edge error {np.median(errors):.2f}px, worst {max(errors):.2f}px.')
    assert len(errors)>=160


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rom',type=Path,default=ROOT/'build/doom.gbc')
    p.add_argument('--wad',type=Path,required=True);args=p.parse_args();run(args.rom,Wad(args.wad))
