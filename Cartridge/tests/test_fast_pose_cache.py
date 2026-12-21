"""Check live Fast Play OAM budgets and cached descriptor contents in PyBoy."""
from collections import Counter
import math
import re
import struct
import sys
from pathlib import Path
from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def run(rom):
    symbols = symbols_for(rom)
    data = rom.read_bytes()
    wad = Wad(Path('build/optimization-lab/round4/geometry-fixture.wad'))
    raw = Path('plugins/phobos/engine/include/flat_poses.inc').read_text()
    table = raw.split('flat_poses[]={')[1].split('};')[0]
    offsets = []
    for bank, ptr in re.findall(r'\{(\d+),\(const uint8_t \*\)(0x[0-9a-f]+)\}', table):
        addr = int(ptr, 16)
        offsets.append((int(bank) + (addr >> 15)*256)*16384 + (addr & 16383))
    assert len(offsets) == table.count('0x') and offsets
    stats = Counter()
    poses = set()
    for n in range(1, 10):
        m = Mission(data, wad, n)
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau)%256
        for buttons in ('up+a', 'right+a', 'down+left'):
            c = Camera(data, m, n, sound=True, readiness_refreshes=900)
            try:
                g = c.view(x, y, yaw, 5)
                r = g.memory
                failures = []

                def inspect(key):
                    if failures:
                        return
                    try:
                        stats[key] += 1
                        cache = bytes(r[5, 0xd700:0xd780])
                        for slot, (idx, size, desc) in enumerate(struct.iter_unpack('<BB6s', cache)):
                            if idx == 255:
                                continue
                            assert ((idx ^ size) & 15) == slot, (slot, idx, size)
                            p = offsets[idx]+6*size
                            assert data[p:p+6] == desc, (slot, idx, size, desc, data[p:p+6])
                            stats['entries'] += 1
                            poses.add((idx, size))
                        # Off-screen X still consumes a scanline slot.
                        count = [0]*145
                        for yend in bytes(r[0xc000:0xc0a0])[::4]:
                            if 0 < yend < 160:
                                count[max(0, yend-16)] += 1
                                count[min(144, yend)] -= 1
                        load = 0
                        for row, delta in enumerate(count):
                            load += delta
                            assert load <= 10, (key, row, load)
                            stats['peak'] = max(stats['peak'], load)
                    except Exception as exc:
                        failures.append(repr(exc))
                for key in ('video_present', 'video_commit_objects'):
                    addr = symbols['_'+key]
                    g.hook_register(addr >> 16, addr & 65535, inspect, key)
                result = measure(g, buttons.split('+'), 300)
                assert not failures and not result['overflow'], (n, buttons, failures)
            finally:
                c.gb.stop(save=False)
    assert stats['entries'] and stats['peak'] == 10
    print(dict(stats), 'unique poses', len(poses))


if __name__ == '__main__':
    run(Path(sys.argv[1]))
