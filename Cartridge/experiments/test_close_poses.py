"""Decode each stored close soldier and barrel from the ROM and compare it to the projected patch."""
import argparse
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from cartridge_art import OBJ, quant, soldier_palette, world_patch_groups
from close_poses import BARREL_FRAME, DIRECTORY, LIMIT, MIN_DEPTH
from world_sprites import projected_art
from wad import Wad


def upper_pointer(rom, offset):
    bank, address = struct.unpack_from("<BH", rom, offset)
    if not bank:
        return None
    assert address >= 0xc000
    return (bank+256)*16384 + (address & 16383)


def reference_patches(wad):
    groups, _ = world_patch_groups()
    for kind in (0, 1, 5):
        prefix, *suffixes = groups[kind]
        palette = soldier_palette(kind)
        for pose, suffix in enumerate(suffixes):
            name = prefix + suffix
            if name not in wad.data:
                name = next(k for k in wad.data if k.startswith(prefix))
            source = np.array(wad.patch(name))
            source[:,:,:3] = 255*(source[:,:,:3].astype(float)/255)**.79
            _, ink = quant(source, OBJ[[palette]], source[:,:,3] > 127, True)
            yield 6*kind+pose, name, ink, palette
    barrel = wad.patch("BAR1A0")
    ink, palette = projected_art(barrel, 20, *barrel.size)
    yield BARREL_FRAME, "BAR1A0", ink, palette


def check(rom, wad, soldiers_only=False):
    checked = 0
    barrels = 0
    for frame, name, ink, palette in reference_patches(wad):
        if soldiers_only and frame == BARREL_FRAME:
            continue
        sh, sw = ink.shape
        for depth in range(MIN_DEPTH, LIMIT):
            index = frame*(LIMIT-MIN_DEPTH) + depth-MIN_DEPTH
            pieces = upper_pointer(rom, DIRECTORY*16384 + index*3)
            if pieces is None:
                continue
            w, h = (80*sw+depth//2)//depth, (107*sh+depth//2)//depth
            image = np.zeros(((h+15)//16*16,(w+7)//8*8), np.uint8)
            for i in range(rom[pieces]):
                record = pieces+1+i*6
                addr = upper_pointer(rom, record)
                x, y, shape = rom[record+3:record+6]
                cols, rows = rom[addr:addr+2]
                assert shape == 16*cols+rows and cols*rows <= 18
                n = rows*cols
                strips = addr+2+n+32*n
                for j in range(rom[strips]):
                    dx, dy, tile, ramp = struct.unpack_from("<bbBB", rom, strips+1+j*4)
                    px, py = x+dx-8+4*cols, y+dy-16+16*rows
                    block = np.frombuffer(rom, np.uint8, 32, addr+2+n+16*tile).reshape(16,2)
                    low = np.unpackbits(block[:,0,None], axis=1)
                    high = np.unpackbits(block[:,1,None], axis=1)
                    assert ramp == palette and not image[py:py+16,px:px+8].any()
                    image[py:py+16,px:px+8] = low+2*high
            xs = ((2*np.arange(w)+1)*sw)//(2*w)
            ys = ((2*np.arange(h)+1)*sh)//(2*h)
            assert np.array_equal(image[:h,:w], ink[np.ix_(ys,xs)]), (name,depth)
            assert not image[h:].any() and not image[:,w:].any()
            checked += 1
            barrels += frame == BARREL_FRAME
    expected_barrels = 0 if soldiers_only else 25
    assert (checked, barrels) == (973 + expected_barrels, expected_barrels), (checked, barrels)
    print(f"{checked} stored projections matched the source silhouette and all four shade indices.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument("--soldiers-only", action="store_true", help="Check the earlier soldier-only cartridge")
    args = parser.parse_args()
    check(args.rom.read_bytes(), Wad(args.wad), args.soldiers_only)
