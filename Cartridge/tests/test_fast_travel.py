"""Check contacts and sound connectivity at tic boundaries on real input routes."""
from pathlib import Path
import argparse,io,json,struct
from pyboy import PyBoy
from command_history import symbols_for
from view_modes import select_title_view

def run(rom, dest):
    data=rom.read_bytes()
    syms=symbols_for(rom)
    results={}
    for name,route in {
        'barrel':'up158 _46 right48 _30 up100 _40 down80 _45 left98 _40',
        'door':'up78 _30 right48 _30 up80 _32 left48 _32 up155 _32 right48 _36 up44 _32 b7 _47 up+a95 a90 _40 left+a15 a145 _45',
    }.items():
        gb=PyBoy(io.BytesIO(data),window="null",sound_emulated=True,cgb=True)
        gb.set_emulation_speed(0)
        m=gb.memory
        def word(at):return m[at]+256*m[at+1]
        sample=dict(tics=0,contact_checks=0,contact_hits=0,hearing_checks=0,door_changes=0,peak_pending=0)
        openings=set()
        failures=[]
        def check(_):
            # Exceptions crossing emulator callbacks may otherwise be ignored.
            if failures: return
            try:
                check_tick()
            except Exception as exc:
                failures.append(exc)
        def check_tick():
            if m[0xc1a4]!=1 or m[0xc2ff]!=5: return
            sample["tics"]+=1
            sample["peak_pending"]=max(sample["peak_pending"],(word(0xcd10)-word(0xcd12))&65535)
            openings.add(m[0xc521])
            x,y=word(0xccf0),word(0xccf2)
            if x!=65535 and m[0xccf4]<=32:
                sample["contact_checks"]+=1
                near=set(struct.unpack_from('<H',bytes(m[2,0xbf60+i*2:0xbf62+i*2]))[0] for i in range(m[0xccf4]))
                if '_step_sector' in syms:
                    # The live list now caches aligned Thing pointers.
                    assert all(0xd000<=p<0xd8f0 and (p-0xd000)%6==0 for p in near)
                    near={(p-0xd000)//6 for p in near}
                ids=bytes(m[4,0xd900:0xd900+2*word(0xc271)]) if word(0xc271) else b''
                for (idx,) in struct.iter_unpack('<H',ids):
                    a=0xd000+6*idx
                    u,v,k=struct.unpack('<HHB',bytes(m[4,a:a+5]))
                    if k==255 or abs(u-x)>80 or abs(v-y)>80:continue
                    sample["contact_hits"]+=1
                    assert idx in near,(name,idx,x,y,u,v,near)
            if m[5,0xddfc] and m[0xcd39]!=255:
                sample["hearing_checks"]+=1
                n=m[0xc106]
                z=[struct.unpack('bb',bytes(m[0xc500+8*i:0xc502+8*i])) for i in range(n)]
                root=440*16384
                pending=[(m[0xcd39],0)]
                seen=set(pending)
                for i,cost in pending:
                    p=root+struct.unpack_from('<H',data,root+128+2*i)[0]
                    for j,edge in struct.iter_unpack('BB',data[p+1:p+1+2*data[p]]):
                        step=j,cost+edge
                        if step in seen or cost+edge>1:continue
                        if max(z[i][0],z[j][0])>=min(z[i][1],z[j][1]):continue
                        pending.append(step)
                        seen.add(step)
                normal={i for i in range(n) if m[5,0xdddc+i//8]&(1<<(i%8))}
                heard={i for i in range(n) if m[3,0xbf90+i//8]&(1<<(i%8))}
                assert normal=={i for i,c in seen if not c}
                assert {i for i,c in seen}<=heard
        loc=syms['_game_tick']
        gb.hook_register(loc>>16,loc&65535,check,None)
        held=set()
        try:
            gb.tick(240, True)
            select_title_view(gb, 5)
            for part in ('start9 _240 '+route).split():
                keys=set(part.rstrip('0123456789').replace('_','').split('+'))-{''}
                count=int(part.lstrip('_abcdefghijklmnopqrstuvwxyz+'))
                for k in sorted(held-keys):gb.button_release(k)
                for k in sorted(keys-held):gb.button_press(k)
                held=keys
                gb.tick(count, True)
                if failures: raise failures[0]
            sample.update(door_changes=len(openings)-1,shots=50-m[0xc19d],hp=m[0xc19b],x=word(0xc182),y=word(0xc184),yaw=m[0xc197])
            assert m[0xc1a4]==1 and not m[0xcd18] and sample["tics"]>270, sample
            assert sample["contact_checks"] and sample["contact_hits"],sample
            if name=='door':
                assert sample['door_changes']>2 and sample['x']>2500 and sample['shots']>5 and sample["hearing_checks"],sample
            results[name]=sample
            print(name,sample,flush=True)
        finally:
            gb.stop(save=False)
    dest.write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    run(a.rom,a.output)
