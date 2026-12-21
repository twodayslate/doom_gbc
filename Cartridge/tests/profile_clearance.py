"""Replay collision queries against conservative precomputed movement cells.

Return a proof only for an empty footprint or a guaranteed intersection
with a solid axis-aligned line. Dynamic openings and diagonals keep their
runtime tests. This host-side analysis makes no claim about frame rate.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for
from test_combat_cache import fetch


def proof(lines, bx, by, size, minimum, maximum):
    x=bx//size*size+32
    y=by//size*size+32
    x1=x+size-1
    y1=y+size-1
    possible=False
    for left,right,top,bottom,_,_,nx,ny,front,back,flags in lines:
        if x1+maximum-1<left or x-maximum>=right or y1+maximum-1<top or y-maximum>=bottom:
            continue
        possible=True
        if nx and ny or (back!=255 and not flags&3):
            continue
        if x+minimum-1>=left and x1-minimum<right and y+minimum-1>=top and y1-minimum<bottom:
            return 'blocked'
    return 'exact_test' if possible else 'no_lines'


def main(a):
    data=a.rom.read_bytes()
    meta=json.loads(a.table.with_suffix('.json').read_text()) if a.table else None
    packed=a.table.read_bytes() if a.table else None
    if meta:
        import hashlib
        assert hashlib.sha256(data).hexdigest()==meta['rom_hash']
        assert hashlib.sha256(packed).hexdigest()==meta['table_hash']
    bank=symbols_for(a.rom)['_player_sector']>>16
    code=data[bank*16384:(bank+1)*16384]
    signature=bytes.fromhex('626bfac8b247b728')
    assert code.count(signature)==1
    totals={}
    nblocks=0
    rows=[]
    for n in range(1,10):
        m=Mission(data,Wad(a.wad),n)
        width,height=data[m.spawn[0]*16384+m.spawn[1]-7:m.spawn[0]*16384+m.spawn[1]-5]
        assert m.grid.size==width*height*64
        nblocks+=width*height
        i,j,x,y,_=encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        cam=Camera(data,m,n,sound=True,readiness_refreshes=900)
        try:
            gb=cam.view(x,y,yaw,5)
            mem=gb.memory
            counts=Counter()
            misses=Counter()
            pending=[]
            def directory(_):
                r=gb.register_file
                if r.B or r.C: return
                addr=(r.D<<8)|r.E
                if not 0xc000<=addr<=0xcffc or mem[addr]!=18+n-1: return
                p=int.from_bytes(mem[addr+1:addr+3],'little')
                if p>=0xc000 and (p-0xc000)%3==0:
                    pending.append((p-0xc000)//3)
            gb.hook_register(0,symbols_for(a.rom)['_copy_rom'],directory,None)
            def observe(_):
                r=gb.register_file
                if r.E or not 0xaa<=r.D<=0xb1: return
                if r.D!=mem[3,0xb2b3] or mem[3,0xb2c8]!=mem[3,0xb2c2]: return
                block=int.from_bytes(mem[0xc2f6:0xc2f8],'little')
                xr,xl,yb,yt=mem[3,0xb2c4:0xb2c8]
                radius=(xr-xl+1)//2
                assert radius in (20,24,30)
                key=(block,xl+radius-32,yt+radius-32,radius)
                counts[key]+=1
                if pending:
                    assert pending.pop()==block
                    misses[key]+=1
            gb.hook_register(bank,0x4000+code.index(signature),observe,None)
            metrics=measure(gb,['right','a'],300)
            stats={}
            miss_stats=Counter()
            for key,freq in counts.items():
                block,bx,by,radius=key
                p=fetch(data,(256+18+n-1)*16384+block*3)
                lines=list(struct.iter_unpack('<4BHHhhBBB',data[p+1:p+1+15*data[p]]))
                for size in (8,16,32,64):
                    for table,lo,hi in [('shared',20,30),('per_radius',radius,radius)]:
                        name=f'{size}-{table}'
                        decision=proof(lines,bx,by,size,lo,hi)
                        if decision!='exact_test':
                            assert proof(lines,bx,by,1,radius,radius)==decision
                        if name=='16-shared':
                            miss_stats[decision]+=misses[key]
                            if packed:
                                desc=meta['missions'][n-1]
                                mask=struct.unpack_from('<H',packed,desc['offset']+2*block)[0]
                                offset=meta['mask_offset']+mask*16+2*(by//16)+bx//64
                                result=(packed[offset]>>((bx//16%4)*2))&3
                                assert ('exact_test','no_lines','blocked')[result]==decision
                        stats.setdefault(name,Counter())[decision]+=freq
                        totals.setdefault(name,Counter())[decision]+=freq
            rows.append(dict(mission=n,counts=stats,misses=miss_stats,queries=counts.total(),metrics=metrics))
            print(n,counts.total(),stats.get('16-shared'),flush=True)
        finally:
            cam.gb.stop(save=False)
    table={}
    for k,d in totals.items():
        size,kind=k.split('-')
        bits=nblocks*(128//int(size))**2*2*(1 if kind=='shared' else 3)
        table[k]=dict(d,raw_bytes=(bits+7)//8,proof_pct=round(100*(1-d['exact_test']/d.total()),2))
        print(k,table[k])
    a.output.write_text(json.dumps(dict(blocks=nblocks,totals=table,missions=rows),indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--table',type=Path)
    main(p.parse_args())
