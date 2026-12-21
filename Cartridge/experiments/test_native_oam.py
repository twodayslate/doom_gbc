"""Check live OAM against the IWAD, including the new exact-depth native pieces."""
import argparse
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root/"tests"), str(root/"tools")]
from close_poses import write
from test_cartridge import SpriteFrames, SpriteReference
from test_sprite_visibility import check_episode
from wad import Wad


class ProjectedFrames(SpriteFrames):
    def __init__(self, wad):
        super().__init__(wad)
        reference = SpriteReference()
        write(Wad(wad), None, reference)
        self.near = defaultdict(list)
        for name, strips in reference.poses.items():
            for idx, (palette, data) in enumerate(strips):
                if palette < 8:
                    self.near[idx, palette].append((name, int.from_bytes(data, "big")))

    @lru_cache(maxsize=64)
    def masked_strips(self, index, palette, offset, cut):
        # Index the same four-pixel horizontal masks as the regular OAM test.
        masks = {255}
        for flags in range(1, 8):
            masks.add(sum((128 >> x) for x in range(8) if flags & (1 << ((x+offset)//4))))
        clip = (1 << 256) - (1 << (8*min(cut,32)))
        masks = [int.from_bytes(bytes([mask])*32, "big") & clip for mask in masks]
        result = defaultdict(set)
        for name, data in self.near[index, palette]:
            for mask in masks:
                result[data & mask].add(name)
        return result

    @lru_cache(maxsize=32768)
    def possible(self, gun, index, palette, pixels, offset, cut):
        base = super().possible(gun, index, palette, pixels, offset, cut)
        if gun:
            return base
        near = self.masked_strips(index, palette, offset, cut)
        return base | near.get(int.from_bytes(pixels, "big"), set())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom", required=True, type=Path)
    p.add_argument("--wad", required=True, type=Path)
    args = p.parse_args()
    check_episode(args.rom, args.wad, ProjectedFrames(args.wad))
