"""Check SM83 map lookups against the actual packed bytes during live gameplay."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


SIGNATURE = bytes.fromhex("7b2f6f7a2fe63f6729f070f53e07e070cda0d9f1e0707bcb492802cb37cb4128020f0fe603c9")
MODULES = dict(movement="_player_sector",sight="_actor_sight",aim="_player_hitscan")


def entries(rom, data):
    sy=symbols_for(rom)
    result={}
    for k,fn in MODULES.items():
        bank=sy[fn]>>16
        page=data[bank*16384:(bank+1)*16384]
        assert page.count(SIGNATURE)==1, (bank,fn)
        result[k]=(bank,16384+page.index(SIGNATURE))
    return result


def run(args):
    data=args.rom.read_bytes()
    sites=entries(args.rom,data)
    result=[]
    for n in range(1,10):
        m=Mission(data,Wad(args.wad),n)
        i,j,x,y,_=encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        for mode in args.modes:
            cam=Camera(data,m,n,sound=True,readiness_refreshes=900)
            try:
                gb=cam.view(x,y,yaw,mode)
                counts={k:Counter() for k in sites}
                pending={}
                failures=[]
                def checked(fn):
                    def observe(arg):
                        try:
                            fn(arg)
                        except Exception as exc:
                            failures.append(exc)
                    return observe
                def enter(k):
                    r=gb.register_file
                    expected_bank=(440 if k=="movement" else 274)+n-1
                    assert r.B+256==expected_bank,(n,k,r.B)
                    row=(r.D<<8)|r.E
                    col=r.C
                    assert row<(m.grid.size//64 if k=="movement" else len(m.native))
                    assert col<(64 if k=="movement" else len(m.native))
                    addr=(expected_bank+1)*16384-2-2*row
                    pos=int.from_bytes(data[addr:addr+2],"little")
                    assert 16384<=pos<32768
                    byte=data[(expected_bank-1)*16384+pos+col//4]
                    decision=(byte>>(2*(col%4)))&3
                    pending[k]=(decision,gb.memory[0xff70],r.SP)

                def leave(k):
                    r=gb.register_file
                    if k not in pending:  # Hook attached mid-call at camera readiness.
                        return
                    expected,bank,sp=pending[k]
                    assert (r.A,gb.memory[0xff70],r.SP)==(expected,bank,sp),(n,k,expected,r.A)
                    counts[k][("exact","clear","blocked")[r.A]]+=1

                for k,(bank,addr) in sites.items():
                    gb.hook_register(bank,addr,checked(enter),k)
                    gb.hook_register(bank,addr+len(SIGNATURE)-1,checked(leave),k)
                measure(gb,["right","a"],300)
                if failures:
                    raise failures[0]
                result.append(dict(mission=n,mode=mode,**counts))
                print(result[-1],flush=True)
            finally:
                cam.gb.stop(save=False)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    for mode in args.modes:
        for k in sites:
            total=sum((r[k] for r in result if r["mode"]==mode),Counter())
            print(mode,k,total,round(100*(1-total["exact"]/sum(total.values())),1) if total else 0)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--modes",type=int,nargs="+",default=[5,1])
    run(p.parse_args())
