"""Bake a low-contrast, perspective-correct deck into native background tiles."""

import numpy as np

from cartridge_art import bpp

# Bank 1 also holds the HUD, sky, carpet, and three marine portraits.
DECK_IDS = [4, 6, 7, 8, *range(17, 32), *range(80, 88)]


def plane_features(patches):
    image = patches.reshape(-1, 8, 8).astype(np.float32)
    # Include coverage at tile boundaries and along each axis. A thin line
    # in the source should continue into the next tile after the atlas fit.
    return np.concatenate((image.reshape(-1,64), .9*image[:,::7,:].reshape(-1,16),
                           .9*image[:,:,::7].reshape(-1,16), 2*image.mean(1),
                           2*image.mean(2), 6*image.mean((1,2))[:,None]), axis=1)


def plane_variants(patterns):
    tiles = patterns.reshape(-1,8,8)
    return np.concatenate((tiles, tiles[:,:,::-1], tiles[:,::-1],
                           tiles[:,::-1,::-1])).reshape(-1,64)


def fit_plane(samples, count, rng):
    from performance_art import nearest_patterns, orient_tiles
    train = samples[rng.choice(len(samples), 20000, replace=False)].astype(np.float32)
    features = plane_features(train)
    centers = orient_tiles(train[rng.choice(len(train), count, replace=False)])
    centers[0] = 0   # reuse the resident solid tile in the far field
    for _ in range(12):
        chosen = nearest_patterns(features, plane_features(plane_variants(centers)))
        for index in range(1, count):
            members = []
            for flip in range(4):
                group = train[chosen == index + count*flip].reshape(-1,8,8)
                if len(group):
                    step_y = -1 if flip & 2 else 1
                    step_x = -1 if flip & 1 else 1
                    members.append(group[:,::step_y,::step_x].reshape(-1,64))
            if members:
                centers[index] = np.concatenate(members).mean(0)
    # Leave the mean ink coverage intact. Rounding each pixel separately
    # erased narrow ceiling joints whenever neighboring phases disagreed.
    patterns = np.zeros(centers.shape, np.uint8)
    for pattern, center in zip(patterns, centers):
        ink = round(center.sum())
        if ink:
            pattern[np.argsort(center, kind="stable")[-ink:]] = 1
    variants = plane_features(plane_variants(patterns))
    matches = np.concatenate([nearest_patterns(plane_features(batch), variants)
                              for batch in np.array_split(samples, 32)])
    return patterns, matches


def make_deck(wad, out):
    """Project the WAD flats into a shared tile atlas at each bearing and camera phase."""
    from PIL import Image, ImageFilter
    palette = np.frombuffer(wad.palette, np.uint8).reshape(-1,3)
    planes = []
    for name, cut in (("CEIL3_5", 30), ("FLOOR4_8", 34)):
        flat = np.frombuffer(wad.data[name], np.uint8).reshape(64,64)
        tiled = Image.fromarray(np.tile(palette[flat], (3,3,1))).convert("L")
        smooth = tiled.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
        ambient = smooth.filter(ImageFilter.GaussianBlur(4.2))
        relief = np.asarray(smooth,float) - .91*np.asarray(ambient,float)
        source = relief[64:128,64:128]
        # Align opposed bearings before sharing the half-turn table.
        corr = np.fft.ifft2(np.fft.fft2(source) * np.conj(np.fft.fft2(source[::-1,::-1]))).real
        offset = np.array(np.unravel_index(corr.argmax(), corr.shape))
        source = np.roll(source, -(offset//2), axis=(0,1))
        source = (source + source[::-1,::-1])/2
        lo, hi = np.percentile(source,(cut-8,cut+8))
        planes.append(np.clip((hi-source)/(hi-lo),0,1))

    y, x = np.indices((64, 160))
    screen_y = np.where(y < 32, y, y + 48)
    depth = (160 * 112 / 168) * np.where(y < 32, 40, 41) / np.abs(56 - (screen_y + .5))
    lateral = depth * (x + .5 - 80) / 80
    table = np.empty((64, 32, 160, 64), np.uint8)
    for heading in range(64):
        angle = heading * np.pi / 64
        dx = np.floor(depth * np.cos(angle) - lateral * np.sin(angle)).astype(int)
        dy = np.floor(depth * np.sin(angle) + lateral * np.cos(angle)).astype(int)
        for phase in range(32):
            u = (dx + (phase & 7)*8) & 63
            v = (dy + (phase >> 3)*16) & 63
            pixels = np.vstack((planes[0][v[:32],u[:32]], planes[1][v[32:],u[32:]]))
            cells = pixels.reshape(32,2,80,2).mean(axis=(1,3)) >= .5
            pixels = cells.repeat(2,0).repeat(2,1)
            table[heading,phase] = pixels.reshape(8,8,20,8).transpose(0,2,1,3).reshape(160,64)

    rng = np.random.default_rng(416)
    tiles = {}
    tile_ids = [0, 1, *DECK_IDS]  # solid ceiling and floor, then baked patterns
    # The code byte also carries both CGB flips. Keep an identical ID lookup
    # on the first half-page of each ROM block so one bank switch serves a frame.
    lookup = bytes((tile_ids+[0]*(32-len(tile_ids)))*4)
    codes = np.empty(table.shape[:-1], np.uint8)
    for surface, slots in enumerate((DECK_IDS[:13], DECK_IDS[13:])):
        part = slice(surface*80, (surface+1)*80)
        samples = table[:,:,part].reshape(-1,64)
        patterns, matches = fit_plane(samples, len(slots)+1, rng)
        ids = np.array([surface, *[tile_ids.index(tile) for tile in slots]], np.uint8)
        codes[:,:,part] = (ids[matches % len(ids)] | ((matches // len(ids)) << 5)).reshape(64,32,80)
        for tile, ink in zip(slots, patterns[1:]):
            tiles[tile] = bpp((surface+1-ink).reshape(8,8))
    for heading, view in enumerate(codes.reshape(32,64,160)):
        out.add(f"perfDeck{heading}", lookup + view.tobytes())
    return tiles


def edge_tables():
    """Resolve row offsets, vertical flip, and edge phase before runtime."""
    records = []
    for floor in (0, 1):
        for y in range(128):
            nearest = (y + 4) // 8
            wall_row = nearest - floor
            plane_row = wall_row + (1 if floor else -1)
            draw_row = (y-floor) // 8
            row = []
            for address in (0xd200 + 32*wall_row, 0xd200 + 32*plane_row, 0xd000 + 32*draw_row):
                row.extend((address & 255, address >> 8))
            row += [((-y if floor else y) & 7) + 160, 64*floor]
            records.extend(row)
    slopes = []
    for sign in (1, -1):
        for step in range(-16, 17):
            dy = sign * step
            size = abs(dy)
            tilt = 0 if size < 3 else 8 if size < 7 else 16 if size < 13 else 24
            slopes.append(tilt | (32 if dy < 0 else 0))
    def array(name, data):
        lines = [",".join(map(str, data[i:i+16])) for i in range(0,len(data),16)]
        return "static const uint8_t " + name + "[]={\n" + ",\n".join(lines) + "};\n"
    return array("edge_rows", records) + array("edge_slopes", slopes)
