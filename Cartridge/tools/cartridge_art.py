"""Convert Doom imagery into true CGB 2bpp tiles, sprite strips and palette banks."""

from PIL import Image, ImageDraw, ImageFilter, ImageFont
import math
import numpy as np
import struct

from wall_geometry import used_textures

WORLD = [
    ["171819", "393a39", "71716c", "b3b1a7"],  # steel, lamps
    ["28231e", "503d2c", "62492e", "8c7051"],  # bronze bulkheads
    ["172a13", "303c2b", "595e52", "798a61"],  # olive panels
    ["111829", "24375d", "4773a0", "99d9d8"],  # blue key strips and displays
    ["4b1514", "625f5c", "9a1110", "e52d21"],  # status digits and red indicators
    ["19191b", "242628", "393a39", "484844"],  # horizontal surfaces
    ["0c170f", "172e13", "304e24", "715338"],  # radioactive waste
    ["4b1514", "6e4234", "bd8056", "f3c799"],  # portrait and status plate share the numeral ground
]
OBJECT = [
    ["000000", "151b26", "687785", "dce3d3"],
    ["000000", "301e21", "a26542", "f0bc82"],
    ["000000", "1b2826", "637947", "b6c987"],
    ["000000", "332027", "a84737", "e9a36c"],
    ["000000", "4c201d", "e56832", "fff5a0"],
    ["000000", "201f34", "5478ad", "adbfd0"],
    ["000000", "252831", "8e786b", "efd0a4"],
    ["000000", "322425", "926d3e", "ddc987"],
]
BG = np.array([[tuple(bytes.fromhex(v)) for v in p] for p in WORLD], dtype=int)
OBJ = np.array([[tuple(bytes.fromhex(v)) for v in p] for p in OBJECT], dtype=int)
NEAREST = Image.Resampling.NEAREST
BOX = Image.Resampling.BOX


def rgb555(a):
    return b"".join(
        struct.pack("<H", (int(r) >> 3) | ((int(g) >> 3) << 5) | ((int(b) >> 3) << 10))
        for r, g, b in a.reshape(-1, 3)
    )


def bpp(image):
    p = np.asarray(image, dtype=np.uint8)
    return np.stack(
        [np.packbits(p & 1, axis=1)[:, 0], np.packbits((p >> 1) & 1, axis=1)[:, 0]],
        axis=1,
    ).tobytes()


def quant(pix, pals, mask=None, sprite=False):
    rgb = pix[:, :, :3].reshape(-1, 3).astype(int)
    candidates = pals[:, 1:, :] if sprite else pals
    # Perceptual matching retains important luminance edges in tiny sprites.
    diff = rgb[None, :, None, :] - candidates[:, None, :, :]
    dist = (diff * diff * np.array([3, 4, 2])).sum(axis=3)
    minima = dist.min(axis=2)
    ok = mask.reshape(-1) if mask is not None else np.ones(len(rgb), bool)
    pal = int(minima[:, ok].sum(axis=1).argmin())
    idx = dist[pal].argmin(axis=1) + (1 if sprite else 0)
    idx[~ok] = 0
    return pal, idx.reshape(pix.shape[:2])


def caption(im, center, y, text, fill="white", scale=1):
    # The small fixed bitmap face stays legible at native resolution.
    font = ImageFont.load_default(size=9 * scale)
    d = ImageDraw.Draw(im)
    d.text(
        (center, y),
        text,
        anchor="mt",
        font=font,
        fill=fill,
        stroke_width=1,
        stroke_fill="#171516",
    )


def screen(im, fixed=None):
    im = im.convert("RGB")
    arr = np.array(im)
    blocks = [
        arr[y : y + 8, x : x + 8]
        for y in range(0, im.height, 8)
        for x in range(0, im.width, 8)
    ]

    # Fit eight local four-colour palettes to hardware tiles, weighted by usage.
    def four(pixels):
        img = Image.fromarray(pixels.reshape(1, -1, 3).astype("uint8"))
        q = img.quantize(4, method=Image.Quantize.MEDIANCUT)
        p = np.array(q.getpalette()[:12] + [0] * 12)[:12].reshape(4, 3)
        return p[np.argsort(p @ np.array([3, 6, 1]))]

    picks = np.array([four(b) for b in blocks])
    luma = picks.reshape(len(picks), 12)
    centers = [int(np.linalg.norm(luma - luma.mean(axis=0), axis=1).argmin())]
    for _ in range(6):
        d = np.min([np.sum((luma - luma[c]) ** 2, axis=1) for c in centers], axis=0)
        centers.append(int(d.argmax()))
    pals = picks[centers]
    for _ in range(4):
        labels = [quant(b, pals)[0] for b in blocks]
        pals = np.array(
            [
                four(
                    np.concatenate(
                        [
                            b.reshape(-1, 3)
                            for i, b in enumerate(blocks)
                            if labels[i] == j
                        ]
                    )
                )
                if j in labels
                else pals[j]
                for j in range(7)
            ]
        )
    pals = np.concatenate(
        [
            pals,
            np.array([[[20, 22, 25], [112, 58, 40], [223, 181, 116], [249, 232, 192]]]),
        ]
    )
    if fixed is not None:
        pals = fixed
    tiles = bytearray()
    attrs = bytearray()
    for b in blocks:
        p, idx = quant(b, pals)
        tiles.extend(bpp(idx))
        attrs.append(p)
    return rgb555(pals) + attrs + tiles


