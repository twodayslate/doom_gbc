"""Bake wall tiles, scaled texture lookups and grid crossings for the tile-map renderer."""

import math
import struct

import numpy as np
from cartridge_art import bpp, texture, wall_source
from wall_geometry import stair_flights
from wad import name


def tile_dictionary(samples, count=136):
    # Quantize 8x8 patches as units. The resulting patterns stay resident in VRAM.
    rng = np.random.default_rng(163)
    flat = (
        samples.reshape(len(samples), -1)
        if samples.ndim == 2
        else samples.reshape(-1, 64)
    )
    train = flat[rng.choice(len(flat), min(8500, len(flat)), replace=False)].astype(np.float32)
    centers = train[rng.choice(len(train), count, replace=len(train) < count)].copy()
    for _ in range(18):
        assignment = (2 * train @ centers.T - (centers * centers).sum(1)).argmax(1)
        for i in range(len(centers)):
            members = train[assignment == i]
            if len(members):
                centers[i] = members.mean(0)
    centers = centers.round().clip(0, 3)
    norm = (centers * centers).sum(1)
    labels = np.concatenate(
        [
            (2 * part.astype(np.float32) @ centers.T - norm).argmax(1)
            for part in np.array_split(flat, 64)
        ]
    )
    return centers.astype(np.uint8), labels.astype(np.uint8)


