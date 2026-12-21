"""Compare live sector queries with a full descent from each map's root."""
from collections import Counter
from pathlib import Path
import math
import re
import struct
import sys

from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for


def run(rom):
    data = rom.read_bytes()
    sym = symbols_for(rom)
    addr = sym["_original_sector"]
    meta = Path("plugins/phobos/engine/include/interactions.inc").read_text()
    trees = re.findall(r"\{\{(\d+),\(const uint8_t \*\)0x([\da-f]+)\},(\d+)\}",
                       meta.split("trees[]={")[1].split("};")[0])
    assert len(trees) == 9
    total = Counter()
    for number, (bank, ptr, root) in enumerate(trees, start=1):
        offset = (256+int(bank))*16384 + (int(ptr,16) & 16383)
        def descend(x,y):
            index = int(root)
            visited = []
            while index < 32768:
                visited.append(index)
                assert len(visited) < 256
                a,b,dx,dy,first,second = struct.unpack_from("<hhhhHH",data,offset+index)
                if not dx:
                    side = dy>0 if x<=a else dy<0
                elif not dy:
                    side = dx<0 if y>=b else dx>0
                else:
                    side = (b-y)*dx >= (x-a)*dy
                index = second if side else first
            return visited + [index]

        m = Mission(data,Wad(Path("build/optimization-lab/round4/geometry-fixture.wad")),number)
        i, _, px, py, _ = encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-py,tx-px)*256/math.tau)%256
        cam=Camera(data,m,number,sound=True,readiness_refreshes=900)
        g=cam.gb
        mem=g.memory
        pending={}
        errors=[]
        counts=Counter()
        def begin(_):
            try:
                sp=g.register_file.SP
                x,y=struct.unpack("<HH",bytes(mem[sp+6:sp+10]))
                path=descend(x,y)
                l,t,k=struct.unpack("<HHH",bytes(mem[0xcdf2:0xcdf8]))
                if (x&~127,y&~127)==(l,t):
                    assert k in path, (x,y,k,path)
                    counts["leaf" if k&32768 else "branch"]+=1
                    counts["saved_nodes"]+=path.index(k)
                pending[sp+2]=(x,y,path[-1]&255)
            except Exception as exc:
                errors.append(repr(exc))

        def finish(_):
            sp=g.register_file.SP
            if sp not in pending:
                return
            try:
                x,y,expected=pending.pop(sp)
                actual=g.register_file.A
                assert actual==expected, (x,y,actual,expected)
                l,t,k=struct.unpack("<HHH",bytes(mem[0xcdf2:0xcdf8]))
                assert (x&~127,y&~127)==(l,t), (x,y,l,t)
                # A sequence of half-plane decisions is convex. Reaching
                # the cached node at all four corners certifies the box.
                for a in (l,l+127):
                    for b in (t,t+127):
                        assert k in descend(a,b), (a,b,k)
                counts["queries"]+=1
            except Exception as exc:
                errors.append(repr(exc))

        try:
            g.hook_register(addr>>16,addr&65535,begin,None)
            g.hook_register(0,sym["___sdcc_bcall_ehl"]+10,finish,None)
            for route in ("up+a","up+right","down+left","up","down"):
                pending.clear()
                cam.view(px,py,yaw,5)
                for k in route.split("+"):
                    g.button_press(k)
                g.tick(340,False)
                for k in route.split("+"):
                    g.button_release(k)
                assert not errors,(number,route,errors[:3])
            assert counts["queries"]
            total.update(counts)
            print(number,dict(counts),flush=True)
        finally:
            g.stop(save=False)
    assert total["branch"] and total["saved_nodes"]
    print(dict(total))


if __name__=="__main__":
    run(Path(sys.argv[1]))

