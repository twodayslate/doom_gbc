"""Verify map planning, installed cache rows and player clearance in Fast Play.

Use every shifted anchor with a walkable spawn, plus unshifted neighbors.
The map is read on the cartridge before simulation runs. This test does
not decide which sprites to display, or write any actor/clip state.
"""
from collections import Counter
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

import numpy as np

from command_history import symbols_for
from test_episode_consistency import Camera, Mission, Wad, TYPES
from ledge_windows import write_windows


def verify(path):
    data = path.read_bytes()
    wad = Wad(Path('build/optimization-lab/round4/geometry-fixture.wad'))
    levels = [Mission(data, wad, n) for n in range(1, 10)]
    syms = symbols_for(path)
    pc = syms['_cache_masked_faces']
    with TemporaryDirectory() as folder:
        root = Path(folder)
        (root/'include').mkdir()
        groups = write_windows(wad, root, [m.grid for m in levels], TYPES)
        inc = 'include/ledge_windows.inc'
        assert (root/inc).read_bytes() == (Path('plugins/phobos/engine')/inc).read_bytes()
    counts = Counter()
    for n, (level, shifts) in enumerate(zip(levels, groups), 1):
        grid = level.grid
        height, width = grid.shape
        # Use grid-sector floor/ceiling clearance to reject solid spawns.
        open_ids = np.zeros(256, bool)
        for i, (floor, ceiling, *_) in enumerate(level.native):
            open_ids[i] = ceiling-floor >= 7
        points = set(shifts)
        points.update((x+1, y) for x, y in shifts if x+1 < width//8)
        camera = Camera(data, level, n, sound=True, readiness_refreshes=900)
        gb = camera.gb
        r = gb.memory
        first = []
        failures = []

        def inspect(_):
            if first:
                return
            try:
                first.append((struct.unpack('<hh', bytes(r[0xc186:0xc18a])),
                              np.frombuffer(bytes(r[0, 0xa000:0xb000]), np.uint8).reshape(64, 64)))
            except Exception as exc:
                failures.append(exc)

        gb.hook_register(pc >> 16, pc & 65535, inspect, None)
        try:
            for x, y in sorted(points):
                dx, dy = shifts.get((x,y), (0,0))
                # Check the endpoints of the full 24-cell travel range.
                for shift in (dx, dy):
                    assert 32-12-8*shift >= 4 and 32+11-8*shift <= 59
                changed = bool(dx or dy)
                counts['planned'] += int(changed)
                pts = np.argwhere(open_ids[grid[8*y:8*y+8, 8*x:8*x+8]])
                if not len(pts):
                    counts['no_spawn'] += int(changed)
                    continue
                row, col = map(int, pts[len(pts)//2])
                px, py = 128*x+16*col+8, 128*y+16*row+8
                bank, off = level.spawn
                first.clear()
                camera.menu.seek(0)
                gb.load_state(camera.menu)
                r[bank,0x4000+off:0x4005+off] = struct.pack('<HHB', px,py,0)
                r[0xc2ff] = 5
                gb.button('a',6)
                for _ in range(200):
                    gb.tick(1, False)
                    if first or failures:
                        break
                assert first and not failures, (n, x, y, failures)
                (cx,cy), actual = first[0]
                assert (cx,cy) == ((x+dx-4)*8,(y+dy-4)*8), (n,x,y,dx,dy,cx,cy)
                expected = np.full((64,64),255,np.uint8)
                x0,x1 = max(0,cx),min(width,cx+64)
                y0,y1 = max(0,cy),min(height,cy+64)
                expected[y0-cy:y1-cy,x0-cx:x1-cx] = grid[y0:y1,x0:x1]
                expected[[0,63],:] = expected[:,[0,63]] = 254
                np.testing.assert_array_equal(actual, expected, err_msg=str((n,x,y,dx,dy)))
                counts['shifted' if changed else 'ordinary'] += 1
        finally:
            gb.stop(save=False)
        print(n, dict(counts), flush=True)
    assert counts['shifted'] and counts['ordinary']
    assert counts['planned'] == counts['shifted'] + counts['no_spawn']


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
