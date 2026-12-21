"""Native geometry-view poses and landmarks sampled from the local Episode One IWAD."""
import struct

import numpy as np
from PIL import Image, ImageFilter
from cartridge_art import OBJ, bpp, metasprite, quant, soldier_palette, world_patch_groups
from episode_pickups import ITEMS
from interaction_data import PATCHES
from wall_geometry import used_textures



def write_sprite_stretch(engine):
    # A magnified four-pixel group advances zero or one source texel
    # between samples. Each entry holds four low and four high plane bits.
    rows = []
    for advances in range(8):
        values = []
        for window in range(256):
            source = low = high = 0
            for x in range(4):
                color = (window >> (6 - 2*source)) & 3
                low = (low << 1) | (color & 1)
                high = (high << 1) | (color >> 1)
                source += (advances >> x) & 1
            values.append(low | (high << 4))
        rows.extend(",".join(map(str, values[i:i+16])) + "," for i in range(0,256,16))
    (engine / "include/sprite_stretch.inc").write_text(
        "static const uint8_t stretch_pixels[2048] = {\n" + "\n".join(rows) + "\n};\n")


def write_rail_phases(engine):
    # STARG3 and STARTAN3 have recessed joints at roughly V=42 and V=111.
    # V advances by two per Doom texel. Average the stride to the nearest
    # eight units, retaining a single native scanline at the seam center.
    values = []
    for group in range(13):
        stride = max(1, group * 8)
        column = []
        for v in range(0, 256, 4):
            delta = min((84 - v) & 255, (222 - v) & 255)
            column.append(1 + 8*delta//stride if delta < stride else 0)
        values.append(','.join(map(str,column)))
    (engine/'include/flat_rails.inc').write_text(
        'static const uint8_t rail_phase[][64] = {\n' +
        ',\n'.join('{'+r+'}' for r in values) + '\n};\n')


def write_plane_shades(engine):
    # The 14 map rows sample the same projection every frame. Clamp elevation
    # differences once all the screen rows fall into the same distance band.
    ramps = ((2, 2, 0, 0), (2, 0, 0, 5), (2, 0, 5, 1), (0, 5, 1, 1))
    floor = []
    for light in range(4):
        for step in range(-6, 19):
            height = step * 8 + 41
            row = []
            for y in range(14):
                v = y * 8 - 52
                band = 0 if v*3 < height else 1 if v < height else 2 if v*2 < height*3 else 3
                row.append(2 if v <= 0 or height <= 0 else ramps[light][band])
            floor.append(row + [2, 2])
    ceiling = []
    for step in range(6, 26):
        height = step * 8 - 41
        ceiling.append([2 if (52-y*8)*3 < height else 0 if 52-y*8 < height else 5
                        for y in range(7)] + [2])
    for name, rows in (('floor', floor), ('ceiling', ceiling)):
        text = ',\n'.join('{' + ','.join(map(str, row)) + '}' for row in rows)
        (engine / f'include/flat_{name}_shades.inc').write_text(
            f'static const uint8_t {name}_shades[][{len(rows[0])}] = {{\n{text}\n}};\n')


def write_projection(wad, engine, reference=None):
    # Fixed MBC5 banks above the episode data. Native art is sampled at geometric
    # depth intervals. The original patch remains available for clipped close-ups.
    first = 418
    pages = [bytearray()]
    offsets = {}

    def add(blob):
        if blob in offsets:
            return offsets[blob]
        if len(pages[-1]) + len(blob) > 16384:
            pages.append(bytearray())
        pointer = struct.pack('<BH', first + len(pages) - 1 - 256, 0xc000 + len(pages[-1]))
        pages[-1].extend(blob)
        offsets[blob] = pointer
        return pointer

    depths = [round(9 * 1.11**n) for n in range(47)]
    groups, items = world_patch_groups()
    names = [(k, family + pose) for k, (family, *poses) in enumerate(groups) for pose in poses]
    names += list(enumerate(items + list(ITEMS.values()) + PATCHES, 6))
    margins = [0] * (len(names)-30)
    tops = []
    root = bytearray()
    originals = bytearray()
    for kind, name in names:
        if name not in wad.data:
            name = next(q for q in wad.data if q.startswith(name[:4]))
        image = wad.patch(name)
        w, h, left, top = struct.unpack_from('<4h', wad.data[name])
        tops.append(top)
        margins[kind] = max(margins[kind], abs(left), abs(w-left))
        rgb = np.asarray(image).copy()
        rgb[:, :, :3] = 255 * (rgb[:, :, :3].astype(float)/255)**.79
        ramp = soldier_palette(kind) if kind in (0, 1, 5) else None
        ramps = list(range(8)) if ramp is None else [ramp]
        palette, ink = quant(rgb, OBJ[ramps], rgb[:, :, 3] > 127, True)
        palette = ramps[palette]
        # ROW[255] is the compositor's transparent off-screen sample.
        assert w < 255 and h < 255
        pad = np.pad(ink.astype(np.uint8), ((0, 0), (0, -w % 4)))
        packed = (pad[:,::4]<<6) | (pad[:,1::4]<<4) | (pad[:,2::4]<<2) | pad[:,3::4]
        originals.extend(add(packed.tobytes()) + struct.pack('<BBbbB', w, h, left, top, palette))
        for z in depths:
            width, height = max(1, round(w*80/z)), max(1, round(h*(320/3)/z))
            cols, rows = (width+7)//8, (height+15)//16
            dx, dy = round((w/2-left)*80/z), round((h-top)*(320/3)/z)
            if cols*rows > 18 or cols > 8 or rows > 6 or max(abs(dx),abs(dy)) > 127:
                root.extend(bytes(6))
                continue
            # Use independent projection axes before centering inside padded OBJ strips.
            src = image.resize((width, height), Image.Resampling.LANCZOS)
            pixels = np.asarray(src).copy()
            pixels[:, :, :3] = 255 * (pixels[:, :, :3].astype(float)/255)**.79
            alpha = pixels[:, :, 3]
            covered = alpha >= 104
            # Flames, antennae and narrow barrels may be less than one LCD
            # pixel wide. Preserve a strong coverage sample on a lost row.
            missing = np.flatnonzero(~covered.any(1) & (alpha.max(1) >= 12))
            covered[missing,alpha[missing].argmax(1)] = True
            _, indexed = quant(pixels, OBJ[palette:palette+1], covered, True)
            if not indexed.any():  # Subpixel pickup. Keep its strongest coverage sample.
                indexed.flat[pixels[:, :, 3].argmax()] = 2
            sprite = metasprite(Image.fromarray(indexed.astype(np.uint8)), height, width, indexed_palette=palette)
            if reference is not None and sprite not in offsets:
                reference.add(f'obj_flat_{kind}_{name}_{z}', sprite)
            root.extend(add(sprite) + struct.pack('<Bbb', cols*16+rows, dx, dy))
    if engine is None:
        return
    (engine / 'include/patch_tops.inc').write_text(
        'static const int8_t patch_top[] = {' + ','.join(map(str, tops)) + '};\n')
    write_sprite_stretch(engine)
    write_rail_phases(engine)
    write_plane_shades(engine)
    # Each directory row is read as a single bank-local array.
    directory = [add(bytes(root[i:i+len(depths)*6])) for i in range(0,len(root),len(depths)*6)]
    def rom(p):
        b, a = struct.unpack('<BH', p)
        return '{%d,(const uint8_t *)0x%04x}'%(b,a)
    bins = [min(range(len(depths)), key=lambda j: abs(1/depths[j]-1/max(9,z)))
            for z in [*range(128), *(130+4*i for i in range(128)), *(648+16*i for i in range(17))]]
    text = ('static const uint8_t depth_pose[]={' + ','.join(map(str,bins[:256])) + '};\n'
            + 'static const uint8_t far_depth_pose[]={' + ','.join(map(str,bins[256:])) + '};\n'
            + 'static const Rom flat_poses[]={' + ','.join(map(rom,directory)) + '};\n'
            + 'static const Rom flat_originals=' + rom(add(bytes(originals))) + ';\n')
    (engine/'include/flat_poses.inc').write_text(text)
    (engine/'include/flat_margin.inc').write_text('static const uint8_t patch_margin[]={'
        + ','.join(map(str,margins)) + '};\n')
    assert first + len(pages) <= 509
    for i,page in enumerate(pages):
        text = '\n'.join(','.join(map(str,page[start:start+64]))+',' for start in range(0,len(page),64))
        (engine/f'src/data/flat_pose{i}.c').write_text(
            f'#pragma bank {first+i}\n#include <stdint.h>\nconst uint8_t flat_pose{i}[]={{\n{text}\n}};\n')

    # A panoramic backdrop is infinite-distance geometry. Recover the dark
    # mountain range from SKY1 and omit the surface texture inside each mass.
    sky = np.asarray(wad.texture('SKY1').convert('L').filter(ImageFilter.MedianFilter(5)))
    heights = []
    for x in range(256):
        c = sky[:,x]
        heights.append(next((y for y in range(16,124) if np.median(c[y:y+4])<94),127))
    ys = (16 + 1.5*(np.arange(64)+.5))[:,None]
    xs = (-np.arange(160)*256/160).astype(int) % 256
    line = np.array(heights)[xs]
    surface = np.where(ys < line, 3, np.where(ys-line < 7, 2, 1)).astype(np.uint8)
    from performance_art import tile_dictionary
    atlas, ids = tile_dictionary(surface.reshape(8,8,20,8).transpose(0,2,1,3).reshape(-1,64),17)
    rows = np.zeros((8,32),np.uint8)
    rows[:,:20] = ids.reshape(8,20)+21
    doors = used_textures(wad)
    doors = list(doors) + [m for m in doors if wad.texture(m).width >= 256]
    indices = [i for i,m in enumerate(doors) if m.startswith(('BIGDOOR','DOOR1','DOOR3','EXITDOOR'))]
    # Each cell describes the relief of eight world units, sampled from
    # the original door after removing bolts and fine texture. U/V wrap in
    # 128-unit spans, exactly like the native wall sampler.
    panels = []
    for i in indices:
        src = wad.texture(doors[i]).convert('L').filter(ImageFilter.GaussianBlur(3))
        lo, hi = np.percentile(np.asarray(src), (6,92))
        y,x = np.indices((128,128))
        luma = np.asarray(src)[y % src.height, x % src.width]
        avg = luma.reshape(16,8,16,8).mean((1,3))
        levels = np.rint(3 + 7*np.clip((avg-lo)/max(35,hi-lo),0,1)).astype(np.uint8)
        panels.extend(levels.T.ravel())
    def array(name, values):
        return 'static const uint8_t '+name+'[]={'+','.join(map(str,values))+'};\n'
    (engine/'include/flat_landmarks.inc').write_text(array('sky_tiles', b''.join(bpp(p.reshape(8,8)) for p in atlas))+
        array('sky_lookup',rows.ravel())+array('door_materials',indices)+array('textured_sill',[int(doors[i].startswith('BIGDOOR') and doors[i]!='BIGDOOR4') for i in indices])+array('door_relief',panels))
