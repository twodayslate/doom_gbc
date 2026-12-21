"""Keep the alpha coverage, offsets and vertical pegging of Episode One's grilles."""
import math
import struct
import numpy as np
from wad import name
from wall_geometry import level_chunks


def write_masks(wad,engine):
    patches={}; faces=[]; starts=[0]; fits=[]
    for n in range(1,10):
        c=level_chunks(wad,1,n)
        sectors=list(struct.iter_unpack('<hh8s8shhh',c['SECTORS']))
        verts=list(struct.iter_unpack('<hh',c['VERTEXES']))
        ox=(min(x for x,y in verts)//16-2)*16
        oy=(max(y for x,y in verts)//16+3)*16
        sides=list(struct.iter_unpack('<hh8s8s8sH',c['SIDEDEFS']))
        for a,b,flags,_,_,right,left in struct.iter_unpack('<7H',c['LINEDEFS']):
            if left==65535: continue
            ends=[]
            for i in (right,left):
                xo,yo,_,_,mid,sec=sides[i]; material=name(mid)
                if material!='-' and material not in patches:
                    rgba=wad.texture(material,alpha=True)
                    alpha=np.array(rgba.getchannel('A'))/255
                    if alpha.min()==1: continue
                    h,w=alpha.shape
                    assert w in (32,64,128) and h in (64,128)
                    lum=np.array(rgba.convert('L'))
                    def blocks(arr): return arr.reshape(h//4,4,w//4,4).mean((1,3))
                    coverage=blocks(alpha)
                    light=blocks(alpha*lum)/np.maximum(1e-6,coverage)
                    ink=np.where(coverage>=.5,np.digitize(light,(36,82))+1,0).astype('uint8')
                    patches[material]=(len(patches),w,h,ink.T.ravel())
                if material in patches:
                    ends.append((xo,yo,sec,patches[material][0]))
                else: ends.append((xo,yo,sec,255))
            if len(ends)!=2 or all(side[3]==255 for side in ends): continue
            ax,ay=verts[a]; bx,by=verts[b]
            floor=max((sectors[side[2]][0]//8)*8 for side in ends)
            ceiling=min((sectors[side[2]][1]//8)*8 for side in ends)
            pair=[]
            for xo,yo,sector,im in ends:
                if im==255:
                    pair.append(None)
                    continue
                _,w,h,ink=next(patch for patch in patches.values() if patch[0]==im)
                anchor=(floor+h if flags&16 else ceiling)+yo
                pair.append((im, anchor-floor-41,max(0,anchor-ceiling),min(h,anchor-floor)))
            fits.append(tuple(pair))
            faces.append((ax-ox,oy-ay,bx-ax,ay-by,round(math.hypot(ax-bx,ay-by)),int(bool(flags&16)),ends))
        starts.append(len(faces))
    if any(face[4] > 256 for face in faces):
        raise ValueError("Masked face exceeds the 256-unit projection span")
    step=[(z*1024+53)//107 for z in range(107)]
    s=['static const uint16_t mask_step[]={']
    s.extend(','.join(map(str,step[i:i+16]))+',' for i in range(0,len(step),16))
    s.append('};')
    # Subcolumns of a grille often repeat. Point straight at the same ink
    # array so the projection pass needs no multiply for the texture address.
    shared={}
    for i,w,h,data in patches.values():
        tile_h=h//4
        names=[]
        for start in range(0,len(data),tile_h):
            column=bytes(data[start:start+tile_h])
            if column not in shared:
                key=f'mask_ink_{len(shared)}'
                shared[column]=key
                s.append(f'static const uint8_t {key}[]={{'+','.join(map(str,column))+'};')
            names.append(shared[column])
        s.append(f'static const uint8_t *const mask_cols_{i}[]={{'+','.join(names)+'};')
    s.append('static const MaskImage images[]={'+','.join('{mask_cols_%d,%d,%d}'%(i,w,h) for i,w,h,data in patches.values())+'};')
    # Each face has 256 exact camera rotations. Keep five 3 KiB tables per
    # upper MBC5 bank. Subtract the player's rotated position before rounding.
    sine=[round(64*math.sin(a*math.tau/256)) for a in range(256)]
    for group,base in enumerate(range(0,len(faces),5)):
        data=bytearray()
        for x,y,dx,dy,*_ in faces[base:base+5]:
            for yaw,sn in enumerate(sine):
                cs=sine[(yaw+64)&255]
                data.extend(struct.pack('<iihh',x*cs+y*sn,y*cs-x*sn,
                                        (dx*cs+dy*sn)>>6,(dy*cs-dx*sn)>>6))
        lines=[','.join(map(str,data[k:k+48]))+',' for k in range(0,len(data),48)]
        (engine/'src/data'/f'mask_rotation{group}.c').write_text(
            f'#pragma bank {464+group}\n#include <stdint.h>\nconst uint8_t mask_rotation{group}[]={{\n'
            +'\n'.join(lines)+'\n};\n')
    assert len(faces)<=45, 'Reserve another upper bank before adding more masked faces'
    # Preproject the common level-eye position. Four neighbouring rays often
    # share a column pattern. Other eye heights and moving sectors use the
    # same fixed-point sampler in the cartridge.
    profiles={}
    raster_pages=[]
    base_bank=320
    records={}
    for pair in fits:
        for profile in pair:
            if profile is None or profile in profiles: continue
            im,relative,low,high=profile
            _,w,h,ink=next(patch for patch in patches.values() if patch[0]==im)
            cols=[]
            for col in range(w//4):
                raw=bytes(ink[col*(h//4):(col+1)*(h//4)])
                key=(raw,relative,low,high)
                if key not in records:
                    page,offset=divmod(len(records),4)
                    if not offset: raster_pages.append(bytearray())
                    # 512 depths, eight bytes per depth. Byte 7 flags ink.
                    table=np.zeros((512,8),np.uint8)
                    z=np.arange(512,dtype=np.int32)
                    step=(1024*z+53)//107
                    v=256*relative-((54*step)//4)
                    for y in range(28):
                        ty=(v+y*step)>>8
                        sample=np.frombuffer(raw,np.uint8)[np.clip(ty>>2,0,len(raw)-1)]
                        sample=np.where((ty>=low)&(ty<high),sample,0).astype(np.uint8)
                        table[:,y//4]|=sample << (2*(y&3))
                    table[:,7]=np.bitwise_or.reduce(table[:,:7],axis=1)
                    raster_pages[-1].extend(table.tobytes())
                    records[key]=(base_bank+page-256,0xc000+4096*offset)
                cols.append(records[key])
            idx=len(profiles);profiles[profile]=idx
            s.append(f'static const Rom projected_cols_{idx}[]={{'+','.join(
                '{%d,(const uint8_t *)0x%04x}'%v for v in cols)+'};')
    assert base_bank+len(raster_pages)<=400, 'Masked-column atlas exceeds upper ROM reservation'
    for i,data in enumerate(raster_pages):
        lines=[','.join(map(str,data[k:k+64]))+',' for k in range(0,len(data),64)]
        (engine/'src/data'/f'mask_raster{i}.c').write_text(
            f'#pragma bank {base_bank+i}\n#include <stdint.h>\nconst uint8_t mask_raster{i}[]={{\n'
            +'\n'.join(lines)+'\n};\n')
    s.append('static const MaskProfile mask_profiles[]={')
    for (im,relative,low,high),i in profiles.items():
        s.append(f'{{projected_cols_{i},{relative},{low},{high}}},')
    s.append('};')
    s.append('static const uint8_t first[]={'+','.join(map(str,starts))+'};')
    s.append('static const MaskFace faces[]={')
    for (*geom,ends),pair in zip(faces,fits):
        s.append('{'+','.join(map(str,geom))+',{'+','.join('{%d,%d,%d,%d,%d}'%(*end,profiles.get(profile,0)) for end,profile in zip(ends,pair))+'}},')
    s.append('};')
    (engine/'include/masked_walls.inc').write_text('\n'.join(s)+'\n')
