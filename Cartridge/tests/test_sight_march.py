"""Check every returned crossing against the original point-at-a-time trace."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import json
import math
import struct
from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def axis(value,step,error,remainder,count):
    if step<0:  # Reconstruct initial division for the negative branch.
        return value,step+1,-1,count-remainder,count-1-error
    return value,step,1,remainder,error


def run(args):
    rom=args.rom.read_bytes()
    sy=symbols_for(args.rom)
    sites={}
    for key,fn in (("actor","_actor_sight"),("player","_player_hitscan")):
        bank=sy[fn]>>16
        page=rom[bank*16384:(bank+1)*16384]
        sig=bytes.fromhex("eaccc021cac0facbc0be")
        assert page.count(sig)==1,(key,page.count(sig))
        entry=page.index(sig)+16384
        call=b"\xcd"+entry.to_bytes(2,"little")
        assert page.count(call)==1,(key,page.count(call))
        sites[key]=(bank,entry,page.index(call)+16387)
    rows=[]
    for n in range(1,10):
        m=Mission(rom,Wad(args.wad),n)
        i,j,x,y,_=encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        for mode in args.modes:
            c=Camera(rom,m,n,sound=True,readiness_refreshes=900)
            count=Counter()
            try:
                gb=c.view(x,y,yaw,mode)
                mem=gb.memory
                pending={}
                failures=[]
                def start(key):
                    try:
                        x,qx,ex,rx,y,qy,ey,ry,i,num=struct.unpack("<hbBBhbBBBB",bytes(mem[0xc0c0:0xc0cc]))
                        x,sx,signx,rx,ex=axis(x,qx,ex,rx,num)
                        y,sy,signy,ry,ey=axis(y,qy,ey,ry,num)
                        cx,cy=struct.unpack("<hh",bytes(mem[0,0xb1f0:0xb1f4]))
                        previous=gb.register_file.A
                        old=i
                        while i<num:
                            x+=sx
                            y+=sy
                            ex+=rx
                            ey+=ry
                            if ex>=num: x+=signx;ex-=num
                            if ey>=num: y+=signy;ey-=num
                            i+=1
                            u,v=(x-cx)//16,(y-cy)//16
                            sec=mem[0,0xa000+u+64*v] if 0<=u<64 and 0<=v<64 else 255
                            if sec>=254: sec=255
                            if sec!=previous: break
                        else:
                            sec=254
                        pending[key]=(sec,i,x,y)
                        count["points"]+=i-old
                    except Exception as e:
                        failures.append(e)
                def finish(key):
                    if key not in pending: return
                    actual=(gb.register_file.A,mem[0xc0ca],
                            int.from_bytes(mem[0xc0c0:0xc0c2],"little",signed=True),
                            int.from_bytes(mem[0xc0c5:0xc0c7],"little",signed=True))
                    if actual!=pending[key]:
                        failures.append(AssertionError((n,mode,key,actual,pending[key])))
                    count[key]+=1
                for k,(bank,entry,ret) in sites.items():
                    gb.hook_register(bank,entry,start,k)
                    gb.hook_register(bank,ret,finish,k)
                measure(gb,["right","a"],300)
                if failures:
                    raise failures[0]
                print(n,mode,count,flush=True)
                rows.append(dict(mission=n,mode=mode,**count))
            finally:
                c.gb.stop(save=False)
    assert all(sum(row.get(k,0) for row in rows)>0 for k in sites)
    args.output.write_text(json.dumps(rows,indent=2)+"\n")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--modes",type=int,nargs="+",default=[5,1])
    run(p.parse_args())