def screen_fixed(im, pals):
    arr = np.array(im.convert("RGB"))
    attrs = bytearray()
    tiles = bytearray()
    for y in range(0, im.height, 8):
        for x in range(0, im.width, 8):
            p, idx = quant(arr[y : y + 8, x : x + 8], pals)
            attrs.append(p)
            tiles.extend(bpp(idx))
    return rgb555(pals) + attrs + tiles


def material_palette(material):
    if material.startswith(("SW1", "SW2")):
        if material.endswith(("SLAD", "BRNGN")):
            return 2
        return 0 if material.endswith(("COMP", "COMM", "METAL", "STONE", "STON1", "STON2")) else 1
    if material.startswith(("EXITSIGN", "EXITSTON", "DOORRED", "REDWALL")):
        return 4
    if material == "COMPTILE" or material.startswith(("DOORBLU", "LITEBLU")):
        return 3
    if material.startswith(("NUK", "SLADRIP")):
        return 6
    if material == "STARTAN1":
        return 0
    if material.startswith("STARGR") or material == "STARG3":
        return 0
    if material == "TEKWALL4":
        return 1
    if material.startswith(("TEKWALL", "STARG", "SLAD", "BROWNGRN", "STONE2", "STONE3")):
        return 2
    if material in ("BIGDOOR4","EXITDOOR"):
        return 1
    if material.startswith(("LITE", "GRAY", "SHAWN", "SUPPORT", "DOOR", "BIGDOOR",
                            "COMP", "PLANET", "STONE", "PLAT", "EXITDOOR")):
        return 0
    return 1


