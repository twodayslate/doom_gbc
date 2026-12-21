"""Bake pixel-exact close soldier and barrel poses into native, independently clipped OBJ pieces."""
import argparse
from pathlib import Path
import struct
import numpy as np

from cartridge_art import OBJ, quant, soldier_palette, sprite_strips, world_patch_groups
from wad import Wad
from world_sprites import projected_art


# These otherwise unused upper MBC5 banks leave the normal code banks untouched.
DIRECTORY = 334
BANKS = range(335, 400)
BARREL_FRAME = 36  # After the six monster families with six poses each.
MIN_DEPTH = 32
LIMIT = 112


def pieces(image, palette):
    rows, cols = (image.shape[0]+15)//16, (image.shape[1]+7)//8
    # A pose taller than the 112-pixel playfield can fill the screen at close range.
    # Keep the compact grouping for those poses. For smaller poses, split
    # top-to-bottom into bands at most three hardware strips (48 pixels) high.
    fits_view_height = rows <= 7
    max_rows = 3 if fits_view_height else 6
    pixels = np.zeros((rows*16, cols*8), dtype=np.uint8)
    pixels[:image.shape[0], :image.shape[1]] = image
    strips = pixels.reshape(rows,16,cols,8).transpose(0,2,1,3)
    present = strips.any(axis=(2,3))
    low = np.packbits(strips & 1, axis=3)[...,0]
    high = np.packbits(strips >> 1, axis=3)[...,0]
    planes = np.stack((low,high), axis=-1)
    pending = [(0,0,cols,rows)]
    while pending:
        x,y,w,h = pending.pop()
        ys,xs = np.nonzero(present[y:y+h,x:x+w])
        if not len(xs):
            continue
        w,h = int(xs.max()-xs.min()+1),int(ys.max()-ys.min()+1)
        x,y = x+int(xs.min()),y+int(ys.min())
        if w*h > 18 or w > 8 or h > max_rows:
            split_width = w > 8 or (not fits_view_height and w > h and h <= 6)
            if split_width:
                n = w//2
                pending.extend([(x+n,y,w-n,h),(x,y,n,h)])
            else:
                n = h//2
                pending.extend([(x,y+n,w,h-n),(x,y,w,n)])
            continue
        colors = np.where(present[y:y+h,x:x+w].T, palette, 128).astype('uint8').tobytes()
        art = planes[y:y+h,x:x+w].transpose(1,0,2,3).tobytes()
        yield x*8, y*16, 16*w+h, sprite_strips(w,h,colors,art)


def close_patches(wad):
    groups,_ = world_patch_groups()
    for kind,(prefix,*names) in enumerate(groups):
        if kind not in (0,1,5):
            continue
        for pose,suffix in enumerate(names):
            name=prefix+suffix
            if name not in wad.data:
                name=next(k for k in wad.data if k.startswith(prefix))
            rgb=np.asarray(wad.patch(name)).copy()
            rgb[:,:,:3]=255*(rgb[:,:,:3].astype(float)/255)**.79
            palette = soldier_palette(kind)
            _,ink=quant(rgb,OBJ[[palette]],rgb[:,:,3]>127,True)
            yield kind*6+pose, ink, palette
    barrel = wad.patch("BAR1A0")
    ink, palette = projected_art(barrel, 20, *barrel.size)
    yield BARREL_FRAME, ink, palette


def write(wad, engine, reference=None):
    pages = [bytearray()]
    directory = bytearray((BARREL_FRAME+1)*(LIMIT-MIN_DEPTH)*3)
    known = {}
    def add(data):
        if data not in known:
            if len(pages[-1])+len(data)>16384:
                pages.append(bytearray())
            bank = BANKS[len(pages)-1]
            known[data] = struct.pack('<BH',bank-256,0xc000+len(pages[-1]))
            pages[-1].extend(data)
        return known[data]
    for frame, ink, palette in close_patches(wad):
        h,w = ink.shape
        for z in range(MIN_DEPTH,LIMIT):
            width=(80*w+z//2)//z; height=(107*h+z//2)//z
            if width>160 or height>192 or ((width+7)//8)*((height+15)//16)<17: continue
            xs=(2*np.arange(width)+1)*w//(2*width)
            ys=(2*np.arange(height)+1)*h//(2*height)
            records = bytearray()
            for x,y,shape,art in pieces(ink[np.ix_(ys,xs)],palette):
                address = add(art)
                if reference is not None:
                    reference.add("obj_close_"+address.hex(), art)
                records.extend(address+bytes((x,y,shape)))
            if not records: continue
            count=len(records)//6
            assert count<=32
            offset=(frame*(LIMIT-MIN_DEPTH)+z-MIN_DEPTH)*3
            directory[offset:offset+3]=add(bytes([count])+records)
    if engine is None:
        return
    targets=[(DIRECTORY,directory),*zip(BANKS,pages)]
    # One assembler source links the raw native bytes without compiling C initializers.
    src=engine/'src/data/close_poses.s'
    with src.open('w') as out:
        for bank,data in targets:
            out.write(f'        .area _CODE_{bank}\n')
            for start in range(0,len(data),32):
                out.write('        .db '+','.join(str(x) for x in data[start:start+32])+'\n')
    print(sum(len(d) for _,d in targets),'bytes in',len(targets),'banks')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wad',type=Path)
    parser.add_argument('--engine',type=Path,required=True, help='Engine directory in the experimental project copy')
    args=parser.parse_args()
    write(Wad(args.wad),args.engine)
