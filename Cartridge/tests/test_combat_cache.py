"""Check every used line against cartridge data and compare monster updates by tic."""
import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for


def fetch(rom, address):
    bank, ptr = struct.unpack_from('<BH',rom,address)
    assert ptr & 0x4000
    return (bank + 256*int(bool(ptr&0x8000) or bank==0))*16384 + (ptr&0x3fff)


def capture(rom, wad, n, mode, check_cache, action):
    sy = symbols_for(rom)
    image = rom.read_bytes()
    mission = Mission(image,Wad(wad),n)
    i,j,x,y,_ = encounter(mission)
    tx,ty = mission.actors[i][:2]
    yaw = round(math.atan2(ty-y,tx-x)*256/math.tau)%256
    cam = Camera(image,mission,n,sound=True,readiness_refreshes=900)
    try:
        gb = cam.view(x,y,yaw,mode)
        m = gb.memory
        observations={}
        calls = set()
        checked = set()
        def snapshot(_):
            tic = int.from_bytes(m[0xcd12:0xcd14],'little')
            if tic in observations:
                return
            h=hashlib.sha256()
            nobj = int.from_bytes(m[0xc102:0xc104],'little')
            brain_count=m[0xcd38]
            h.update(bytes(m[4,0xd000:0xd000+6*nobj]))
            for start in (0xd680,0xda80,0xde80):
                if brain_count: h.update(bytes(m[1,start:start+3*brain_count]))
            h.update(bytes(m[0xc19b:0xc19d]))
            observations[tic]=h.hexdigest()

        def collision(_):
            block = int.from_bytes(m[0xc2f6:0xc2f8],'little')
            address = (256+18+n-1)*16384 + block*3
            ptr=fetch(image,address)
            count=image[ptr]
            base=int.from_bytes(m[3,0xb2b2:0xb2b4],'little')
            assert base&255==0 and 0xaa00<=base<=0xb100,(block,base)
            assert m[3,0xb2c2]==count,(n,block,count,m[3,0xb2c2])
            if count:
                actual=bytes(m[3,base:base+count*15])
                assert actual==image[ptr+1:ptr+1+count*15],(n,mode,block,base,count)
            checked.add((block,base))
            calls.add(gb._cycles())

        if check_cache:
            bank=sy['_player_sector']>>16
            code=image[bank*16384:(bank+1)*16384]
            sig=bytes.fromhex('626bfa'+'c8b2'+'47b728')
            assert code.count(sig)==1, 'Check next_overlap register layout'
            gb.hook_register(bank,0x4000+code.index(sig),collision,None)
        a=sy['_advance_movers']
        gb.hook_register(a>>16,a&65535,snapshot,None)
        if action:
            for key in ('right','a'): gb.button_press(key)
        gb.tick(300,False)
        if action:
            for key in ('right','a'): gb.button_release(key)
            gb.button_press('up')
            gb.tick(180,False)
        return observations,len(calls),len(checked)
    finally:
        cam.gb.stop(save=False)


def main(args):
    rows=[]
    for n in args.missions:
        for view in args.modes:
            old,_,_=capture(args.baseline,args.wad,n,view,False,False)
            new,calls,blocks=capture(args.rom,args.wad,n,view,True,False)
            common=sorted(old.keys()&new.keys())
            diff=[seq for seq in common if old[seq]!=new[seq]]
            _,combat,visited=capture(args.rom,args.wad,n,view,True,True)
            row=dict(mission=n,quality=view,shared_tics=len(common),differences=len(diff),
                     first_difference=diff[:1],record_checks=calls+combat,blocks_and_slots=blocks+visited)
            print(row,flush=True)
            rows.append(row)
            args.output.write_text(json.dumps(rows,indent=2)+'\n')
    assert all(r['shared_tics'] and not r['differences'] for r in rows)
    assert sum(r['record_checks'] for r in rows)>100


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--missions',type=int,nargs='+',default=list(range(1,10)))
    p.add_argument('--modes',type=int,nargs='+',default=[5,1])
    main(p.parse_args())
