"""Check both candidate indexes against the live, unfiltered list at thinker entry."""
from argparse import ArgumentParser
from collections import Counter
import json
import math
from pathlib import Path
import struct

from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for


def word(data):
    return int.from_bytes(data, 'little')


def check(args):
    data = args.rom.read_bytes()
    hook = symbols_for(args.rom)['_advance_monsters']
    results = []
    for n in args.missions:
        mission = Mission(data, Wad(args.wad), n)
        i, j, x, y, _ = encounter(mission)
        tx, ty = mission.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau) % 256
        for mode in args.modes:
            c = Camera(data, mission, n, sound=True, readiness_refreshes=900)
            counts = Counter()
            try:
                gb = c.view(x, y, yaw, mode)
                m = gb.memory

                def check_tick(_):
                    active = word(m[0xc271:0xc273])
                    na, ns, size = struct.unpack('<BBH',bytes(m[4,0xd8f8:0xd8fc]))
                    assert active == size and active <= 380, (n, mode, active, size)
                    def ids(base, nids):
                        return list(struct.unpack(f'<{nids}H', bytes(m[4,base:base+2*nids]))) if nids else []
                    things = bytes(m[4,0xd000:0xd000+6*word(m[0xc102:0xc104])])
                    ox, oy = struct.unpack('<hh',bytes(m[0,0xb1f0:0xb1f4]))
                    ai, solid = [], []
                    nearby = ids(0xd900,active)
                    for k in nearby:
                        px, py, kind, state = struct.unpack_from('<HHBB', things, 6*k)
                        if kind < 6:
                            gx, gy = (px-ox)//16, (py-oy)//16
                            if 0<=gx<64 and 0<=gy<64 and m[0,0xa000+gx+64*gy]<254:
                                ai.append(k)
                        if ((kind<6 and state) or (kind==20 and state<128)
                                or kind in (21,27,39,40)):
                            solid.append(k)
                    if na<=120:
                        actual = ids(0xde10,na)
                        assert actual == ai, ('thinkers', n, mode, ai, actual)
                    if ns<=128:
                        # A cached solid can die or explode between rebuilds.
                        actual = ids(0xdf00,ns)
                        alive = set(solid)
                        assert [k for k in actual if k in alive] == solid, ('solids', n, mode, solid, actual)
                        if size<=192:
                            # Follow all 64 chains. Every live solid belongs
                            # to exactly one cell even after it has moved.
                            heads = bytes(m[4,0xda80:0xdac0])
                            links = bytes(m[4,0xdac0:0xdb40])
                            seen = set()
                            for cell, node in enumerate(heads):
                                while node != 255:
                                    assert node < ns and node not in seen, (n,mode,cell,node,ns)
                                    seen.add(node)
                                    k = actual[node]
                                    px, py = struct.unpack_from('<HH',things,6*k)
                                    if k in alive:
                                        assert ((px//128)%8 + 8*((py//128)%8)) == cell, (n,k,px,py,cell)
                                    node = links[node]
                            assert len(seen) == ns
                            nb = m[4,0xd8fd]
                            if nb<=96:
                                targets = [k for k in solid if things[6*k+4]<6 or things[6*k+4]==20]
                                ptrs = ids(0xdb40,nb)
                                live = {0xd000+6*k for k in targets}
                                assert [p for p in ptrs if p in live] == [0xd000+6*k for k in targets]
                    counts[(active,na,ns)] += 1

                gb.hook_register(hook >> 16, hook & 65535, check_tick, None)
                for buttons,ticks in [(('right','a'),180),(('up','a'),180),(('left',),120)]:
                    for button in buttons: gb.button_press(button)
                    gb.tick(ticks,False)
                    for button in buttons: gb.button_release(button)
                    if m[0xc1a4]!=1: break
                assert counts, (n,mode)
                results.append(dict(mission=n,mode=mode,observations=sum(counts.values()),
                                    candidates=[[*k,v] for k,v in counts.items()]))
                print(n,mode,results[-1]['observations'],list(counts)[:4],flush=True)
            finally:
                c.gb.stop(save=False)
    args.output.write_text(json.dumps(results,indent=2)+'\n')


if __name__ == '__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('--rom',required=True,type=Path)
    p.add_argument('--wad',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--missions',type=int,nargs='+',default=list(range(1,10)))
    p.add_argument('--modes',type=int,nargs='+',default=[1,5])
    check(p.parse_args())
