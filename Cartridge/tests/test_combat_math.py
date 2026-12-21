"""Observe the two numerical hot paths in the live ROM, including fallback cases."""
from argparse import ArgumentParser
from collections import Counter
import json
import math
from pathlib import Path
import struct

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def word(data):
    return int.from_bytes(data,"little")


def signed(i, bits):
    return (i+(1<<(bits-1)))%(1<<bits)-(1<<(bits-1))


def radius(kind,state):
    if kind<6:
        return (20,20,20,30,24,20)[kind] if state else 0
    if kind==20 and state<128:
        return 10
    if kind in (21,27,39,40):
        return 16
    return 0


def check(args):
    data=args.rom.read_bytes()
    sy=symbols_for(args.rom)
    sites={}
    for tag,name in (("actor","_advance_monsters"),("player","_player_hitscan")):
        bank=sy[name]>>16
        page=data[bank*16384:(bank+1)*16384]
        signature=bytes.fromhex("c5d5f8062a5f2a577ecd")
        assert page.count(signature)==1
        pos=page.index(signature)-3
        assert page[pos]==0xcd and page[pos+32]==0xe9
        near=pos-52
        if page[near:near+4]==bytes.fromhex("4f7a3cfe"):
            assert page[near+50]==0xe9
            sites[tag]=(bank,near+16384,(50,84))
        else:
            sites[tag]=(bank,pos+16384,(32,))
    grid_bank=sy["_chase"]>>16
    page=data[grid_bank*16384:(grid_bank+1)*16384]
    signature=bytes.fromhex("7aabe638280dd5cd")
    assert page.count(signature)==1
    grid=page.index(signature)+16384
    caller=b"\xcd"+grid.to_bytes(2,"little")+b"\xb7"
    assert page.count(caller)==1
    returned=page.index(caller)+16387
    rows=[]
    for n in range(1,10):
        m=Mission(data,Wad(args.wad),n)
        i,j,x,y,_=encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        cam=Camera(data,m,n,sound=True,readiness_refreshes=900)
        try:
            gb=cam.view(x,y,yaw,5)
            mem=gb.memory
            pending={}
            count=Counter()
            failures=[]
            def checked(fn):
                def observe(arg):
                    try:
                        fn(arg)
                    except Exception as exc:
                        failures.append(exc)
                return observe

            def dot_start(tag):
                r=gb.register_file
                dx=signed(256*r.D+r.E,16)
                c=signed(r.A,8)
                dy,sn=struct.unpack("<hb",bytes(mem[r.SP+2:r.SP+5]))
                assert abs(c)<=64 and abs(sn)<=64 and max(abs(dx),abs(dy))<8192
                if tag=="actor":
                    assert not ((dx|dy)&3)
                expected=(dx*c+dy*sn)//64
                pending[tag]=(expected,r.SP+5,(dx,c,dy,sn))

            def dot_end(tag):
                r=gb.register_file
                if tag not in pending:  # Attached in the middle of this call.
                    return
                expected,sp,terms=pending[tag]
                value=signed(256*r.B+r.C,16)
                assert value==expected and r.SP==sp,(tag,n,value,expected,terms)
                count[tag]+=1

            def grid_start(_):
                left,top,me=struct.unpack("<3H",bytes(mem[0xce90:0xce96]))
                x=(left+59)&65535
                y=(top+59)&65535
                def cell(x,y):
                    return ((x//128)&7) | ((y//128&7)<<3)
                r=gb.register_file
                assert (r.E,r.D)==(cell(x-59,y-59),cell(x+59,y+59))
                ids=word(mem[0xc271:0xc273])
                active=struct.unpack(f"<{ids}H",bytes(mem[4,0xd900:0xd900+ids*2]))
                size=word(mem[0xc102:0xc104])
                things=bytes(mem[4,0xd000:0xd000+size*6])
                sx,sy,k,state=struct.unpack_from("<2H2B",things,me-0xd000)
                own=radius(k,state)
                expected=False
                for tid in active:
                    if me==0xd000+tid*6:
                        continue
                    a,b,kind,state=struct.unpack_from("<2H2B",things,tid*6)
                    other=radius(kind,state)
                    if other and max(abs(x-a),abs(y-b))<own+other and (
                        abs(x-a)<abs(sx-a) or abs(y-b)<abs(sy-b)):
                        expected=True
                        break
                pending["grid"]=(expected,x,y,me)

            def grid_end(_):
                r=gb.register_file
                if "grid" not in pending:  # Camera readiness can fall inside a call.
                    return
                expected,x,y,me=pending["grid"]
                assert bool(r.A)==expected,(n,r.A,expected,x,y,me)
                count["solid" if expected else "pass"]+=1

            for tag,(bank,addr,returns) in sites.items():
                gb.hook_register(bank,addr,checked(dot_start),tag)
                for offset in returns:
                    gb.hook_register(bank,addr+offset,checked(dot_end),tag)
            gb.hook_register(grid_bank,grid,checked(grid_start),None)
            gb.hook_register(grid_bank,returned,checked(grid_end),None)
            measure(gb,["right","a"],300)
            if failures:
                raise failures[0]
            rows.append(dict(mission=n,**count))
            print(n,count,flush=True)
        finally:
            cam.gb.stop(save=False)
    total=sum((Counter(r) for r in rows),Counter())
    assert all(total[key]>0 for key in ("actor","player","pass","solid"))
    print(total)
    args.output.write_text(json.dumps(rows,indent=2)+"\n")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    check(p.parse_args())
