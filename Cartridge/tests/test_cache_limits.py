"""Check list capacities in the real cartridge at cache refill, before gameplay.

Run from Cartridge with PYTHONPATH=tests and a path to a .gbc with symbols.
Each independent emulator state stops at the first completed object index.
"""
from pathlib import Path
import struct
import sys

from benchmark_combat import Camera, Mission, Wad
from command_history import symbols_for


def run(rom):
    data = rom.read_bytes()
    sym = symbols_for(rom)
    m = Mission(data, Wad(Path("build/optimization-lab/round4/geometry-fixture.wad")), 1)
    cam = Camera(data, m, 1, sound=True)
    gb = cam.gb
    r = gb.memory
    errors = []
    observed = []
    scenario = None

    def setup(_):
        nonlocal scenario
        if scenario is None:
            return
        try:
            size, movers, scenery = scenario
            x, y = struct.unpack("<HH", bytes(r[0xC182:0xC186]))
            # Put all monsters on one valid cell. Place distant decorations
            # inside ACTIVE and outside the display radius.
            r[0xC102:0xC104] = list(struct.pack("<H", size))
            for i in range(size):
                px = x + (700 if i >= movers + scenery else 0)
                kind = 0 if i < movers else 21 if i < movers + scenery else 8
                off = 0xD000 + 6 * i
                r[4, off:off+6] = list(struct.pack("<HHBB", px, y, kind, 20))
            r[4, 0xDC00:0xDC10] = [0x5a] * 16
        except Exception as e:
            errors.append(repr(e))

    def indexes(_):
        nonlocal scenario
        if scenario is None or errors or r[0xC102] != scenario[0]:
            return
        size, movers, scenery = scenario
        scenario = None

        def ids(base, n):
            if not n:
                return []
            return list(struct.unpack(f"<{n}H", bytes(r[4, base+i] for i in range(n*2))))

        try:
            assert r[0xC271:0xC273] == [size, 0]
            assert ids(0xD900, size) == list(range(size))
            assert r[4, 0xD8F8] == min(121, movers), ("ai", movers, r[4, 0xD8F8])
            assert ids(0xDE10, min(120, movers)) == list(range(min(120, movers)))
            solids = movers + scenery
            assert r[4, 0xD8F9] == min(129, solids)
            assert ids(0xDF00, min(128, solids)) == list(range(min(128, solids)))
            if size <= 192:
                # Both passes invalidate the target list above its 96-slot capacity.
                # Only the overflow sentinel matters once HAS_GRID is false.
                bodies = r[4, 0xD8FD]
                if solids <= 128:
                    assert bodies == movers
                else:
                    assert bodies > 96 or movers <= 96
                n = min(96, movers)
                assert ids(0xDB40, n) == [0xD000 + i*6 for i in range(n)]
                assert list(r[4, 0xDC00:0xDC10]) == [0x5a] * 16
            keep = r[4, 0xD8FF]
            if size >= 192 or size + solids > 192:
                assert keep == 255
            else:
                assert keep == solids
                assert ids(0xD900 + size*2, keep) == list(range(keep))
            observed.append((size,movers,scenery,keep))
        except Exception as e:
            import traceback
            errors.append(traceback.format_exc())

    try:
        for name, fn in (("_refresh_active", setup), ("_invalidate_contacts", indexes)):
            z = sym[name]
            gb.hook_register(z >> 16, z & 65535, fn, None)
        cases = [(n,n,0) for n in (0, 1, 95, 96, 97, 119, 120, 121, 127, 128, 129, 191, 192, 193)]
        cases += [(191,1,0),(191,2,0),(128,0,64),(128,0,65),(191,32,159),(192,0,0)]
        for case in cases:
            cam.menu.seek(0)
            gb.load_state(cam.menu)
            scenario = case
            r[0xC2FF] = 5
            gb.button("a",6)
            for _ in range(600):
                gb.tick(1,False)
                if scenario is None or errors:
                    break
            assert scenario is None and not errors, (case, errors)
        assert len(observed) == len(cases)
        print(len(observed), "index boundaries checked", observed)
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    run(Path(sys.argv[1]))

