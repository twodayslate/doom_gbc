"""Bake the native floor, ceiling and skyline tiles for the SM83 renderer."""

import numpy as np
from PIL import Image, ImageFilter
from cartridge_art import bpp
from performance_art import tile_dictionary
from deck import make_deck


def flat_step_tables():
    """Exact eight-pixel coverage between the projected crest and foot."""
    from deck import DECK_IDS
    # Textures-off skips the deck and sky art in bank 1. Switches, HUD, and
    # all existing liquid and stair tiles remain available to both modes.
    slots = iter([*DECK_IDS, *range(120, 144)])
    y, x = np.indices((8, 8))
    variants, tiles, spans = {}, [], []
    for slope in (0, 2):
        for top in range(-1, 10):
            for bottom in range(-1, 10):
                v = y + .5 - (x - 3.5)*slope/8
                mask = (v >= top) & (v < bottom)
                if not mask.any():
                    spans.append((0, 0))
                    continue
                if mask.tobytes() not in variants:
                    index = next(slots)
                    tiles.append((index, bpp(np.where(mask, 3, 1))))
                    for view, flip in ((mask,0), (mask[:,::-1],32), (mask[::-1],64), (mask[::-1,::-1],96)):
                        variants.setdefault(view.tobytes(), (index, 11 | flip))
                spans.append(variants[mask.tobytes()])
    seams = [next(slots), next(slots)]
    for index, row in zip(seams, (1, 3)):
        tiles.append((index, bpp(np.where(y == row, 1, 2))))
    assert seams[1] == seams[0] + 1
    return ("#define FLAT_GLASS_SEAM %d\n" % seams[0]
            + "static const uint8_t flat_step_tiles[][17] = {\n"
            + ",\n".join("{"+",".join(map(str, (i, *data)))+"}" for i,data in tiles)
            + "\n};\nstatic const uint8_t flat_step_spans[][2] = {\n"
            + ",".join("{%d,%d}" % pair for pair in spans) + "\n};\n")


def make_tables(w, out, switch_tiles, risers):
    # The horizon and near floor have fixed light levels. At full speed a
    # continuous plane gives the eye a stable frame for doors and enemies.
    flat = lambda shade: bpp(np.full((8,8),shade,dtype=np.uint8))
    tiles = [flat(1), flat(2), flat(0)]
    for material in ("concrete", "liquid"):
        # A short horizontal light transition has no vertical tile seams.
        # Liquid has a single broad reflection near the player.
        for row in range(7):
            shades = np.full((8,8), 1 if row < 2 else 2, dtype=np.uint8)
            if row == 2:
                shades[:4] = 1
            if material == "liquid" and row == 5:
                shades[3:5] = 1
            tiles.append(bpp(shades))
    # The existing plane rows repeat several identical solid tiles. Slots
    # 9..16 hold the eight possible sub-tile waterlines; hardware Y-flip
    # lets the same pattern meet a dry ledge from either direction.
    for height in range(8):
        edge = np.full((8,8), 3, dtype=np.uint8)
        edge[:height] = 2
        if height > 1:
            edge[height-1] = 1  # contact shadow underneath the dry lip
        tiles[9 + height] = bpp(edge)
    # At handheld resolution, the lower warning band needs a dedicated
    # tile. Keep the alternating slashes attached to the moving door leaf.
    y, x = np.indices((8, 8))
    sill = np.where(y < 3, 1, np.where(y == 3, 0, np.where((x + y) % 8 < 4, 3, 0)))
    tiles[3] = bpp(sill.astype(np.uint8))
    tiles.extend([flat(1)]*(120-len(tiles)))
    for height in range(8):
        y,x = np.indices((8,8))
        boundary = np.clip(height + np.floor((x-3.5)*.75+.5),0,8)
        tiles[88+height] = bpp(np.where(y<boundary-1,2,np.where(y<boundary,1,3)))
    # Tile 119 is the recess's dark-blue carpet, also used at portal edges.
    sky = w.texture("SKY1").convert("L").resize((160,64),Image.Resampling.BOX)
    # Preserve the values within the foreground crags as well as the two
    # overlapping ranges. Wrap the filter horizontally at the panorama seam.
    sky = Image.fromarray(np.pad(np.asarray(sky), ((0,0),(4,4)), mode="wrap"))
    lum = np.asarray(sky.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.GaussianBlur(.85)))[:,4:-4]
    levels = np.digitize(lum, (31, 64, 137)).astype(np.uint8)
    samples = levels.reshape(8,8,20,8).transpose(0,2,1,3).reshape(-1,64)
    atlas, ids = tile_dictionary(samples,24)
    tiles.extend(bpp(t.reshape(8,8)) for t in atlas)
    deck = make_deck(w, out)
    for index,tile in deck.items():
        tiles[index] = tile
    for index, tile in risers.items():
        tiles[index] = tile
    out.add("perfPlaneAtlas", b"".join(tiles))
    for level, controls in enumerate(switch_tiles):
        assert deck.keys().isdisjoint(controls), "Panel and plane tile IDs overlap"
        out.add(f"perfSwitchTiles{level}",b"".join(bpp(controls[i]) for i in sorted(controls)))
    sky_rows = np.zeros((8,32),np.uint8)
    sky_rows[:,:20] = ids.reshape(8,20)+120
    out.add("perfSky",sky_rows.tobytes())


