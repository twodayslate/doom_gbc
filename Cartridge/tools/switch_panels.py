"""Wall-mounted controls from the IWAD's individual switch patches."""
import math
import struct

import numpy as np
from PIL import Image

from wad import name
from wall_geometry import level_chunks


def switch_part(wad, material):
    for x, y, patch in wad.textures[material][2]:
        part = wad.pnames[patch]
        if part.startswith(("SW1S", "SW2S", "SW3S", "SW4S", "WARN")):
            return x, y, *wad.patch(part).size, patch
    raise ValueError(f"Missing control patch in {material}")


def backing(wad, material):
    width, height, parts = wad.textures[material]
    control = switch_part(wad, material)[-1]
    image = Image.new("RGBA", (width, height))
    for x, y, index in parts:
        if index != control:
            patch = wad.patch(wad.pnames[index])
            image.paste(patch, (x, y), patch)
    return image


def geometry(wad, families):
    rows, offsets = [], [0]
    for mission in range(1, 10):
        chunks = level_chunks(wad, 1, mission)
        verts = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        ox = (min(x for x,y in verts)//16-2)*16
        oy = (max(y for x,y in verts)//16+3)*16
        sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
        sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
        action = 0
        for a,b,flags,special,tag,right,left in struct.iter_unpack("<7H", chunks["LINEDEFS"]):
            ax,ay = verts[a]
            bx,by = verts[b]
            for side, reverse in ((right,False),(left,True)):
                if side == 65535:
                    continue
                u,v,upper,lower,middle,sec = sides[side]
                for field,raw in enumerate((middle,upper,lower)):
                    mat = name(raw)
                    if not mat.startswith(("SW1","SW2")):
                        continue
                    px,py,pw,ph,_ = switch_part(wad,mat)
                    pair = switch_pair(wad,mat)
                    family = tuple(sorted(pair))
                    state = families.index(family)*2 + family.index(pair[int(mat.startswith("SW2"))])
                    tw,th,_ = wad.textures[mat]
                    floor,ceil = sectors[sec][:2]
                    other = right if reverse else left
                    backfloor,backceil = sectors[sides[other][-1]][:2] if other!=65535 else (floor,ceil)
                    anchor = ((floor+th if flags&16 else ceil), (ceil if flags&8 else backceil+th),
                              (ceil if flags&16 else backfloor))[field]
                    length = math.hypot(bx-ax,by-ay)
                    if length == 0:
                        continue
                    dx,dy = (bx-ax)/length,(by-ay)/length
                    start = (px+pw/2-u)%tw
                    for i in range(math.ceil(length/tw)+1):
                        at = start+i*tw
                        if at >= length:
                            break
                        t = length-at if reverse else at
                        # The projected rectangle follows the wall's tangent.
                        rows.append((round(ax+t*dx)-ox,oy-round(ay+t*dy),
                                     round(anchor+v-py-ph/2),round(pw/2*dx)*(-1 if reverse else 1),round(-pw/2*dy)*(-1 if reverse else 1),
                                     ph//2,action if special else 255,state))
            action += bool(special)
        offsets.append(len(rows))
    assert len(rows)<256
    return ("static const uint16_t panel_scale[]={"+",".join(str(round(20480/max(z,1))) for z in range(800))+"};\n" +
            "static const uint8_t panel_offsets[]={" + ",".join(map(str,offsets)) + "};\n" +
            "static const Panel panels[]={\n" + ",\n".join("{"+",".join(map(str,r))+"}" for r in rows)+"};\n")


# Bank one also contains portraits, perspective planes, the sky and the HUD.
PANEL_TILES = [*range(96,119), *range(224,256)]
MIP_WIDTHS = (1,2,3,4,6,8)
MIP_HEIGHTS = (1,2,3,4,5,6,8,11,14)


def switch_pair(wad, material):
    return tuple(wad.pnames[switch_part(wad, f"SW{state}{material[3:]}")[-1]]
                 for state in (1,2))


def patch_samples(wad, families, widths, heights, shift=(0,0)):
    """Fit the actual PLAYPAL patches to resident CGB tiles at several screen sizes."""
    from cartridge_art import BG

    records = np.empty((len(families)*2,sum(widths),sum(heights),64), np.uint8)
    palettes = np.empty(records.shape[:-1], np.uint8)
    for i, patch in enumerate(p for pair in families for p in pair):
        original = wad.patch(patch).convert("RGB")
        source = np.asarray(original,dtype=float)
        # The WAD uses a deep maroon for the unlit lens. A lit red lens
        # always has at least one near-white red highlight in PLAYPAL.
        dark_red = source[:,:,0].max() < 235
        x0 = 0
        for w in widths:
            y0 = 0
            for h in heights:
                rgb = np.asarray(original.resize((8*w,8*h),Image.Resampling.BOX if w*8 <= original.width and h*8 <= original.height else Image.Resampling.BILINEAR), dtype=float)
                if shift != (0,0):
                    xs=np.clip(np.arange(8*w)-shift[0],0,8*w-1)
                    ys=np.clip(np.arange(8*h)-shift[1],0,8*h-1)
                    rgb=rgb[ys[:,None],xs]
                r,g,b = rgb.transpose(2,0,1)
                red = r > 1.6*np.maximum(g,12)
                green = g > 1.35*np.maximum(r,12)
                # Filter the original metal relief before quantizing. Keep
                # gray pixels achromatic even in tiles shared with a lamp.
                neutral = ~(red|green)
                rgb[neutral] = np.clip((rgb[neutral]-80)*1.20+82,0,255)
                if dark_red:
                    rgb[red,0] *= .55
                if np.max(source[:,:,1],where=source[:,:,1]>1.35*source[:,:,0],initial=0)>80:
                    rgb[green,1] = np.minimum(255,rgb[green,1]*1.6)
                else:
                    rgb[green,1] *= .70
                # A restrained texture-space halftone retains the polished
                # housing gradient even when two adjacent levels are both gray.
                yy,xx=np.indices(red.shape)
                u=((xx+.5)*original.width/(8*w)).astype(int)
                v=((yy+.5)*original.height/(8*h)).astype(int)
                grain=np.array([[-6,4],[6,-4]])[v&1,u&1]
                rgb[neutral] += grain[neutral,None]
                for x in range(w):
                    for y in range(h):
                        ix=(slice(y*8,y*8+8),slice(x*8,x*8+8))
                        cell = rgb[ix].reshape(64,3)
                        hot, cold = red[ix].ravel(), green[ix].ravel()
                        if hot.sum() >= 2 and hot.sum() >= cold.sum():
                            pal = 4
                            metal, lens, mask = [1], [0,2,3], hot
                        elif cold.sum() >= 2:
                            # On mixed tiles the third olive color is steel.
                            # A whole tile of glass can use the sludge greens.
                            pal = 6 if cold.all() else 2
                            metal, lens, mask = [2], ([0,1,2] if pal==6 else [0,1,3]), cold
                        else:
                            def squared_error(p):
                                return ((cell[:,None]-BG[p])**2).sum(2).min(1).sum()
                            pal = min((0,5),key=squared_error)
                            metal, lens, mask = range(4), [], np.zeros(64,bool)
                        def assign(mask, allowed):
                            return np.asarray(allowed)[((cell[mask,None]-BG[pal,allowed])**2 *
                                                       [3,4,2]).sum(2).argmin(1)]
                        pattern = np.empty(64,np.uint8)
                        pattern[~mask]=assign(~mask,metal)
                        if mask.any():
                            pattern[mask]=assign(mask,lens)
                        records[i,x0+x,y0+y] = pattern
                        palettes[i,x0+x,y0+y] = pal
                y0+=h
            x0+=w

    return records,palettes


def fit_atlas(records, palettes, weights):
    from cartridge_art import BG
    from performance_art import orient_tiles

    pixels = records.reshape(-1,64)
    # Keep real patch shapes as representatives. Hardware flips let one
    # beveled edge serve all four corners without another VRAM tile.
    canonical = np.unique(orient_tiles(pixels),axis=0)
    all_tiles = canonical.reshape(-1,8,8)
    oriented = np.concatenate((all_tiles,all_tiles[:,:,::-1],all_tiles[:,::-1],all_tiles[:,::-1,::-1]))
    candidates = oriented.reshape(-1,64)
    # Fit in color space rather than palette-index space. For a red cell,
    # replacing steel with red is far more costly than losing a metal highlight.
    targets = np.concatenate((palettes.reshape(-1,1),pixels),axis=1)
    distinct, inv = np.unique(targets,axis=0,return_inverse=True)
    weight = np.bincount(inv,weights=weights.reshape(-1))
    errors = np.empty((len(distinct),len(candidates)),np.float32)
    for pal in np.unique(distinct[:,0]):
        mask = distinct[:,0]==pal
        colors = (BG[pal]*np.sqrt([3,4,2])).astype(np.float32)
        bank = colors[candidates].reshape(len(candidates),-1)
        source = colors[distinct[mask,1:]].reshape(mask.sum(),-1)
        errors[mask] = np.maximum(0,(source**2).sum(1)[:,None]+(bank**2).sum(1)-2*source@bank.T)
    minimum = errors.reshape(len(distinct),4,len(canonical)).min(1)
    loss = minimum.max(1)
    selected=[]
    for _ in PANEL_TILES:
        gain = (np.maximum(0,loss[:,None]-minimum)*weight[:,None]).sum(0)
        pick = gain.argmax()
        selected.append(pick)
        loss = np.minimum(loss,minimum[:,pick])
    tiles = all_tiles[selected]
    matches = errors.reshape(len(distinct),4,-1)[:,:,selected].reshape(len(distinct),-1).argmin(1)[inv]
    matches = matches.reshape(palettes.shape)
    codes = np.array(PANEL_TILES)[matches%len(tiles)]
    attrs = 8 | palettes | ((matches//len(tiles))<<5)
    cells = np.stack((codes,attrs),axis=-1).astype(np.uint8)
    return dict(zip(PANEL_TILES,tiles)), cells


def panel_art(wad, out):
    """Share tile slots across the controls used in one level."""
    pairs = {m:tuple(sorted(switch_pair(wad,m))) for m in wad.textures if m.startswith(("SW1","SW2"))}
    families = sorted(set(pairs.values()))
    # The center of a distant lamp can straddle a hardware tile. Preserve
    # its sub-tile position along the axis with the largest rounding error.
    widths, heights = (1,2,3), (1,2,3,4,5)
    samples=[patch_samples(wad,families,MIP_WIDTHS,MIP_HEIGHTS)]
    samples.extend(patch_samples(wad,families,widths,heights,shift)
                   for shift in ((-3,0),(3,0),(0,-3),(0,3)))
    records = np.concatenate([r.reshape(len(r),-1,1,64) for r,_ in samples],axis=1)
    palettes = np.concatenate([p.reshape(len(p),-1,1) for _,p in samples],axis=1)
    atlases, references, cached = [], [], {}
    for level in range(1,10):
        sides = struct.iter_unpack("<hh8s8s8sH",level_chunks(wad,1,level)["SIDEDEFS"])
        used = {pairs[name(k)] for side in sides for k in side[2:5] if name(k) in pairs}
        states = tuple(i for i in range(len(records)) if families[i//2] in used)
        if states not in cached:
            original = records[list(states)]
            attrs = palettes[list(states)]
            # Preserve the actual moving lever and indicator even if a tiny
            # highlight occurs only in one of the two states.
            changes = np.any(original[::2] != original[1::2],axis=-1)
            weight = 1.0+2.0*np.repeat(changes,2,axis=0)
            tiles, cells = fit_atlas(original,attrs,weight)
            keys = [None]*len(records)
            for i, patch in zip(states,cells):
                keys[i] = f"switch{level}_{i}"
                dictionary, codes = np.unique(patch.reshape(-1,2),axis=0,return_inverse=True)
                if len(dictionary)>256:
                    raise ValueError(f"{keys[i]} exceeds the native cell dictionary")
                out.add(keys[i],dictionary.tobytes().ljust(512,b"\0")+codes.astype(np.uint8).tobytes())
            cached[states] = tiles,keys
        tiles,keys = cached[states]
        atlases.append(tiles)
        references.append(keys)
    def array(kind,name,values):
        rows=[",".join(map(str,values[i:i+24])) for i in range(0,len(values),24)]
        return "static const "+kind+" "+name+"[]={\n"+",\n".join(rows)+"};\n"
    header=array("uint16_t","panel_offsets_1d",[n*(n-1)//2 for n in range(33)])
    for levels,axis in ((MIP_WIDTHS,"u"),(MIP_HEIGHTS,"v")):
        addresses, starts, lengths = [], [0], [0]
        for n in range(1,33):
            best = min(levels,key=lambda s:abs(s-n))
            start = sum(s for s in levels if s<best)
            starts.append(start)
            lengths.append(best)
            addresses.extend((start if axis=="u" else 0)+(2*j+1)*best//(2*n) for j in range(n))
        header+=array("uint8_t","panel_"+axis,addresses)
        if axis=="v":
            header+=array("uint8_t","panel_v_start",starts)+array("uint8_t","panel_v_count",lengths)
    header += f"#define PANEL_COLUMN_BYTES {sum(MIP_HEIGHTS)}\n"
    header += f"#define PANEL_FINE_OFFSET {sum(MIP_WIDTHS)*sum(MIP_HEIGHTS)}\n"
    header += f"#define PANEL_FINE_BYTES {sum(widths)*sum(heights)}\n"
    header += f"#define PANEL_FINE_COLUMN {sum(heights)}\n"
    return families, atlases, references, header