def wall_source(w, key):
    im = w.texture(key, alpha=True)
    y, x = np.indices((im.height, im.width))
    u, v = x % 64, y % 128
    levels = np.full_like(x, 136)
    if key.startswith(("STARTAN", "STARGR", "STARG", "BROWN", "BRN", "GRAY", "STONE",
                       "SLAD", "METAL", "PIPE", "TEKWALL", "BIGDOOR", "DOOR1", "DOOR3",
                       "EXITDOOR", "COMPUTE", "COMPTALL", "COMPSTA", "COMPTILE")):
        # Keep the actual panel bands, display bays and door mechanisms. Integrate
        # fine rivets before reducing to four shades so they do not flash in motion.
        luma = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.25)), float)
        low, high = np.percentile(luma, (3, 97))
        scale = np.clip((luma-low)/max(30, high-low), 0, 1)
        if key.startswith(("BIGDOOR", "DOOR1", "DOOR3", "EXITDOOR")):
            # Keep the WAD panel relief. Broaden the steel rails and moving
            # sill enough to survive the distant texture levels.
            unit = x % im.width
            rim = max(4, im.width // 12)
            levels = 37 + 127 * scale
            levels[(unit < rim) | (unit >= im.width-rim)] = 214
            levels[(unit >= rim) & (unit < rim+3)] = 36
            levels[(unit >= im.width-rim-3) & (unit < im.width-rim)] = 36
            seam = abs(unit - im.width//2) < max(2, im.width//40)
            levels[seam] = 38
            sill = (y % im.height >= im.height-12) & (y % im.height < im.height-4)
            levels[sill] = np.where(((x[sill] + y[sill]) // 9) & 1, 187, 46)
            if key == "BIGDOOR4":
                levels = 41 + 116*scale
        elif key == "STARTAN1":
            # Pale frame panel bordering the inset door. Keep its horizontal
            # highlights connected even when the frame fills the whole view.
            rows = luma.mean(axis=1)
            rail = np.interp(rows, np.percentile(rows,(72,97)), (0,1))
            cols = luma.mean(axis=0)
            joint = np.interp(cols,np.percentile(cols,(3,16)),(1,0))
            frame = 147 + 57*rail[:,None] - 50*joint[None,:]
            levels = .43*frame + .57*(145 + 63*scale)
        elif key == "COMPTILE":
            # The WAD glass is saturated blue with almost no luminance.
            # Integrate its blue channel separately from the neutral casing.
            colors = np.asarray(im.convert("RGB").filter(ImageFilter.GaussianBlur(2)), float)
            blue = colors[:,:,2] - np.maximum(colors[:,:,0], colors[:,:,1])
            glass = np.clip(blue / 18, 0, 1)
            levels = (1-glass)*(83 + 16*scale) + glass*(109 + 30*np.clip(blue/63, 0, 1))
        elif key == "BROWNGRN":
            # Preserve the long vertical sheets and the two cross rails when
            # the original mottled paint is reduced to four shades.
            rows = luma.mean(axis=1)
            rail = np.interp(rows, (rows.min(), rows.max()), (0, 1))
            columns = luma.mean(axis=0)
            ribs = np.interp(columns, np.percentile(columns, (10, 85)), (0, 1))
            levels = 57 + 52*ribs[None,:] + 47*rail[:,None] + 26*scale
        elif key == "STARG3":
            # Four upright panels share two courses of long rails. Preserve
            # those connected shapes when specular streaks become subpixel.
            rows = luma.mean(axis=1)
            rail = np.interp(rows, [75, 90, 102, 119, 136], [-55, -27, 0, 11, 43])
            joint = np.where(x % 32 < 4, -40, 0)
            levels = 133 + rail[:,None] + joint + 8*(scale-.5)
        elif key == "TEKWALL4":
            # Integrate the copper conduits down the pedestal. The lower
            # mounting rail and perpendicular face carry its silhouette.
            cols = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(3)), float).mean(axis=0)
            ribs = np.interp(cols, np.percentile(cols, [15,85]), [0,1])
            levels = 117 + 35*ribs[None,:] + 16*(scale-.5)
            levels[y % 48 < 4] += 33
            levels[(y % 48 >= 40) & (y % 48 < 46)] -= 42
        elif key.startswith("COMP"):
            levels = 38 + 143*scale**1.35
        elif key.startswith(("BROWN","BRN","STONE","STARTAN","STARGR","STARG","SLAD",
                             "METAL","TEKWALL","GRAY","PIPE")):
            # Preserve the two-dimensional relief of the actual wall. A second
            # low-pass carries the broad shading; the distance mips integrate
            # smaller marks before the handheld's four-shade quantization.
            broad = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(2.75)), float)
            relief = .65*scale + .35*np.clip((broad-low)/max(30, high-low), 0, 1)
            levels = 55 + 126*relief
        else:
            levels = 49 + 130*scale
    elif key.startswith(("SW1","SW2")):
        from switch_panels import backing
        return backing(w, key)
    elif key == "LITE3":
        # The bright slatted face at the end of a computer bank is a landmark.
        levels[:] = 216
        levels[y % 16 < 3] = 156
        levels[(u < 3) | (u >= 61)] = 73
    elif key.startswith("LITE"):
        # A single fluorescent tube stays legible on an oblique jamb. Ribbed
        # grilles originally broke into alternating bright squares in motion.
        u = 32*x // im.width
        v = y % min(128, im.height)
        levels[:] = 81
        levels[(u >= 5) & (u < 27)] = 135
        levels[(u >= 9) & (u < 23)] = 185
        levels[(v < 6) | (v >= min(128,im.height)-6)] = 75
    elif key == "STEP6":
        # Retain the mortar and the offset joints in the original 32x16
        # brick face. Integrate individual flecks before the four-shade fit.
        brick = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1)), float)
        levels = np.interp(brick,np.percentile(brick,(3,50,97)),(75,147,204))
    elif key.startswith(("STEP", "PLAT", "DOORTRAK", "SUPPORT", "COMPSPAN")):
        levels[:] = 109
        levels[y % im.height < max(2, im.height//8)] = 176
        levels[y % im.height >= im.height-max(2, im.height//6)] = 52
        if key.startswith(("SUPPORT", "DOORTRAK")):
            levels[x % 32 < 6] = 61
    else:
        # Retain the actual EXIT lettering, hazard emblems, keyed lamps and
        # switch levers. Their shapes carry gameplay information.
        step = 2 if key.startswith(("SW", "EXIT", "DOOR", "LITE")) else 4
        return im.resize((max(1,im.width//step),max(1,im.height//step)), BOX).resize(im.size, Image.Resampling.BILINEAR)
    result = Image.fromarray(levels.astype("uint8")).convert("RGBA")
    result.putalpha(im.getchannel("A"))
    return result


def texture(w, key):
    source = wall_source(w, key)
    # Doom wraps column addresses to a power of two. Store separate, box-filtered
    # distance levels with a common 64-sample vertical period for the SM83 scaler.
    period = 1 << (source.width.bit_length() - 1)
    width = min(period, 128)
    canvas = Image.new("RGBA", (period, 128))
    for y in range(0, 128, source.height):
        canvas.paste(source, (0, y))
    # Fit material colors before quantizing. Transparent texels in midtextures
    # keep a separate coverage bit at every distance level.
    rgb = np.array(canvas.resize((width, 64), BOX).convert("RGB"))
    pal = material_palette(key)
    lum = rgb @ np.array([0.29, 0.56, 0.15])
    low, high = ((29, 187) if key.startswith(("STARTAN", "STARGR", "STARG", "BIGDOOR", "DOOR1", "DOOR3",
                      "EXITDOOR", "COMPUTE", "COMPTALL", "COMPSTA", "COMPTILE", "BROWN", "BRN",
                      "STONE", "SLAD", "GRAY", "METAL", "PIPE", "TEKWALL")) else np.percentile(lum, [2, 98]))
    if key == "LITE3":
        low, high = 35, 200
    out = bytearray()
    for mip in range(4):
        w, h = max(1, width >> mip), 64 >> mip
        im = canvas.resize((w, h), BOX)
        values = np.array(im.convert("RGB")) @ np.array([0.29, 0.56, 0.15])
        light = (values - low) * 2.8 / max(34, high - low) + 0.08
        # Keep lit panels visible across a room. Recesses beyond a nearer
        # doorway fall into shadow, including when both rooms use gray steel.
        gain = 1 if key.startswith(("LITE", "SW", "EXIT", "BIGDOOR", "DOOR", "STARTAN1")) else (1,.95,.84,.73)[mip]
        if key in ("BROWNGRN", "COMPTILE"):
            gain = (1, 1, .98, .94)[mip]
        if key == "BIGDOOR4":
            gain = (1, .92, .65, .38)[mip]
        if key=="BIGDOOR2":
            light += (.62,.53,.34,.12)[mip]
        if key=="EXITDOOR":
            gain = (1,.98,.93,.84)[mip]
        shades = np.clip(np.rint(light*gain), 0, 3)
        if key == "NUKE24":
            # The upper half of this original 24-unit riser is dry earth.
            # Palette six contains the adjoining walkway in slot three.
            rgb = np.asarray(im.convert("RGB"), dtype=float)
            green = rgb[:,:,1] - rgb[:,:,0]
            shades = np.where(green < 0, 3, np.where(green < 19, 1, 2))
        elif pal == 6:
            shades = np.minimum(shades, 2)  # The fourth color is the adjoining dry surface.
        if key.startswith(("SW1","SW2")):
            # The wall around the control keeps the source material's light
            # range. Normalizing this small patch made every seam look black.
            color=np.asarray(im.convert("RGB"),dtype=float)
            shades=((color[:,:,None]-BG[pal])**2*[3,4,2]).sum(3).argmin(2)
        texels = shades.astype("uint8") | ((np.array(im.getchannel("A")) < 128).astype("uint8") << 7)
        out.extend(np.repeat(texels.T, 1 << mip, axis=1).tobytes())
    return bytes(out), (pal, period.bit_length() - 1, width.bit_length() - 1, source.height)


def soldier_palette(kind):
    return 1 if kind == 0 else 6


def distant_enemy(kind, pose):
    # At this scale the helmet, rifle, shoulders and two boots each need a
    # connected cluster. Sampling the large Doom frame loses the rifle first.
    soldier = [
        "...111....", "...2331...", "...1321...", "....21....",
        "..122221..", ".12233121.", ".12221111.", "..33122211",
        "...2211...", "...1221...", "...2221...", "...21.21..",
        "..21..21..", "..21..11..", ".111..111.",
    ]
    imp = [
        "...1...1..", "...12121..", "...23321..", "....121...",
        ".1.12221.1", ".221222122", ".213222121", ".21.221.21",
        ".1..222..1", "...12221..", "...21.21..", "..21..21..",
        "..21...21.", ".111...111",
    ]
    rows = list(imp if kind == 2 else soldier)
    if pose == 1:
        rows[-3:] = ["...21.21..", "...21..21.", "..111..111"]
    elif pose == 2:
        rows[6:8] = ["..133331..", "..121121.."]
    ramp = 3 if kind == 2 else soldier_palette(kind)
    ink = np.array([[int(c) if c != "." else 0 for c in r] for r in rows], dtype=np.uint8)
    return Image.fromarray(ink), ramp


def metasprite(im, height, maxw, indexed_palette=None, fixed_palette=None):
    if indexed_palette is not None:
        w, h = im.size
        canvas = Image.new("L", ((w+7)//8*8, (h+15)//16*16))
        canvas.paste(im, ((canvas.width-w)//2, canvas.height-h))
        indices = np.asarray(canvas)
        cols, rows = canvas.width//8, canvas.height//16
        pal, data = bytearray(), bytearray()
        for c in range(cols):
            for r in range(rows):
                idx = indices[16*r:16*r+16, 8*c:8*c+8]
                pal.append(indexed_palette if idx.any() else 128)
                data.extend(bpp(idx))
        return sprite_strips(cols, rows, pal, data)
    im = im.convert("RGBA")
    w = max(2, min(maxw, round(im.width * height / im.height)))
    im = im.resize((w, height), Image.Resampling.LANCZOS)
    # Keep alpha at LCD resolution so narrow limbs and pickup silhouettes
    # survive. Color follows the four-source-pixel tier within each sprite.
    if fixed_palette is None:
        alpha = im.getchannel("A")
        reduced = im.reduce(2)
        im = reduced.resize((reduced.width*2, reduced.height*2), NEAREST).crop((0, 0, w, height))
        im.putalpha(alpha)
    rgb = np.array(im).astype(float)
    # Keep the silhouette cut out. Raise midtones before assigning each strip
    # its three opaque colours; the IWAD stores gunmetal close to black.
    rgb[:, :, :3] = 255*(rgb[:, :, :3]/255)**0.79
    im = Image.fromarray(rgb.astype("uint8"))
    cols = (w + 7) // 8
    rows = (height + 15) // 16
    page = Image.new("RGBA", (cols * 8, rows * 16))
    page.paste(im, ((page.width - w) // 2, page.height - height))
    pal = bytearray()
    data = bytearray()
    # A soldier's face and weapon cross strip boundaries as he walks. Keep
    # their native-resolution shading and the same three colors in every pose.
    ramps = ([fixed_palette] if fixed_palette is not None else
             list(range(len(OBJ))))
    for c in range(cols):
        for r in range(rows):
            px = np.array(page.crop((c * 8, r * 16, c * 8 + 8, r * 16 + 16)))
            mask = px[:, :, 3] > 127
            p, idx = quant(px, OBJ[list(ramps)], mask, True)
            p = ramps[p]
            pal.append(p if np.any(idx) else 128)
            data.extend(bpp(idx[:8]))
            data.extend(bpp(idx[8:]))
    return sprite_strips(cols, rows, pal, data)


def sprite_strips(cols, rows, pal, data):
    if not (1 <= cols <= 8 and 1 <= rows <= 6 and cols*rows <= 18):
        raise ValueError(f"Sprite exceeds the native tile slot: {cols} by {rows} strips")
    strips = bytearray()
    for i, palette in enumerate(pal):
        if palette & 128:
            continue
        col, row = divmod(i, rows)
        strips.extend(struct.pack("<bbBB", 8-cols*4+col*8, 16-rows*16+row*16, i*2, palette))
    return bytes([cols, rows]) + pal + data + bytes([len(strips)//4]) + strips


# Each entry is a weapon patch and the independently positioned muzzle flash.
# Local pose zero is the ready stance. The runtime uses the same pose indices.
WEAPON_POSES = (
    ("PUNGA", "PUNGB", "PUNGC", "PUNGD"),
    ("PISGA", "PISGB PISFA", "PISGC PISFA", "PISGC", "PISGB"),
    ("SHTGA", "SHTGA SHTFA", "SHTGA SHTFB", "SHTGB", "SHTGC", "SHTGD"),
    ("CHGGA", "CHGGA CHGFA", "CHGGB CHGFB"),
    ("MISGA", "MISGB MISFA", "MISGB MISFB", "MISGB MISFC", "MISGB MISFD", "MISGB"),
    ("SAWGC", "SAWGA", "SAWGB", "SAWGD"),
)


def weapon_strips(im, left, scale):
    width = max(1, round(im.width * scale/100))
    height = max(1, round(im.height * scale/75))
    rgba = np.asarray(im.resize((width,height), Image.Resampling.LANCZOS)).astype(float)
    rgb = 255*(rgba[:,:,:3]/255)**0.79
    r, g, b = rgb.transpose(2,0,1)
    metal = (r-g < 17) & (r-b < 37)
    luma = np.clip((.32*r+.53*g+.15*b-12)*1.22, 0, 255)
    rgb[metal] = np.stack((luma*.93, luma*.98, np.minimum(255,luma*1.03)),axis=2)[metal]
    rgba[:,:,:3] = rgb
    pixels = rgba.astype(np.uint8)
    origin = round((left-160)*scale/100)
    strips = []
    for x in range(0,width,8):
        column = pixels[:,x:x+8]
        rows = np.flatnonzero(np.any(column[:,:,3] > 127, axis=1))
        while len(rows):
            y = int(rows[0])
            patch = np.zeros((16,8,4),np.uint8)
            sample = column[y:y+16]
            patch[:len(sample),:sample.shape[1]] = sample
            strips.append((8+origin+x, 16-height+y, patch))
            rows = rows[rows >= y+16]
    return strips


def add_weapon_art(wad, out):
    for weapon, poses in enumerate(WEAPON_POSES):
        frames = []
        for pose in poses:
            view = Image.new("RGBA", (320, 168))
            for layer in pose.split():
                name = layer + "0"
                _, _, left, top = struct.unpack_from("<4h", wad.data[name])
                # Doom's 320x168 status-bar viewport, sx=1, sy=32.
                view.alpha_composite(wad.patch(name), (1-left, 16-top))
            left, top, right, _ = view.getbbox()
            frames.append((left, right, view.crop((left, top, right, 168))))
        # Fit the whole cycle at one scale. Pack only inked 8x16 strips,
        # starting each column at its first visible pixel. A diagonal pump
        # would waste most of a rectangular OBJ sheet on transparent tiles.
        for scale in range(50,0,-1):
            grouped = [weapon_strips(im, left, scale) for left, _, im in frames]
            if max(map(len, grouped)) <= 20:
                break
        ramps = [0,1,4,6]
        for pose, strips in enumerate(grouped):
            palettes, tiles, layout = bytearray(), bytearray(), bytearray()
            for i, (x,y,patch) in enumerate(strips):
                pal, idx = quant(patch, OBJ[ramps], patch[:,:,3]>127, True)
                palettes.append(ramps[pal])
                tiles.extend(bpp(idx[:8]) + bpp(idx[8:]))
                layout.extend(struct.pack("<bbBB", x, y, 2*i, ramps[pal]))
            n = len(strips)
            out.add(f"gun_{weapon}_{pose}", bytes([n,1])+palettes+tiles+bytes([n])+layout)


def automap_arrows():
    poses = []
    for heading in range(16):
        angle = heading * math.tau / 16
        dx, dy = math.cos(angle), math.sin(angle)

        def point(forward, right):
            return (7 + round(forward * dx - right * dy),
                    7 + round(forward * dy + right * dx))

        body = Image.new("L", (16, 16))
        draw = ImageDraw.Draw(body)
        draw.polygon([point(6, 0), point(-4, 4), point(-2, 0), point(-4, -4)], fill=2)
        draw.line([point(0, 0), point(6, 0)], fill=3)
        # A one-pixel dark rim keeps the arrow legible over walls and key colors.
        outline = body.filter(ImageFilter.MaxFilter(3))
        pixels = np.where(np.asarray(body), np.asarray(body), np.asarray(outline) > 0)
        strips = bpp(pixels[:, :8]) + bpp(pixels[:, 8:])
        poses.append("{" + ",".join(map(str, strips)) + "}")
    return "static const uint8_t map_arrows[16][64]={\n" + ",\n".join(poses) + "};\n"


def world_patch_groups():
    groups = [
        ("POSS", "A1", "B1", "F1", "L0", "G1", "J0"),
        ("SPOS", "A1", "B1", "F1", "L0", "G1", "J0"),
        ("TROO", "A1", "B1", "F1", "M0", "H1", "K0"),
        ("SARG", "A1", "B1", "F1", "N0", "H1", "K0"),
        ("BOSS", "A1", "B1", "F1", "O0", "H1", "K0"),
        ("SPOS", "A1", "B1", "F1", "L0", "G1", "J0"),
    ]
    items = [
        "CLIPA0",
        "SHELA0",
        "MEDIA0",
        "ARM1A0",
        "BKEYA0",
        "YKEYA0",
        "RKEYA0",
        "SHOTA0",
        "MGUNA0",
        "LAUNA0",
        "CSAWA0",
        "ROCKA0",
        "BON1A0",
        "BON2A0",
        "BAR1A0",
        "COLUA0",
        "STIMA0",
        "PLAYN0",
        "SOULA0",
        "SUITA0",
        "TFOGA0",
        "ELECA0",
        "POL5A0",
        "BAL1A0",
        "BAL7A1",
        "MISLA5",  # The marine sees the tail of the departing rocket.
        "MISLC0",
        "PLAYW0",
    ]
    return groups, items


def world_palette():
    """Build the shared world colors and every sector-lighting profile."""
    lighting = bytearray(rgb555(BG) + rgb555(OBJ))
    pier_room = BG.copy()
    pier_room[1] = [[34,28,23], [67,52,40], [116,90,62], [164,135,96]]
    pier_room[0] = [[23,24,24], [46,46,43], [98,100,94], [159,161,149]]
    pier_room[3] = [[30,31,33], [27,45,103], [57,79,139], [134,108,70]]
    pier_room[5] = [[27,28,30], [35,37,39], [45,46,48], [54,54,54]]
    waste_room = BG.copy()
    waste_room[1] = [[24,19,13], [43,34,22], [89,65,38], [133,102,63]]
    waste_room[2] = [[10,15,10], [26,31,21], [40,45,32], [65,70,47]]
    waste_room[6,:3] = [[12,22,12], [17,32,15], [32,51,24]]
    computer_room = BG.copy()
    computer_room[0] = [[11,12,14], [27,28,30], [57,60,61], [159,162,157]]
    computer_room[3] = [[9,10,16], [9,12,31], [12,17,54], [40,54,103]]
    computer_room[5] = [[14,15,17], [22,23,25], [30,31,34], [46,47,46]]
    stair_room = BG.copy()
    stair_room[0] = [[20,24,24], [38,43,42], [58,64,60], [106,111,103]]
    stair_room[1] = [[28,22,16], [65,47,33], [119,92,65], [169,142,105]]
    stair_room[2] = [[27,34,23], [54,66,44], [84,96,68], [114,125,95]]
    stair_room[5] = [[23,26,25], [36,40,38], [49,51,48], [70,70,64]]
    for palette in (BG, pier_room, waste_room, computer_room, stair_room):
        for gain in (7, 10, 13, 16):
            lit = ((palette >> 3)*gain + 8) >> 4
            lit[[3,4,6,7]] = palette[[3,4,6,7]] >> 3
            if palette is pier_room:
                # Preserve the exposed post faces and the lit return wall
                # when viewed through the darker entrance sector.
                for p, minimum in ((0, 13), (1, 15), (5, 13)):
                    lit[p] = ((palette[p] >> 3)*max(gain,minimum) + 8) >> 4
            if palette is waste_room:
                # The brown half of a mixed bank and the adjoining floor
                # stay equally visible on both halves of the zigzag.
                lit[1,2] = ((palette[1,2] >> 3)*max(gain,14) + 8) >> 4
            if palette is stair_room:
                lit[1] = ((palette[1] >> 3)*max(gain,13) + 8) >> 4
                lit[0] = ((palette[0] >> 3)*max(gain,13) + 8) >> 4
                lit[2] = ((palette[2] >> 3)*max(gain,14) + 8) >> 4
            # Split blue/dry floor tiles must match the adjoining dry deck
            # under every room palette and sector light.
            lit[3,0] = lit[5,2]
            lit[6,3] = lit[1,2]  # Brown side of each mixed sludge tile.
            lighting.extend(rgb555(lit << 3))
    # With texture detail hidden, keep the walkable planes apart from walls
    # even in the computer room's darkest sector. Mixed edge tiles share the
    # exact colors of the adjoining carpet, deck, or slime bank.
    geometry = BG.copy()
    geometry[0] = [[29,36,42], [73,87,94], [132,146,147], [182,193,186]]
    geometry[1] = [[38,33,30], [85,68,55], [145,113,80], [197,162,116]]
    # This shared olive ramp also carries the green lamp in an exit switch.
    geometry[2] = [[24,44,24], [56,83,56], [104,140,96], [165,182,137]]
    geometry[5] = [[26,31,38], [48,56,62], [76,83,86], [103,113,114]]
    geometry[3] = [geometry[5,2], [35,53,81], [65,102,141], geometry[1,2]]
    geometry[6] = [[22,34,26], [40,68,44], [76,113,60], geometry[1,2]]
    lighting.extend(rgb555(geometry))
    return lighting


def make_art(w, out):
    from world_sprites import make_projected
    make_projected(w, out)
    textures = used_textures(w)
    for t in textures:
        _, metadata = texture(w, t)
        out.add("wall_info_" + t, bytes(metadata))
    out.add("world_palette", world_palette())
    title = Image.new("RGB",(160,144),"#141619")
    cover = w.patch("TITLEPIC").convert("RGB").resize((160,120),BOX)
    title.paste(Image.blend(cover,cover.filter(ImageFilter.MedianFilter(3)),.70))
    out.add("title", screen(title))
    # The original Phobos artwork is shared by menu, results and death
    # screens. Give the controls an even background in the bottom six rows.
    relief = w.patch("WIMAP0").convert("L").resize((160,144),BOX).filter(ImageFilter.GaussianBlur(1))
    fade = np.clip((96-np.arange(144))/27,0,1)
    shades = np.digitize(np.asarray(relief)*fade[:,None], (40,79,128))
    chart = np.array([[20,22,25],[35,32,32],[49,42,38],[68,54,44]])
    # All UI text uses hardware palette seven, including its background.
    ui = [[20,22,25],[112,58,40],[223,181,116],[249,232,192]]
    out.add("intermission",screen_fixed(Image.fromarray(chart[shades].astype(np.uint8)),
                                        np.array([chart]*7 + [ui])))
    # Keep the original packed HUD record for ROM layout and asset tools.
    # Native play uses tools/status_panel.py and the face bands below.
    dark, rail, lettering, light = ["#" + color for color in WORLD[7]]
    hud = Image.new("RGB", (160, 32), dark)
    draw = ImageDraw.Draw(hud)
    alphabet = {"A":(2,5,7,5,5), "M":(5,7,7,5,5), "O":(2,5,5,5,2),
                "H":(5,5,7,5,5), "E":(7,4,6,4,7), "L":(4,4,4,4,7),
                "T":(7,2,2,2,2), "R":(6,5,6,5,5), "K":(5,5,6,5,5),
                "Y":(5,5,2,2,2), "S":(7,4,7,1,7)}
    for x, label in ((0,"AMMO"), (32,"HEALTH"), (96,"ARMOR"), (128,"KEYS")):
        draw.line((x+1,3,x+1,28), fill=rail)
        for i,ch in enumerate(label):
            xx = x+(33-4*len(label))//2+4*i
            for yy, row in enumerate(alphabet[ch]):
                for k in range(3):
                    if row & (4>>k):
                        draw.point((xx+k,22+yy),fill=lettering)
    # The runtime maps these six tiles only while a keycard is held.
    # Each card also has a different notch visible in low light.
    for i in range(3):
        x = 137 + i*8
        draw.rectangle((x,5,x+5,12),fill=lettering)
        draw.line((x,5,x+5,5),fill=light)
        draw.line((x,8,x+4,8),fill=dark)
        draw.point((x+1+i,11),fill=dark)
    for health in range(5):
        band = bytearray()
        for look in range(3):
            portrait = w.patch("STFST" + str(health) + str(look)).resize(
                (24, 29), NEAREST
            )
            face = Image.new("RGB", (32, 32), "#2a2024")
            face.paste(portrait, (4, 2), portrait)
            if health == 0 and look == 0:
                hud.paste(face, (64, 0))
            # One skin ramp across the portrait keeps noses and cheeks connected.
            face_data = screen_fixed(face, BG[7:8])
            band.extend(face_data[8+16:])
        out.add(f"face_band{health}",band)
    plate = screen_fixed(hud, BG[7:8])
    out.add("hud", rgb555(BG) + bytes([7])*80 + plate[8+80:])
    add_weapon_art(w, out)
    groups, items = world_patch_groups()
    for i, group in enumerate(groups + [(s,) for s in items]):
        names = [group[0] + f for f in group[1:]] if len(group) > 1 else group
        for pose, n in enumerate(names):
            if n not in w.data:
                n = next((q for q in w.data if q.startswith(n[:4])), names[0])
            for scale, h in enumerate((12, 22, 36, 48)):
                obj = w.patch(n)
                if i in (20,27,33):
                    continue
                if i >= 6:
                    # The runtime chooses distance bands for 48-unit scenery
                    # or 24-unit items. Recover each actual patch's height
                    # inside that band, including floor-level shells and clips.
                    nominal = 48 if i in (20,21) else 24
                    h = max(2, min(48, round(h * obj.height / nominal)))
                elif pose == 3:
                    h = max(5, h // 3)
                elif pose == 5:
                    h = max(8, 2*h//3)
                if scale == 0 and i in (0,1,2,5) and pose < 3:
                    tiny, ramp = distant_enemy(i, pose)
                    sprite = metasprite(tiny, tiny.height, 40, indexed_palette=ramp)
                else:
                    palette = soldier_palette(i) if i in (0, 1, 5) else None
                    sprite = metasprite(obj, h, 40, fixed_palette=palette)
                out.add(f"obj_{i}_{pose}_{scale}", sprite)
    return textures
