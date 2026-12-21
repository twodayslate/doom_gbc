"""Check every prefetched directory entry at a live refill, plus the exact
use and walk trigger lists at the new position, against the original data.
Run from Cartridge with the Python environment used by benchmark_combat.
"""
from collections import Counter
import math
from pathlib import Path
import struct
import sys

from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for
from test_cartridge import position

WALK = {52, 124, 97, 39}
TAGGED = {2, 4, 5, 8, 22, 35, 36, 16, 76, 82, 86, 88, 90, 91, 98}
USE = {1, 26, 27, 28, 31, 32, 33, 34, 7, 9, 11, 18, 20, 23, 51, 62, 63, 70, 103}


def check_lists(g):
    r = g.memory
    x, y = position(g)
    use, walk = [], []
    for i in range(r[0xC104]):
        a = 0xD000 + i * 8
        b = 0xD400 + i * 4
        tx, ty, kind, tag = struct.unpack('<HHBB', bytes(r[7, a:a+6]))
        dx, dy = struct.unpack('<hh', bytes(r[7, b:b+4]))
        if abs(x-tx) > abs(dx) + 512 or abs(y-ty) > abs(dy) + 512:
            continue
        if kind in USE:
            use.append(i)
        if kind in WALK or (kind in TAGGED and tag):
            walk.append(i)
    for start, length, expected in ((0xD700, 0xC280, use), (0xD800, 0xC285, walk)):
        actual = [r[7, start+k] for k in range(r[length])]
        assert actual == expected, (x, y, hex(start), actual, expected)


def verify(rom):
    data = rom.read_bytes()
    symbols = symbols_for(rom)
    wad = Wad(Path('build/optimization-lab/round4/geometry-fixture.wad'))
    stats = Counter()
    for n in range(1, 10):
        mission = Mission(data, wad, n)
        i, _, x, y, _ = encounter(mission)
        tx, ty = mission.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau) % 256
        for route in ('up+a', 'up+right', 'down+left'):
            c = Camera(data, mission, n, sound=True, readiness_refreshes=900)
            try:
                g = c.view(x, y, yaw, 5)
                r = g.memory
                failures = []
                check_lists(g)
                stats['starts'] += 1
                width, height = r[0xc100], r[0xc101]
                bank, addr = struct.unpack('<BH', bytes(r[0xc110:0xc113]))
                base = (bank+(addr>>15)*256)*16384+(addr&16383)
                prediction = None

                def inspect(key):
                    nonlocal prediction
                    try:
                        if key == 'cache_masked_faces':
                            check_lists(g)
                            # Compare with the actual loaded grid. An anchor
                            # may intentionally cover an off-center ledge.
                            if prediction is not None:
                                bx, by, rows = prediction
                                cx, cy = struct.unpack('<hh', bytes(r[0xc186:0xc18a]))
                                if (bx*8, by*8) == (cx, cy):
                                    stats['hits'] += 1
                                    stats['rows'] += rows
                                else:
                                    stats['misses'] += 1
                                prediction = None
                            stats['rebuilt'] += 1
                            return
                        stats['fills'] += 1
                        prediction = None
                        bx, by, tag, rows = struct.unpack('<hhBB', bytes(r[7, 0xd770:0xd776]))
                        if tag != n:
                            stats['empty'] += 1
                            return
                        assert 0 <= rows <= 8
                        for row in range(rows):
                            for col in range(8):
                                ix, iy = bx+col, by+row
                                offset = base+2*(iy*width+ix)
                                expected = (data[offset:offset+2] if 0 <= ix < width and
                                            0 <= iy < height else bytes([255, 255]))
                                p = 0xd780+16*row+2*col
                                assert bytes(r[7, p:p+2]) == expected, (n, route, ix, iy)
                                stats['entries'] += 1
                        prediction = (bx, by, rows)
                    except Exception as exc:
                        failures.append(repr(exc))

                for key in ('fill_cache', 'cache_masked_faces'):
                    pc = symbols['_'+key]
                    g.hook_register(pc >> 16, pc & 65535, inspect, key)
                for btn in route.split('+'):
                    g.button_press(btn)
                g.tick(300, True)
                assert not failures, (n, route, failures[:3])
            finally:
                c.gb.stop(save=False)
    assert stats['hits'] and stats['misses'] and stats['rebuilt']
    print(dict(stats))


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
