"""Exercise the original special-floor identities and finale on the compiled cartridge."""
import argparse
import struct
from collections import Counter, defaultdict
from pathlib import Path

from test_episode_consistency import Camera, Mission, PC_ACTIONS, ROOT, TYPES, Wad, check_landmarks, level_chunks, approaches
from episode_pickups import ITEMS
from interaction_data import DECOR
from test_cartridge import position, tap
from command_history import symbols_for

BSP_SECTOR = 0xCCF8
SECRET_COUNT = 0xCDF1
SPECIAL = {4, 5, 7, 9, 11, 16}


def interiors(wad, mission, m):
    chunks = level_chunks(wad, 1, mission)
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    segs = list(struct.iter_unpack("<6H", chunks["SEGS"]))
    candidates = defaultdict(list)
    # The mean of a convex subsector's boundary vertices is inside it.
    for count, first in struct.iter_unpack("<2H", chunks["SSECTORS"]):
        segments = segs[first:first+count]
        _, _, _, line, side, _ = segments[0]
        sector = sides[m.lines[line][5+side]][-1]
        verts = [m.vertices[seg[0]] for seg in segments]
        x = round(sum(v[0] for v in verts)/count) - m.ox
        y = m.oy - round(sum(v[1] for v in verts)/count)
        cells = m.grid[y//16,x//16]
        candidates[sector].append((cells == sector, count, x, y))
    return candidates


def check_placements(wad,n,m,cam):
    things = level_chunks(wad,1,n)["THINGS"]
    expected = Counter()
    native_kind = TYPES | {t: 34+i for i,t in enumerate(ITEMS)} | DECOR
    for x,y,_,t,f in struct.iter_unpack("<5h", things):
        if not (f&2) or f&16 or t in (1,2,3,4,11):
            continue
        expected[x-m.ox,m.oy-y,native_kind[t]] += 1
    gb = cam.gb
    cam.menu.seek(0)
    gb.load_state(cam.menu)
    gb.button("a",6)
    for _ in range(240):
        gb.tick(1,False)
        if gb.memory[0xc1a4]==1:
            break
    count = int.from_bytes(gb.memory[0xc102:0xc104],"little")
    actual = Counter((x,y,k) for x,y,k,_ in struct.iter_unpack(
        "<HHBB",bytes(gb.memory[4,0xd000:0xd000+6*count])))
    assert actual==expected,(n,expected-actual,actual-expected)
    return count


def check_telefrag(cam,m):
    line = next(r for r in m.records if r[4]==97)
    x,y,yaw = next(approaches(m,line))
    gb = cam.view(x,y,yaw,cam.quality)
    # The destination is outside the launch area's Thing list.
    gb.memory[4,0xd000:0xd006] = struct.pack("<HHBB",2432,2576,0,20)
    gb.button_press("up")
    for _ in range(160):
        gb.tick(1,False)
        if gb.memory[0xccf9] and gb.memory[4,0xd005]==0:
            break
    else:
        raise AssertionError("teleport failed to kill the remote occupant")
    landing=position(gb)
    assert landing==(2432,2576) and gb.memory[0xc197]==192
    gb.button_release("up")
    gb.button_press("left")
    froze=0
    while gb.memory[0xccf9]>3 and froze<90:
        gb.tick(1,False)
        # A completed 3D frame may consume the last frozen tic and the
        # first live input in one batch. Check the pose while still frozen.
        if gb.memory[0xccf9]:
            assert position(gb)==landing and gb.memory[0xc197]==192
        froze+=1
    assert 8<=froze<90,("teleport reaction time",froze)
    gb.tick(60,False)
    gb.button_release("left")
    assert gb.memory[0xc197]!=192,"controls did not recover after landing"


def check_intermission(cam,m):
    rec=next(r for r in m.records if r[4]==11)
    gb=cam.view(*next(approaches(m,rec)),cam.quality)
    tap(gb,"b",85)
    assert gb.memory[0xc1a4]==5
    tap(gb,"b",12)
    assert gb.memory[0xcdf2]==4 and gb.memory[0xc1a4]==5,"Use should finish the counters"
    tap(gb,"a",12)
    assert gb.memory[0xcdf2]==5 and gb.memory[0xc1a4]==5,"Attack should show the next mission"
    gb.tick(360,False)
    assert gb.memory[0xc196]==1 and gb.memory[0xc1a4]==1,"entering map timed out"


def check_mover_timing(cam, mission, line):
    """Measure first arrival at the PC destination on the live 35 Hz mover clock."""
    gb = cam.view(*next(approaches(mission, mission.records[line])), cam.quality)
    for index in range(int.from_bytes(gb.memory[0xc102:0xc104], "little")):
        if gb.memory[4, 0xd004 + 6*index] < 6:
            gb.memory[4, 0xd005 + 6*index] = 0
    expected = {}
    for sector, plane, goal, speed in PC_ACTIONS[cam.number, line][1]:
        address = 0xc500 + 8*sector + int(plane == "D")
        start = int.from_bytes([gb.memory[address]], "little", signed=True)
        end = goal // 8
        if start != end:
            # The reference stores speed in quarter-units per Doom tic.
            duration = (32*abs(end - start) + speed - 1) // speed
            expected[sector] = (address, plane, end & 255, duration)
    assert expected
    previous = gb.memory[0xcdc9]
    clock = largest_batch = 0
    started = {}
    gb.button("b", 7)
    for _ in range(2500):
        gb.tick(1, False)
        now = gb.memory[0xcdc9]
        batch = (now - previous) & 255
        largest_batch = max(largest_batch, batch)
        clock += batch
        previous = now
        for sector, (address, plane, end, duration) in tuple(expected.items()):
            active = gb.memory[7, 0xdd00 + sector] if plane == "D" else gb.memory[6, 0xd006 + 8*sector]
            if active and sector not in started:
                started[sector] = clock
            if sector in started and gb.memory[address] == end:
                actual = clock - started[sector]
                # Doors share an eight-unit phase. The LCD can observe the
                # first or final change one simulation batch after it happened.
                early = largest_batch + (3 if plane == "D" else 0)
                assert duration - early <= actual <= duration + largest_batch, (
                    cam.number, line, sector, duration, actual, largest_batch)
                del expected[sector]
        if not expected:
            return len(started)
    raise AssertionError(("Mover never reached its PC destination", cam.number, line, expected))


def check_map(rom, wad, n, quality=0, readiness=180, special_tick=None):
    m = Mission(rom, wad, n)
    cam = Camera(rom, m, n, readiness_refreshes=readiness)
    cam.quality = quality
    candidates = interiors(wad, n, m)
    opponents = tuple(i for i,(_,_,kind,_) in enumerate(m.actors) if kind<6)
    secret = damage = control = 0
    try:
        placed=check_placements(wad,n,m,cam)
        for sector, row in enumerate(m.sectors):
            special = row[5]
            if special not in SPECIAL:
                continue
            for _, _, x, y in sorted(candidates[sector], reverse=True):
                gb = cam.view(x, y, 0, quality, hidden=opponents)
                if gb.memory[BSP_SECTOR] == sector:
                    break
            else:
                raise AssertionError((n, sector, "original subsector identity"))
            gb.tick(10, False)
            if special == 9:
                assert gb.memory[SECRET_COUNT] == 1, (n, sector, "secret credit")
                gb.tick(80, False)
                assert gb.memory[SECRET_COUNT] == 1, (n, sector, "duplicate secret")
                secret += 1
            else:
                # A refresh can interrupt a pulse between the floor-clock
                # increment and the call to damage(). With native symbols,
                # set up and observe exactly one tic at the same boundary.
                expected = 5 if special==7 else 10 if special==5 else 20
                if special_tick is not None:
                    samples = []
                    def pulse(_):
                        if not samples:
                            gb.memory[0xc19b:0xc19d] = [200, 0]
                            gb.memory[0xcdc7] = 0
                        samples.append((gb.memory[0xcdc7], gb.memory[0xc19b]))
                    bank, pc = special_tick >> 16, special_tick & 65535
                    gb.hook_register(bank, pc, pulse, None)
                    try:
                        for _ in range(readiness):
                            gb.tick(1, False)
                            if len(samples) >= 2:
                                break
                    finally:
                        gb.hook_deregister(bank, pc)
                    assert samples[:2] == [(0, 200), (1, 200-expected)], (
                        n, sector, special, "first damage pulse", samples[:2])
                else:
                    gb.memory[0xc19b:0xc19d] = [200,0]
                    gb.memory[0xcdc7] = 0
                    for _ in range(100):
                        gb.tick(1,False)
                        if gb.memory[0xc19b] < 200:
                            break
                    assert gb.memory[0xc19b] == 200-expected, (n,sector,special,"first damage pulse",gb.memory[0xc19b])
                damage += 1
        # Exercise a safe point from each native sector whose cells previously
        # aliased an original secret or hazard. The full BSP supplies the label.
        for old, row in enumerate(m.sectors):
            if row[5] not in SPECIAL:
                continue
            ys,xs = ((m.raw >= 0) & (m.raw != old) & (m.grid == old)).nonzero()
            for y,x in zip(ys,xs):
                if m.sectors[m.raw[y,x]][5] in SPECIAL:
                    continue
                gb = cam.view(int(16*x+8),int(16*y+8),0,quality)
                assert gb.memory[BSP_SECTOR] == m.raw[y,x] and gb.memory[SECRET_COUNT] == 0, (n,old,x,y)
                control += 1
                break
        for line in {1: (0,), 2: (0, 20), 3: (14,), 8: (13,)}.get(n, ()):
            count = check_mover_timing(cam, m, line)
            print(f"E1M{n} line {line}: {count} moving surfaces reached their PC destination on schedule.")
        if n==1: check_intermission(cam,m)
        if n==5: check_telefrag(cam,m)
        if n == 8:
            check_landmarks(cam,m,n)
    finally:
        cam.gb.stop(save=False)
    print(f"E1M{n} verified {secret} secrets, {damage} damaging sectors and {control} ordinary floors, {placed} placed Things",flush=True)
    return secret,damage,control,placed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT/"build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--mission", type=int)
    parser.add_argument("--quality", type=int, choices=(0, 1, 3, 5), default=0)
    parser.add_argument("--readiness", type=int, default=180)
    args = parser.parse_args()
    rom, wad = args.rom.read_bytes(), Wad(args.wad)
    symbols = (args.rom.with_suffix(".noi"), Path(str(args.rom)+".debug") / "symbols.noi")
    special_tick = symbols_for(args.rom)["_combat_special_tick"] if any(p.is_file() for p in symbols) else None
    counts = [check_map(rom,wad,n,args.quality,args.readiness,special_tick) for n in ([args.mission] if args.mission else range(1,10))]
    print("Episode totals", *map(sum,zip(*counts)))
