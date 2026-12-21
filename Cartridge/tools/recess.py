"""Fit a native tile atlas to projected, shallow floor risers."""
import numpy as np
from cartridge_art import bpp


def riser_patterns():
    """Fit native tiles to projected short faces, including partially covered corners."""
    y, x = np.indices((8,8))
    masks = []
    for rise in (0,2,4,6,8,12,16):
        for thickness in (1,2,3,4):
            for height in range(-8,16):
                top = height + (x-3.5)*rise/8
                masks.append(((y+.5 >= top) & (y+.5 < top+thickness)).ravel())
    masks = np.array(masks, dtype=np.uint8)
    # Hardware mirrors supply either slope and both row ends without more VRAM.
    unique, freq = np.unique(masks, axis=0, return_counts=True)
    ids = [0]
    error = unique.sum(axis=1).astype(int)
    for _ in range(32):
        pick = np.argmax(error * np.sqrt(freq))
        ids.append(pick)
        m = unique[pick].reshape(8,8)
        for p in (m,m[:,::-1],m[::-1,:],m[::-1,::-1]):
            error = np.minimum(error,np.count_nonzero(unique != p.ravel(),axis=1))
    atlas = unique[ids].reshape(-1,8,8)
    variants = np.concatenate((atlas,atlas[:,:,::-1],atlas[:,::-1],atlas[:,::-1,::-1])).reshape(-1,64)
    labels = np.concatenate([np.count_nonzero(batch[:,None,:]!=variants,axis=2).argmin(1)
                             for batch in np.array_split(masks,16)])
    lookup = [(k%33) | ((k//33)<<6) for k in labels]
    tiles = {48+i:bpp(np.where(t,3,1)) for i,t in enumerate(atlas[1:])}
    def bytes_table(name, data):
        return "static const uint8_t "+name+"[]={\n"+",\n".join(
            ",".join(map(str,data[i:i+32])) for i in range(0,len(data),32))+"};\n"
    # Direct pointers to the current, preceding and following tile row.
    lookup = np.asarray(lookup).reshape(7,4,24)
    tables = "".join(bytes_table(name, lookup[:,:,i:i+8].ravel())
                     for name,i in (("riser_main",8),("riser_above",16),("riser_below",0)))
    opacity = [np.packbits(y+.5 >= start + slope*(x-3.5)/8,axis=1).ravel()
               for slope in (0,2,4,8) for start in range(8)]
    masks = np.zeros((256,8),np.uint8)
    for flip,bank in enumerate((atlas,atlas[:,:,::-1],atlas[:,::-1],atlas[:,::-1,::-1])):
        masks[64*flip:64*flip+33] = np.packbits(bank,axis=2).reshape(33,8)
    # Two parallel projected floor cuts can occupy the same LCD tile.
    # Preserve dry deck, border tread and recessed carpet in one pattern.
    ledges = bytearray()
    for width in range(1,8):
        for slope in (0,2,4,8):
            for phase in range(8):
                depth = y + .5 - phase - (x-3.5)*slope/8
                ledges.extend(bpp(np.where(depth<0,0,np.where(depth<width,2,1))))
    return (tiles, tables + bytes_table("riser_masks",masks.ravel())
            + bytes_table("edge_coverage",np.concatenate(opacity))
            + bytes_table("ledge_tiles",ledges))