def nearest_patterns(samples, patterns):
    samples = np.asarray(samples, dtype=np.float32)
    patterns = np.asarray(patterns, dtype=np.float32)
    norm = (patterns * patterns).sum(axis=1)
    return np.concatenate([(2 * batch @ patterns.T - norm).argmax(axis=1)
                           for batch in np.array_split(samples, max(1, len(samples)//512))])


def stripe_axes(patches):
    image = patches.reshape(-1,8,8)
    horizontal = np.max(np.ptp(image,axis=2),axis=1) < .16
    vertical = np.max(np.ptp(image,axis=1),axis=1) < .16
    return horizontal,vertical


def match_walls(samples, atlas):
    codes = nearest_patterns(samples,atlas)
    for src,dst in zip(stripe_axes(samples),stripe_axes(atlas)):
        candidates = np.flatnonzero(dst)
        if src.any() and len(candidates):
            codes[src] = candidates[nearest_patterns(samples[src],atlas[candidates])]
    return codes


def fit_wall_tiles(samples, count, rng):
    def fit(a, n):
        centers = a[rng.choice(len(a),n,replace=len(a)<n)].copy()
        for _ in range(12):
            labels = nearest_patterns(a,centers)
            for i in range(n):
                members = a[labels==i]
                if len(members):
                    centers[i] = members.mean(axis=0)
        return centers

    groups = [np.repeat(np.arange(4,dtype=np.float32)[:,None],64,axis=1)]
    for axis,mask in zip((2,1),stripe_axes(samples)):
        if mask.sum() >= 32:
            stripes = samples[mask].reshape(-1,8,8).mean(axis=axis,keepdims=True)
            stripes = np.repeat(stripes,8,axis=axis).reshape(-1,64)
            groups.append(fit(stripes,28))
    groups.append(fit(samples,count-sum(len(group) for group in groups)))
    return np.concatenate(groups)


def orient_tiles(samples):
    """Train one representative for patches the CGB can mirror in hardware."""
    cells = samples.reshape(-1, 8, 8).copy()
    horizontal = cells[:, :, :4].sum((1, 2)) > cells[:, :, 4:].sum((1, 2))
    cells[horizontal] = cells[horizontal, :, ::-1]
    vertical = cells[:, :4].sum((1, 2)) > cells[:, 4:].sum((1, 2))
    cells[vertical] = cells[vertical, ::-1, :]
    return cells.reshape(-1, 64)


def mirrored_atlas(samples, tiles):
    cells = tiles.reshape(-1, 8, 8)
    bank = np.concatenate([cells, cells[:, :, ::-1], cells[:, ::-1, :], cells[:, ::-1, ::-1]])
    matches = match_walls(samples, bank.reshape(-1, 64))
    return (matches % len(tiles)).astype("uint8"), ((matches // len(tiles)) << 5).astype("uint8")


# World units covered by eight screen pixels, and distance between patch
# centers. At long range the previous 32-unit phase jumps could move a door
# rib half a screen tile in a single step.
WALL_SCALES = ((4,4),(8,4),(12,4),(18,8),(26,8),(38,8),(54,8),(80,8))


def material_footprints(wad, material, half):
    from PIL import Image
    source = wall_source(wad,material).convert("L")
    data = np.asarray(source, dtype=np.float32)
    lo, hi = np.percentile(data, (2, 98))
    # An antialiased luminance image for each projected wall footprint.
    # Index the original texels before quantization. In particular the far
    # mip still contains the rib and lamp highlights in a computer panel.
    y,x = np.indices((128,128))
    tiled = Image.fromarray(data[y % source.height,(x+half*128) % source.width].astype("uint8"))
    raw, (_,period,width,_) = texture(wad, material)
    result = []
    for span,stride in WALL_SCALES:
        scale = max(1,span//8)
        n = 128//stride
        image = tiled.resize((128//scale,128//scale),Image.Resampling.LANCZOS)
        grid = ((np.arange(n)[:,None]+.5)*stride
                + ((np.arange(8)+.5)/8-.5)*span) / scale - .5
        index = np.floor(grid).astype(int)
        fract = (grid-index).astype(np.float32)
        a = np.asarray(image, dtype=np.float32)
        axis = (1-fract)[...,None]*a[index % len(a)] + fract[...,None]*a[(index+1) % len(a)]
        pixels = (axis[:,:,index % len(a)]*(1-fract) + axis[:,:,(index+1) % len(a)]*fract)
        patches = pixels.transpose(2,0,1,3).reshape(n*n,64)
        continuous = np.clip(.08 + (patches-lo)*2.8/max(34,hi-lo),0,3)
        mip = sum(span >= limit for limit in (12,25,48))
        width_mip = 1 << (width-mip)
        offset = 64*sum((1 << width) >> i for i in range(mip))
        shaded = np.frombuffer(raw,np.uint8,width_mip*64,offset).reshape(width_mip,64) & 3
        uv = (grid + .5)*scale
        u = np.floor((uv+128*half)/(1 << (period-width+mip))).astype(int) % width_mip
        v = np.floor(uv*.5).astype(int) % 64
        native = shaded[u[:,None,None,:],v[None,:,:,None]].reshape(n*n,64)
        # An LCD wall tile covers sixteen horizontal PC pixels. Use two
        # color samples across ordinary panels and four on small landmarks.
        # Ray clipping, door sills and the dry/wet contour are independent.
        fine = material.startswith(("SW", "LITE", "DOORTRAK", "EXIT", "DOORBLU", "DOORRED", "DOORYEL"))
        fine |= material in ("STARTAN1", "COMPTILE") or (span >= 26 and material.startswith(("BIGDOOR", "DOOR")))
        side = 2 if fine else 4
        values = (.89 * native + .11 * continuous).reshape(-1, 8//side, side, 8//side, side)
        cells = values.mean(axis=(2, 4))
        # At a distance let the fine relief converge on the material's mean.
        # A two-shade blotch on a distant solid wall reads as another doorway.
        # The jambs, switch backings, and segmented doors retain their silhouette.
        if not fine and material != "NUKE24" and not material.startswith(("BIGDOOR","DOOR","EXIT")):
            mix = min(.20 if material in ("BROWNGRN", "STARG3", "TEKWALL4", "STEP6") else .70, max(0., (span-12)/80))
            cells = cells*(1-mix) + cells.mean()*mix
        result.append(cells.repeat(side, axis=1).repeat(side, axis=2).reshape(-1,64))
    return result


def pier_tiles(wad):
    """Sample BROWN1's horizontal joints and the bevel of a 32-unit post."""
    stone = np.asarray(wad.texture("BROWN1").convert("L"), dtype=float)
    course = stone[:, :32].mean(axis=1)
    course = (course - np.percentile(course, 12)) / np.ptp(np.percentile(course, [12, 85]))
    patches = []
    for face in (3, 2):
        for span, stride in WALL_SCALES:
            centers = (np.arange(128//stride) + .5)*stride
            offsets = ((np.arange(8)+.5)/8-.5)*span
            u = (centers[:,None] + offsets) % 32
            v = (centers[:,None] + offsets).astype(int) % len(course)
            # Keep the seam legible close up. Attenuate its contrast as
            # it falls below a pixel; the vertical chamfer is the last cue.
            relief = np.clip(course[v], 0, 1) * .72 - .54
            relief *= min(1, 30/span)
            grain = stone[:, :32].mean(axis=0)
            grain = np.clip((grain-grain.mean()) / max(1,grain.std()), -1.5,1.5)
            # Keep the recessed end joint while smaller bevels shrink with distance.
            bevel = .32*grain[u.astype(int)] - np.where((u<3) | (u>30), .58, 0.)
            bevel *= min(1, 42/span)
            plane = face + relief[None,:,:,None] + bevel[:,None,None,:]
            patches.append(plane.clip(0,3).reshape(-1,64))
    samples = np.concatenate(patches).round().astype(np.uint8)
    patterns, freq = np.unique(samples, axis=0, return_counts=True)
    ids, tiles = [], []
    for bright, end in ((False, 80), (True, 160)):
        subset = np.flatnonzero((patterns.mean(axis=1)>=1.5) == bright)
        # Native pure shades and silhouettes remain available even when
        # the rest of the level's texture dictionary favors midtones.
        order = subset[np.argsort(-freq[subset], kind="stable")[:12]]
        ids.extend(range(end-len(order), end))
        tiles.extend(patterns[order])
    ids, tiles = np.array(ids, np.uint8), np.array(tiles, np.uint8)
    codes = ids[nearest_patterns(samples, tiles)]
    return ids, tiles, codes.tobytes()


def recess_panel_codes(wad, ids, tiles):
    """Sample STARTAN3's metal rails at final pixel size on backlit walls."""
    source = np.asarray(wad.texture("STARTAN3").convert("L"), dtype=float)
    course = source.mean(axis=1)
    course = (course - np.percentile(course, 15)) / max(1, np.ptp(np.percentile(course, [15,80])))
    codes = bytearray()
    for face in (2.65, 1.32):
        for span, stride in WALL_SCALES:
            centers = (np.arange(128//stride)+.5)*stride
            pos = centers[:,None,None]+((np.arange(32).reshape(8,4)+.5)/32-.5)*span
            rail = np.clip(course[pos.astype(int) % len(course)], -.6, 1).mean(axis=2)
            band = np.clip(face-1.05 + rail*1.15, 0, 3)
            stripe = (pos.astype(int) % 64 < 5).mean(axis=2)
            pixels = (band[None,:,:,None] - .72*stripe[:,None,None,:]).clip(0,3)
            codes.extend(ids[nearest_patterns(pixels.reshape(-1,64), tiles)].astype(np.uint8).tobytes())
    return codes


def panel_tiles(wad, shared_ids, shared):
    """Retain the continuous cross rails on STARG3 at native pixel height."""
    luma = np.asarray(wad.texture("STARG3").convert("L"), float)
    course = luma.mean(axis=1)
    joint = np.clip((99-course)/27, 0, 1)
    column = np.clip((99-luma.mean(axis=0))/17, 0, 1)
    ids, tiles = [], []
    # These eight slots on each side of the atlas sit clear of the stair
    # lips and pier tiles. A narrow joint can land on any of eight LCD rows.
    for first, face in ((52,1),(132,2)):
        for row in range(8):
            tile = np.full((8,8),face,np.uint8)
            tile[row] = face-1
            ids.append(first+row)
            tiles.append(tile.ravel())
    atlas = np.vstack((shared,tiles))
    lookup = np.r_[shared_ids,ids].astype(np.uint8)
    pages = bytearray()
    for face in (2,1):
        for span,stride in WALL_SCALES:
            centers = (np.arange(128//stride)+.5)*stride
            # Average coverage within each LCD pixel so distant rails fade.
            texels = centers[:,None,None] + ((np.arange(32)+.5)/32-.5).reshape(1,8,4)*span
            texels = np.floor(texels).astype(int) & 127
            rail = joint[texels].mean(axis=2)
            seam = column[texels].mean(axis=2)
            relief = np.maximum(rail[None,:,:,None], seam[:,None,None,:]*.67)
            samples = (face-relief).reshape(-1,64)
            pages.extend(lookup[nearest_patterns(samples,atlas)].tobytes())
    return np.asarray(ids), np.asarray(tiles), bytes(pages)


def projection_addresses():
    lines = []
    for part in ("<", ">"):
        for start in range(0,512,8):
            words = [f"{part}(_perf_row+{128*max(0,min(63,height-255+32))})"
                     for height in range(start,start+8)]
            lines.append("        .db " + ",".join(words))
    return "\n".join(lines) + "\n"


def make_performance_art(wad, out, names, header):
    from collections import Counter
    from wall_geometry import level_chunks
    wide = [material for material in names if wad.texture(material).width >= 256]
    halves = list(names) + wide
    if len(halves) + 4 > 112:
        raise ValueError("Wall material records overlap the intersection page pointers")
    usage = [Counter(name(k) for side in struct.iter_unpack("<hh8s8s8sH",
                     level_chunks(wad,1,i)["SIDEDEFS"]) for k in side[2:5] if name(k) != "-")
             for i in range(1,10)]
    palettes = [texture(wad, material)[1][0] for material in halves]
    rng = np.random.default_rng(622)
    local_patterns, local_codes, frequencies = [], [], []
    for i,material in enumerate(halves):
        scales = material_footprints(wad,material,int(i>=len(names)))
        # Weight by projected scale as well as the number of UV addresses.
        samples = np.concatenate([a[rng.choice(len(a), size=n, replace=n>len(a))]
                                  for a,n in zip(scales,(800,850,700,650,620,570,490,400))])
        patterns = fit_wall_tiles(samples,256,rng)
        local_patterns.append(patterns)
        frequencies.append(np.bincount(nearest_patterns(samples,patterns),minlength=256))
        local_codes.append(match_walls(np.concatenate(scales),patterns).astype("uint8"))
    # Ordinary panels have only four shade samples per tile. Give their
    # most common patterns the same native tile IDs on every map, so wall
    # columns can use ROM bytes directly. Keep a map-specific atlas and
    # hardware reflection flags for interactive and light-bearing surfaces.
    detailed = np.array([mat.startswith(("SW", "LITE", "DOOR", "BIGDOOR", "EXIT"))
                         or mat in ("STARTAN1", "COMPTILE") for mat in halves])
    patterns = np.concatenate(local_patterns)
    freq = np.concatenate(frequencies)
    coarse = np.repeat(~detailed, 256)
    coarse_tiles = np.rint(patterns[coarse]).clip(0, 3).astype(np.uint8)
    distinct, inv = np.unique(coarse_tiles, axis=0, return_inverse=True)
    weight = np.bincount(inv, weights=freq[coarse])
    palette = []
    for bright in (False, True):
        candidates = np.flatnonzero((distinct.mean(1) >= 1.5) == bright)
        chosen = candidates[np.argsort(-weight[candidates], kind="stable")[:38]]
        palette.append(distinct[chosen])
    shared = np.concatenate(palette)
    shared_ids = np.r_[np.arange(len(palette[0])), 80 + np.arange(len(palette[1]))]
    flat_ids = [int(shared_ids[np.flatnonzero((shared == shade).all(axis=1))[0]]) for shade in (1, 2, 3)]
    # An entire short face can fall between two pixels of the same tile row.
    # Only twelve interior intervals are distinct under vertical reflection.
    intervals = {}
    clip = np.zeros((8,8),np.uint8)
    slots = iter((*range(38,44),*range(118,124)))
    for top in range(1,7):
        for bottom in range(top+1,8):
            key = min((top,bottom),(8-bottom,8-top))
            if key not in intervals:
                intervals[key] = next(slots)
            clip[top,bottom] = intervals[key] | (128 if key!=(top,bottom) else 0)
    header.with_name("flat_walls.inc").write_text(
        f"#define FLAT_WALL_BLACK {int(shared_ids[np.flatnonzero((shared == 0).all(axis=1))[0]])}\n"
        f"#define FLAT_WALL_SHADOW {flat_ids[0]}\n#define FLAT_WALL_LIGHT {flat_ids[1]}\n"
        f"#define FLAT_WALL_HIGHLIGHT {flat_ids[2]}\n#define FLAT_PIER_MATERIAL {len(halves)}\n"
        f"#define FLAT_GREEN_PANEL {halves.index('STARG3')}\n#define FLAT_TAN_PANEL {halves.index('STARTAN3')}\n"
        f"#define FLAT_CARPET_RISER {len(halves)+3}\n"
        + "static const uint8_t step_clip[]={"+",".join(map(str,clip.flat))+"};\n"
    )
    pier_ids, pier_patterns, pier_codes = pier_tiles(wad)
    panel_ids, panel_patterns, panel_codes = panel_tiles(wad,shared_ids,shared)
    maps = [[] for _ in halves]
    translations = []
    for level,used in enumerate(usage):
        weights = np.concatenate([freq * used[mat] * fine for mat, freq, fine in zip(halves,frequencies,detailed)]).astype(float)
        samples = orient_tiles(patterns[rng.choice(len(patterns),12500,p=weights/weights.sum())])
        tiles = np.empty((160,64),np.uint8)
        for bright, common in enumerate(palette):
            start = bright*80
            tiles[start:start+len(common)] = common
            eligible = samples[(samples.mean(1) >= 1.5) == bool(bright)]
            budget = 80-len(common)
            # At this scale complex switches and frames benefit from full
            # two-dimensional patterns in the remaining tile slots.
            centers = eligible[rng.choice(len(eligible), budget)].copy()
            for _ in range(12):
                labels = nearest_patterns(eligible, centers)
                for tile in range(budget):
                    members = eligible[labels == tile]
                    if len(members):
                        centers[tile] = members.mean(0)
            tiles[start+len(common):start+80] = np.rint(centers).clip(0,3)
        chunks = level_chunks(wad, 1, level+1)
        vertices = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
        piers = square_piers(struct.iter_unpack("<7H", chunks["LINEDEFS"]), vertices, sides)
        if piers:
            tiles[pier_ids] = pier_patterns
        if "STARG3" in used or piers:
            tiles[panel_ids] = panel_patterns
        # Facing down a flight exposes the horizontal slabs. Looking up
        # exposes bronze faces. VRAM Y-flip places the downhill contact
        # shadow on the far side of the crest.
        y = np.indices((8,8))[0]
        for (top,bottom),slot in intervals.items():
            tiles[slot] = np.where((y>=top)&(y<bottom),2,0).ravel()
        for rim in range(8):
            for first, near, far in ((44,1,2),(60,2,1)):
                tiles[first+rim] = np.where(y<rim,near,np.where(y==rim,3,
                    np.where(y==rim+1,0,far))).ravel()
            tiles[124+rim] = np.where(y==rim,3,np.where(y==rim+1,1,2)).ravel()
            # The upper part of this tile is the dark horizontal tread.
            # Only pixels below the projected crest belong to the riser.
            tiles[140+rim] = np.where(y<rim,0,np.where(y==rim,3,2)).ravel()
        world = b"".join(bpp(t.reshape(8,8)) for t in tiles)
        y, x = np.indices((8, 8))
        edges = bytearray()
        for outside, inside in ((0, 2), (1, 2), (0, 1)):
            for slope in (0, 2, 4, 8):
                for start in range(8):
                    wall = y + .5 >= start + slope * (x - 3.5) / 8
                    edges.extend(bpp(np.where(wall, inside, outside)))
        out.add(f"perfAtlas{level}", world)
        if level == 0:
            out.add("perfWallEdges", bytes(edges))
        out.add(f"perfFinish{level}", bytes([80]))
        # Texture translations share a ROM bank with their UV samples.
        ids, flips = mirrored_atlas(patterns,tiles)
        lookup = ids.reshape(len(halves),256)
        reflections = flips.reshape(len(halves),256)
        translation = []
        for i,material in enumerate(halves):
            if not detailed[i]:
                translation.append(255)
            elif material in used:
                translation.append(2*len(maps[i]))
                maps[i].append(lookup[i].tobytes() + reflections[i].tobytes())
            else:
                translation.append(0)
        translations.append(bytes([*translation, 255, 255, 255, translation[names.index("STEP1")]]))
    out.add("perfTranslations",b"".join(translations))
    # The base metal and brushed-steel bands of STARTAN3 are each a
    # physical 32-unit panel. Select them by wall U once per column.
    def column_style(mat):
        if mat.startswith(("SW1", "SW2")):
            return 16
        if mat == "STARTAN3":
            return 128
        if mat == "COMPTILE":
            return 64 | 8
        if mat == "STEP6":
            return 8
        if mat.startswith("BIGDOOR") and mat != "BIGDOOR4":
            return 32
        return 64 if mat in ("STARG1", "STONE2", "STONE3") else 0

    out.add("perfPal", bytes(p | column_style(mat) for p,mat in zip(palettes,halves))
            + bytes([1,2,128,palettes[names.index("STEP1")]]))
    for i,codes in enumerate(local_codes):
        if halves[i] == "STARG3":
            out.add(f"perfTex{i}",panel_codes)
            continue
        if not detailed[i]:
            native = shared_ids[match_walls(local_patterns[i], shared)]
            codes = native[codes].astype(np.uint8)
        assert len(codes) == 4352
        dim = b""
        if halves[i] in SHADED:
            # Preserve the major bands while lowering the average shade.
            variants = shared_ids[match_walls(np.maximum(0,shared.astype(float)*.67-.12),shared)]
            shade = np.zeros(160,np.uint8)
            shade[shared_ids] = variants
            dim = shade[codes].tobytes()
        out.add(f"perfTex{i}",codes.tobytes() + dim + b"".join(maps[i]))

    out.add(f"perfTex{len(halves)}", pier_codes)

    out.add("perfTexRecessPanel", recess_panel_codes(wad, np.r_[shared_ids,panel_ids,pier_ids],
            np.vstack((shared,panel_patterns,pier_patterns))))

    # Doom projects to a 320 x 168 play area with a focal length of 160.
    # Map that projection independently onto the two native display axes.
    vertical_focal = 160 * 112 / 168
    angles = [
        round(math.atan((8 * x + 4 - 80) / 80) * 256 / math.tau) for x in range(20)
    ]
    cosine = [round(256 * math.cos(a * math.tau / 256)) for a in angles]
    # Precompute ordered grid crossings for sixteen fractional camera positions.
    for phase in range(16):
        ox, oy = 2 + 4 * (phase & 3), 2 + 4 * (phase >> 2)
        for group in range(5):
            data = bytearray()
            for heading in range(group * 16, min(65, group * 16 + 16)):
                theta = heading * math.tau / 256
                dx, dy = math.cos(theta), math.sin(theta)
                tx = (
                    ((16 - ox) if dx > 0 else ox) / abs(dx)
                    if abs(dx) > 1e-9
                    else math.inf
                )
                ty = (
                    ((16 - oy) if dy > 0 else oy) / abs(dy)
                    if abs(dy) > 1e-9
                    else math.inf
                )
                steps, hits = bytearray(), bytearray()
                for _ in range(96):
                    if tx < ty:
                        dist, step, u = tx, (1 if dx > 0 else -1), oy + dy * tx
                        tx += 16 / abs(dx)
                    else:
                        dist, step, u = ty, (64 if dy > 0 else -64), ox + dx * ty
                        ty += 16 / abs(dy)
                    steps.append(step & 255)
                    hits.extend((min(255, round(dist / 4)), round(u) & 255))
                # A ray is straight-line SM83 code. HL is the cell pointer,
                # BC and DE are signed strides, and A holds the current sector.
                # CALL NZ enters WRAM only when the ray crosses a sector edge.
                program = bytearray()
                for step in steps:
                    program.extend((0x09 if step & 1 else 0x19, 0xbe, 0xc4, 0x02, 0xd6))
                # Every neighboring screen ray differs by at most four bearing
                # units. A shared prefix reaches exactly the same grid cells.
                # Count both signed directions, including quadrant boundaries.
                common = len(steps)
                for delta in (-4,-3,-2,2,3,4):
                    angle = (heading+delta)*math.tau/256
                    vx,vy = math.cos(angle),math.sin(angle)
                    sx,sy = (1 if vx>0 else -1),(64 if vy>0 else -64)
                    dx0 = (16-ox if vx>0 else ox)/abs(vx) if abs(vx)>1e-9 else math.inf
                    dy0 = (16-oy if vy>0 else oy)/abs(vy) if abs(vy)>1e-9 else math.inf
                    for k in range(common):
                        x_step = dx0 < dy0
                        if (sx if x_step else sy)&255 != steps[k]:
                            common = k
                            break
                        if x_step: dx0 += 16/abs(vx)
                        else: dy0 += 16/abs(vy)
                data.append(2*common)
                data.extend(program + hits)
            out.add(f"perfRay{phase * 5 + group}", data)
    cuts = [(a[0]+b[0])/2*vertical_focal/8 for a,b in zip(WALL_SCALES,WALL_SCALES[1:])]
    page = 0
    mip_pages = []
    for _,stride in WALL_SCALES:
        mip_pages.append(page | (128 if stride==8 else 0))
        page += (128//stride)**2//256

    def array(t, n, values):
        linkage = "" if n == "perf_row" else "static "
        return f"{linkage}const {t} {n}[]={{" + ",".join(map(str, values)) + "};\n"

    tables = array("int8_t", "perf_angle", angles)
    halves_table = array(
        "uint8_t",
        "perf_other_half",
        [len(names) + wide.index(m) if m in wide else i for i, m in enumerate(names)]
        + list(range(len(names), len(halves)+4)),
    )

    header.with_name("material_halves.inc").write_text(halves_table)
    tables += '#include "material_halves.inc"\n'

    # Preserve each four-unit DDA distance near the camera. Coarser far
    # buckets occupy the remainder of the 128-entry projection row.
    bins = [z if z < 64 else (64+(z-64)//2 if z < 128 else 96+(z-128)//4) for z in range(256)]
    depths = [max(4, 4*d if d < 64 else (258+8*(d-64) if d < 96 else 518+16*(d-96))) for d in range(128)]
    scale = []
    for z in range(256):
        scale.extend((round(-104*z*4/vertical_focal) & 255, round(16*z*4/vertical_focal),
                      mip_pages[sum(4*z>=cut for cut in cuts)],bins[z]))
    tables += array("uint8_t","perf_scale",scale[0::4] + scale[1::4] + scale[2::4])
    # Index by quantized perpendicular depth and signed sector height relative to the eye.
    tables += array(
        "uint8_t",
        "perf_z",
        [min(255, (r * c + 128) // 256) for c in cosine[:10] for r in range(256)],
    )
    tables += array(
        "uint8_t",
        "perf_row",
        [
            max(0, min(159, round(56 - (8 * h - 41) * vertical_focal / depths[d])))
            for h in range(-32, 32)
            for d in range(128)
        ],
    )
    header.write_text(tables)
    from geometry_spans import geometry_tables
    header.with_name("geometry_tables.inc").write_text(geometry_tables(depths, bins, vertical_focal, cosine[:10]))
    # The lit olive panels use the same projected UV pages as the gray
    # steel. The extra material record only changes the native palette.
    return [f"perfTex{i}" for i in range(len(halves)+1)] + [
        f"perfTex{names.index('STARG3')}", "perfTexRecessPanel", f"perfTex{names.index('STEP1')}"]


def crossing_corrections(shape):
    """Project an entry point on a grid edge onto its original linedef."""
    tangent_angle = ((shape - 1) >> 8) * math.tau / 256
    offset = ((shape - 1) & 255) - 64
    tx, ty = math.cos(tangent_angle), math.sin(tangent_angle)
    nx, ny = -ty, tx
    heading = np.arange(32)[:, None] * math.tau / 32
    dx, dy = np.cos(heading), np.sin(heading)
    along = 2 * np.arange(8) + 1
    rows = []
    for vertical in (False, True):
        x = np.where(dx < -1e-9, 16, 0) if vertical else np.where(dx < -1e-9, 16-along, along)
        y = np.where(dy < -1e-9, 16-along, along) if vertical else np.where(dy < -1e-9, 16, 0)
        x, y = x-8, y-8
        denom = dx*nx + dy*ny
        dt = np.divide(offset - (x*nx+y*ny), denom, out=np.zeros((32,8)), where=abs(denom)>0.18)
        du = tx*x + ty*y - (x if abs(tx) >= abs(ty) else y) + dt*(dx*tx + dy*ty)
        valid = (abs(dt) <= 18) & (abs(denom) > 0.18)
        range_delta = np.where(valid, np.rint(dt/4), 0).astype(int)
        texture_delta = np.where(valid, np.rint(du), 0).clip(-8,7).astype(int)
        rows.append(((range_delta & 15) << 4) | (texture_delta & 15))
    return np.stack(rows, axis=1).astype(np.uint8).tobytes()


# Common wall families have a second UV grid for their unlit faces.
# Indicators, metal trim and moving door faces keep their highlights.
SHADED = {"BROWN1","BROWN96","BROWNGRN","STARTAN3","SLADWALL","STONE",
          "STONE2","SUPPORT2","STARTAN2","STARG1","METAL1","COMPTALL","STONE3",
          "STARGR1","GRAYTALL","GRAY5","BROWN144","STARG3","TEKWALL4"}


def surface_anchor_byte(mat, sector, v, axis, *, pier=False, lit_pier_room=False):
    """Shared native V origin and authored directional shade encoding."""
    if mat == 'STARTAN3' and lit_pier_room and sector[4] >= 192:
        return v & 127
    if pier:
        return (v & 127) | (128 if axis else 0)
    if mat == 'BROWNGRN' and name(sector[2]) in ('FLOOR5_2', 'NUKAGE3'):
        return (v & 127) | (128 if axis else 0)
    light = sector[4]
    dim = mat in SHADED and (light < 112 or (light < 224 and not axis))
    return (v & 127) | (128 if dim else 0)


def square_piers(lines, verts, sides):
    """Find the four opaque BROWN1 faces of a free-standing square support."""
    edges = {}
    for a, b, _, _, _, right, left in lines:
        if left == 65535 and right != 65535 and name(sides[right][4]) == "BROWN1":
            edges[verts[a], verts[b]] = right
    result = set()
    for (a, b), side in edges.items():
        length = b[0] - a[0]
        if a[1] != b[1] or not 16 <= length <= 64:
            continue
        for dy in (length, -length):
            c, d = (b[0], b[1]+dy), (a[0], a[1]+dy)
            rest = ((b, c), (c, d), (d, a))
            if all(edge in edges for edge in rest):
                result.update([side, *(edges[edge] for edge in rest)])
    return result


def coarse_wall_faces(lines, sides, sectors, materials):
    """Yield opaque far faces from geometry, including closed moving planes.

    A raised block and a shut door both close a portal. The source heights
    select its visible upper or lower sidedef; a texture name never decides
    whether the boundary exists. Retain the opposite sector for the live
    opening test when a door or floor subsequently moves.
    """
    for a, b, flags, _special, _tag, right, left in lines:
        for a, b, front, back in ((a, b, right, left), (b, a, left, right)):
            if front == 65535:
                continue
            sector = sides[front][-1]
            floor, ceiling = sectors[sector][:2]
            if back == 65535:
                field, shutter = 4, 0
            else:
                other = sides[back][-1]
                far_floor, far_ceiling = sectors[other][:2]
                if ceiling <= floor or far_ceiling > far_floor:
                    continue
                shutter = other + 1
                if far_floor > floor and name(sides[front][3]) in materials:
                    field = 3
                elif far_ceiling < ceiling and name(sides[front][2]) in materials:
                    field = 2
                elif name(sides[front][4]) in materials:
                    field = 4
                else:
                    continue
            if name(sides[front][field]) in materials:
                yield a, b, flags, front, back, field, shutter


def surface_material_helpers(chunks, verts, names, pier_id):
    """Share atlas family selection and source-side shading with finite faces."""
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
    ids = {material: i for i, material in enumerate(names)}
    # SW1STRTN is the original STARTAN1 backing with a separate WAD control
    # patch. Use the same warm panel around the controls and keep the pale
    # finish outside the switch rooms for the original lit door jambs.
    switch_rooms = {s[-1] for s in sides if name(s[4]) == "SW1STRTN"}
    def finish(mat, sector):
        return "SW1STRTN" if mat == "STARTAN1" and sector in switch_rooms else mat
    piers = square_piers(lines, verts, sides)
    pier_rooms = {sides[i][-1] for i in piers}
    def face_material(mat, sector, side, back):
        if (mat == "STEP1" and back != 65535 and name(sectors[sector][2]) == "FLAT14"
                and name(sectors[sides[back][-1]][2]) == "FLAT14"
                and sectors[sides[back][-1]][0] > sectors[sector][0]):
            return pier_id + 3
        if mat == "STARTAN3" and sector in pier_rooms and sectors[sector][4] >= 192:
            return pier_id + 2
        if side in piers:
            return pier_id
        if mat == "STARG3" and sectors[sector][4] >= 160:
            return pier_id + 1
        return ids[finish(mat,sector)]
    def anchor_byte(mat, sector, v, side, axis):
        return surface_anchor_byte(mat, sectors[sector], v, axis,
            pier=side in piers, lit_pier_room=sector in pier_rooms)
    return finish, face_material, anchor_byte


def surface_map(chunks, verts, names, width, height, key, out, pier_id, shared_blocks):
    """Index oriented Doom surfaces near ray crossings in 16-unit cells.

    A 128-unit block stores sixty-four (material, U bias, axis/sign, V anchor)
    descriptors. Share identical blocks, including the empty space between
    disconnected rooms. The renderer loads one local window at a time.
    """
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    ids = {material: i for i, material in enumerate(names)}
    lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
    _, step_sectors = stair_flights(lines, sides, sectors)
    finish, face_material, anchor_byte = surface_material_helpers(chunks, verts, names, pier_id)
    w, h = 8 * width, 8 * height
    grid = np.zeros((h, w, 4), np.uint8)
    best = np.full((h, w), np.inf)
    # At a right-angle junction a single collision cell can be entered
    # through two different opaque sidedefs. Keep a candidate per edge.
    edge_distance = np.full((2, h, w), np.inf)
    edge_face = np.zeros((2, h, w, 4), np.uint8)
    split_materials = {}
    shapes = np.zeros((h, w), np.int32)
    for a, b, flags, _, _, right, left in lines:
        ax, ay = verts[a]
        bx, by = verts[b]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if not length:
            continue
        x0 = max(0, (min(ax, bx) - 48) // 16)
        x1 = min(w, (max(ax, bx) + 48) // 16 + 1)
        y0 = max(0, (min(ay, by) - 48) // 16)
        y1 = min(h, (max(ay, by) + 48) // 16 + 1)
        x = (np.arange(x0, x1) * 16 + 8)[None, :]
        y = (np.arange(y0, y1) * 16 + 8)[:, None]
        along = np.clip(((x - ax) * dx + (y - ay) * dy) / (length * length), 0, 1)
        dist = (x - ax - along * dx) ** 2 + (y - ay - along * dy) ** 2
        cross = dx * (y - ay) - dy * (x - ax)
        for front, back, reverse in ((right, left, False), (left, right, True)):
            if front == 65535:
                continue
            uoff, voff, upper, lower, middle, sector = sides[front]
            floor, ceil = sectors[sector][:2]
            bf, bc = sectors[sides[back][-1]][:2] if back != 65535 else (floor, ceil)
            middle, upper, lower = map(name, (middle, upper, lower))
            if middle in ids:
                mat = middle
                anchor = (
                    (floor + out.read("wall_info_" + mat, 4)[3]) if flags & 16 else ceil
                )
            elif upper in ids and (bc < ceil or bf == bc):
                mat = upper
                anchor = ceil if flags & 8 else bc + out.read("wall_info_" + mat, 4)[3]
            elif lower in ids and (bf > floor or bf == bc):
                mat = lower
                anchor = ceil if flags & 16 else bf
            else:
                continue
            # Prefer the side visible from the cell, while admitting the back
            # of an impassable boundary (the DDA records the cell entered).
            # The ray stores the cell it entered. At two open sectors stacked
            # above one another, that cell must supply the face seen FROM the
            # preceding sector. The reverse side can use a different finish.
            facing = 1 if reverse else -1
            if floor < ceil and bf < bc and max(floor, bf) >= min(ceil, bc):
                facing = -facing
            side_penalty = (
                np.where(cross * facing > 0, 20**2, 0)
                if back != 65535
                else 0
            )
            score = dist + side_penalty
            target = best[y0:y1, x0:x1]
            take = (score < target) & (dist <= 48**2)
            target[take] = score[take]
            axis = abs(dy) > abs(dx)
            sign = (-1 if reverse else 1) * (1 if (dy if axis else dx) >= 0 else -1)
            # Extend the directed texture coordinate to the cell center using
            # the infinite line; this keeps offsets continuous across blocks.
            coord = ((x - ax) * dx + (y - ay) * dy) / length
            origin = (
                uoff
                + (length - coord if reverse else coord)
                - sign * (y if axis else x)
            )
            material_id = face_material(mat, sector, front, back)
            stair_edge = (back != 65535 and bf > floor and mat == lower
                          and sides[back][-1] in step_sectors)
            if (back == 65535 or stair_edge) and (dx == 0 or dy == 0):
                index = int(axis)
                distances = edge_distance[index, y0:y1, x0:x1]
                valid = (dist < distances) & (dist <= 12**2)
                distances[valid] = dist[valid]
                edge = edge_face[index, y0:y1, x0:x1]
                edge[:,:,0][valid] = material_id
                edge[:,:,1][valid] = np.rint(origin).astype(int)[valid] & 255
                edge[:,:,2][valid] = index | (2 if sign < 0 else 0)
                edge[:,:,3][valid] = anchor_byte(mat,sector,anchor+voff,front,axis)
            dst = grid[y0:y1, x0:x1]
            face_anchor = anchor_byte(mat,sector,anchor+voff,front,axis)
            if mat == upper and lower in ids and bf > floor and back != 65535:
                lower_anchor = ceil if flags & 16 else bf
                lower_face = anchor_byte(lower,sector,lower_anchor+voff,front,axis)
                delta = ((lower_face-face_anchor) & 127) | ((lower_face^face_anchor) & 128)
                pair = (material_id, face_material(lower,sector,front,back), delta)
                material_id = 128 + split_materials.setdefault(pair,len(split_materials))
            if material_id >= 192:
                raise ValueError((key,"too many upper/lower sidedefs"))
            dst[:, :, 0][take] = material_id
            period = out.read("wall_info_" + mat, 4)[1]
            dst[:, :, 1][take] = (
                np.rint(origin).astype(int) & min(255, (1 << period) - 1)
            )[take]
            dst[:, :, 2][take] = (1 if axis else 0) | (2 if sign < 0 else 0)
            dst[:, :, 3][take] = face_anchor
            shape = shapes[y0:y1, x0:x1]
            shape[take] = 0
            if dx and dy or (ax if not dx else ay) % 16:
                direction = 1 if (dy if axis else dx) >= 0 else -1
                tx, ty = direction*dx/length, direction*dy/length
                angle = round(math.atan2(ty, tx)*256/math.tau) & 255
                offset = np.rint((ax-x)*(-ty)+(ay-y)*tx).astype(int)
                nearby = take & (dist <= 16**2)
                shape[nearby] = 1 + (angle << 8) + 64 + offset[nearby]
    pairs = list(split_materials)
    out.add(key+"splitfaces", b"".join(bytes(p[i] for p in pairs).ljust(128, bytes(1))
                                        for i in range(3)))
    # Reserve ID zero for aligned walls. The six spare flag bits identify
    # common local line shapes without enlarging the surface descriptors.
    kinds, counts = np.unique(shapes[shapes != 0], return_counts=True)
    selected = kinds[np.argsort(-counts, kind="stable")[:63]]
    ids_by_shape = np.zeros(65536+256, np.uint8)
    if len(selected):
        # Rare diagonals share the closest quantized plane. Weight angular
        # error by the eight-unit distance from cell center to edge.
        angles = ((kinds-1) >> 8)[:, None]
        angles_selected = ((selected-1) >> 8)[None, :]
        angle_error = (angles - angles_selected + 128) % 256 - 128
        offsets = ((kinds-1) & 255)[:, None] - ((selected-1) & 255)[None, :]
        distance = (angle_error / 4)**2 + offsets**2
        ids_by_shape[kinds] = 1 + distance.argmin(axis=1)
    grid[:, :, 2] |= ids_by_shape[shapes] << 2
    correction_pages = []
    tables = [bytes(512)] + [crossing_corrections(int(k)) for k in selected]
    for start in range(0, len(tables), 16):
        page = key + "intersections" + str(start // 16)
        out.add(page, b"".join(tables[start:start+16]))
        correction_pages.append(page)
    # The 64 most frequent alternatives fit in the spare material IDs.
    # Only ambiguous, aligned opaque walls enter the dispatch table.
    corners = {}
    for iy, ix in zip(*np.where(np.isfinite(edge_distance).all(axis=0) & (shapes == 0))):
        primary = grid[iy, ix]
        axis = primary[2] & 1
        if primary[0] >= 128 or primary[0] != edge_face[axis, iy, ix, 0]:
            continue
        alt = edge_face[1-axis, iy, ix]
        record = (int(primary[0]), *map(int, alt))
        corners.setdefault(record, []).append((iy, ix))
    # A tread is only four cells wide in Hangar. Its front must keep the
    # riser material when its side stringer meets it in a corner cell.
    step_id = ids.get("STEP6", -1)
    records = sorted(corners, key=lambda r: (step_id not in (r[0],r[1]), -len(corners[r])))[:64]
    for i, record in enumerate(records):
        ys, xs = zip(*corners[record])
        grid[ys, xs, 0] = 192 + i
    out.add(key+"corners", bytes(r[0] for r in records).ljust(64, bytes(1))
            + b"".join(bytes(r[1:]) for r in records).ljust(256, bytes(1)))
    # Outside the local 16-unit traversal window, continue against a compact
    # 64-unit grid of opaque Doom boundaries. Keep their source heights.
    coarse = np.zeros((height * 2, width * 2), np.uint8)
    nearest = np.full(coarse.shape, np.inf)
    profiles = [(0, 0, 0)]
    kinds = {}
    faces = {}
    from collections import Counter
    for a, b, flags, right, left, field, shutter in coarse_wall_faces(lines, sides, sectors, ids):
        sector = sides[right][-1]
        material = name(sides[right][field])
        ax, ay = verts[a]
        bx, by = verts[b]
        dx, dy = bx - ax, by - ay
        if not (dx or dy):
            continue
        x0 = max(0, (min(ax, bx) - 45) // 64)
        x1 = min(width * 2, (max(ax, bx) + 45) // 64 + 1)
        y0 = max(0, (min(ay, by) - 45) // 64)
        y1 = min(height * 2, (max(ay, by) + 45) // 64 + 1)
        x = (np.arange(x0, x1) * 64 + 32)[None, :]
        y = (np.arange(y0, y1) * 64 + 32)[:, None]
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
        distance = (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2
        target = nearest[y0:y1, x0:x1]
        take = (distance < target) & (distance <= 45**2)
        if not take.any():
            continue
        material = finish(material,sector)
        material_id = face_material(material,sector,right,left)
        key3 = (material_id, abs(dy) > abs(dx), *sectors[sector][:2], shutter)
        if key3 not in kinds:
            kinds[key3] = len(profiles)
            profiles.append((material_id | (128 if abs(dy)>abs(dx) else 0), sector, shutter))
        axis = abs(dy) > abs(dx)
        sign = 1 if (dy if axis else dx) >= 0 else -1
        su,sv,_,_,_,_ = sides[right]
        floor,ceiling = sectors[sector][:2]
        texture_height = out.read("wall_info_"+material,4)[3]
        if field == 2:
            anchor = ceiling if flags & 8 else sectors[sides[left][-1]][1] + texture_height
        elif field == 3:
            anchor = ceiling if flags & 16 else sectors[sides[left][-1]][0]
        else:
            anchor = floor + texture_height if flags & 16 else ceiling
        bias = (su-sign*(ay if axis else ax)) & 255
        face = (bias,int(axis) | (2 if sign<0 else 0),anchor_byte(material,sector,anchor+sv,right,axis))
        faces.setdefault(kinds[key3],Counter())[face] += max(1,round(math.hypot(dx,dy)))
        target[take] = distance[take]
        coarse[y0:y1, x0:x1][take] = kinds[key3]
    if len(profiles) > 256:
        raise ValueError((key, len(profiles)))
    # While marching the coarse grid the CPU already has this ROM bank
    # mapped. Append page-indexed sidedef properties after its final row.
    geometry = coarse.tobytes()
    profile_offset = (len(geometry) + 255) & ~255
    out.add(key + "far", geometry.ljust(profile_offset, bytes(1))
            + bytes(m for m,_,_ in profiles).ljust(256,bytes(1))
            + bytes(sec for _,sec,_ in profiles).ljust(256,bytes(1))
            + b"".join(bytes(faces[i].most_common(1)[0][0][field] if i in faces else 0
                             for i in range(len(profiles))).ljust(256,bytes(1)) for field in range(3))
            + bytes(door for _,_,door in profiles).ljust(256,bytes(1)))
    indices = []
    for row in range(height):
        for col in range(width):
            block = grid[8 * row : 8 * row + 8, 8 * col : 8 * col + 8].tobytes()
            indices.append(shared_blocks.setdefault(block, len(shared_blocks)))
    return indices, correction_pages
