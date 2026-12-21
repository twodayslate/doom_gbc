"""Cross-check every movement tic with the original BSP during live combat."""
import argparse,json,math,struct
from pathlib import Path
from benchmark_combat import Camera, Mission, Wad, measure, encounter
from test_episode_consistency import level_chunks, position
from command_history import symbols_for
from test_combat_cache import fetch

def sector_oracle(wad,number,mission):
    chunks=level_chunks(wad,1,number)
    sides=[s[-1] for s in struct.iter_unpack("<hh8s8s8sH",chunks["SIDEDEFS"])]
    nodes=list(struct.iter_unpack("<12h2H",chunks["NODES"]))
    def oracle(x,y):
        x,y=mission.ox+x,mission.oy-y
        node=len(nodes)-1
        while node<32768:
            nx,ny,dx,dy,*_,right,left=nodes[node]
            if dx==0: side=dy>0 if x<=nx else dy<0
            elif dy==0: side=dx<0 if y<=ny else dx>0
            else: side=(y-ny)*dx>=(x-nx)*dy
            node=left if side else right
        _,first=struct.unpack_from("<2H",chunks["SSECTORS"],4*(node&32767))
        _,_,_,line,side,_=struct.unpack_from("<6H",chunks["SEGS"],12*first)
        return sides[mission.lines[line][5+side]]
    return oracle

def main(rom,path,output,quality=5):
    wad=Wad(path)
    data=rom.read_bytes()
    loc=symbols_for(rom)['_combat_special_tick']
    results=[]
    for n in range(1,10):
        mission=Mission(data,wad,n)
        oracle=sector_oracle(wad,n,mission)
        i,_,x,y,_=encounter(mission)
        tx,ty=mission.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        for buttons in [['up','a'],['up','right'],['down','left']]:
            cam=Camera(data,mission,n,sound=True,readiness_refreshes=900)
            try:
                gb=cam.view(x,y,yaw,quality)
                errors=[]
                checks=[]
                records=[]
                m=gb.memory
                def verify_cache(_):
                    block=int.from_bytes(m[0xc2f6:0xc2f8],'little')
                    if block==65535:return
                    size=m[3,0xb2b1]
                    assert size<=8,(n,size)
                    base=int.from_bytes(m[3,0xb2b2:0xb2b4],'little')
                    assert base&255==0 and 0xaa00<=base<=0xb100,(n,block,base)
                    for slot in range(max(1,size)):
                        addr=0xaa00+slot*256
                        start=0xb2a0+slot*2
                        key=int.from_bytes(m[3,start:start+2],'little') if size else block
                        idx=fetch(data,(256+18+n-1)*16384+key*3)
                        count=data[idx]
                        if size:assert m[3,addr+255]==count,(n,key,count,addr)
                        if addr==base:assert key==block and m[3,0xb2c2]==count
                        if count:
                            assert bytes(m[3,addr:addr+15*count])==data[idx+1:idx+1+15*count],(n,key,addr)
                        records.append(key)
                def check(_):
                    p=position(gb)
                    correct=oracle(*p)
                    value=gb.memory[0xccf8]
                    checks.append(p)
                    if correct!=value:errors.append((p,correct,value))
                gb.hook_register(loc>>16,loc&65535,check,None)
                tick=symbols_for(rom)['_game_tick']
                gb.hook_register(tick>>16,tick&65535,verify_cache,None)
                measured=measure(gb,buttons,300)
                assert checks
                row=dict(mission=n,buttons=buttons,checks=len(checks),cached_blocks=len(records),distinct_positions=len(set(checks)),
                         differences=len(errors),examples=errors[:3],metrics=measured)
                results.append(row)
                print(n,'+'.join(buttons),len(checks),len(set(checks)),len(errors),errors[:1],measured['LCD_fps'],flush=True)
            finally:
                cam.gb.stop(save=False)
    output.write_text(json.dumps(results,indent=2)+'\n')
    assert all(not r['differences'] and not r['metrics']['overflow'] for r in results)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('rom','wad','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--quality',type=int,choices=(0,1,3,5),default=5)
    a=p.parse_args()
    main(a.rom,a.wad,a.output,a.quality)
