"""Compare the texture-free far-wall diagnostic with independent PC surfaces.

Geometry-only mode intentionally uses one ceiling ink for indoor ceilings and
sky. Decode its resident tile legend, rather than gameplay's color palettes,
then compare stable original-renderer samples in nine matching pit views.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, finish_pages

FIXTURE = Path(__file__).parent / 'fixtures/pc-plane-geometry.npz'


def diagnostic_surfaces(gb):
    page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
    tiles = np.asarray(gb.memory[0, page:page+448]).reshape(14, 32)[:, :20]
    # Sample each8×8 tile at(4,4), matching the gameplay coverage tests.
    ink = np.where(tiles < 64, tiles & 7, 255)
    for base, outside, below_wall in ((64, 0, False), (88, 1, True), (112, 2, True)):
        family = (tiles >= base) & (tiles < base+24)
        cut = (tiles-base) & 7
        wall = 3+(tiles-base)//8
        value = np.where(4 < cut, wall if below_wall else outside,
                         outside if below_wall else wall)
        ink[family] = value[family]
    actual = np.zeros(tiles.shape, np.uint8)
    actual[ink == 0] = 2
    actual[(ink == 1) | (ink == 2)] = 1
    actual[(ink >= 3) & (ink <= 7)] = 4
    return actual


def check(rom, wad, report=None):
    data = rom.read_bytes()
    fixture = np.load(FIXTURE)
    level = Mission(data, wad, 8)
    camera = Camera(data, level, 8)
    records, failures = [], []
    try:
        for i in np.flatnonzero(fixture['missions'] == 8):
            x, y, yaw = map(int, fixture['cameras'][i])
            source = fixture['surfaces'][i].copy()
            source[source == 7] = 0
            source = np.minimum(source, 4)
            source[source == 3] = 2  # Sky shares the diagnostic's ceiling ink.
            blocks = source.reshape(14, 12, 20, 16).transpose(0, 2, 1, 3)
            expected = blocks[:, :, 6, 9]
            stable = (blocks == expected[:, :, None, None]).mean((2, 3)) >= .95
            for mode in (1, 0, 3):
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode, geometry=True,
                                 hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                assert gb.memory[0xc2fe] == 1
                actual = diagnostic_surfaces(gb)
                for kind in (1, 2, 4):
                    core = stable & (expected == kind)
                    total = int(core.sum())
                    if total < 8:
                        continue
                    bad = core & (actual != kind)
                    row = dict(camera=[x, y, yaw], mode=mode, surface=kind,
                               core=total, missing=int(bad.sum()))
                    records.append(row)
                    if bad.any():
                        failures.append(dict(row, cells=np.argwhere(bad).tolist()))
    finally:
        camera.gb.stop(save=False)
    if report:
        report.write_text(json.dumps(dict(records=records, failures=failures), indent=2))
    assert not failures, failures
    print('All nine geometry-only pit views match stable original PC floor, ceiling/sky and wall cells.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT / 'build/doom.gbc')
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad), args.report)
