"""Check the official native clip routine's empty-span contract.

This is an explicitly staged RAM-argument probe, not a scene screenshot test.
At a real pending-queue call, it replaces only that call's span arguments
with equal or reversed bounds inside a farther retained interval. The exact
ROM routine must return without changing any of the 240 queue bytes.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
from test_surface_joins import CASES

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rom',type=Path,required=True)
p.add_argument('--wad',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
raw=a.rom.read_bytes()
symbols={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',
    Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
entry=symbols['_clip_flat_face_span'];end=symbols['_queue_flat_faces']
assert entry>>16==end>>16 and end>entry
bank=entry>>16;pc=entry&65535
offset=bank*0x4000+pc-0x4000
code=raw[offset:offset+(end-entry)]
exits=[m.start() for m in re.finditer(rb'\xe8\x0a\xc9',code)]
assert len(exits)==1, 'Inspect the native clip return ABI before using this probe'
offsets=[slot//10*32+slot%10 for slot in range(40)]
bases=(0xd036,0xd0b6,0xd136,0xd236,0xd2b6,0xd336)
wad=Wad(a.wad);records=[]
for variant in ('equal','reversed'):
    result={}
    for index in (219,220,36,47,191,12,4):
        mission,x,y,yaw,*_=CASES[index]
        level=Mission(raw,wad,mission);camera=Camera(raw,level,mission);gb=camera.gb
        inflight=[None]
        def fields():
            return bytes(gb.memory[base+off] for base in bases for off in offsets)
        def entered(_):
            if result or inflight[0] is not None or gb.memory[0xce05] or not gb.memory[0xd136]&128:return
            depth=gb.memory[0xce03];col=gb.memory[0xffa8]
            for slot in (col*2,col*2+1):
                if slot>=40:continue
                off=offsets[slot];row=gb.memory[0xd036+off];shape=gb.memory[0xd0b6+off]
                lo=(row&15)*8+(shape&7);hi=(row&15)*8+((shape>>3)&7)+1
                if row==255 or row&32 or gb.memory[0xd336+off]<=depth or hi-lo<4:continue
                sp=gb.register_file.SP
                original=[gb.memory[sp+6],gb.memory[sp+7]]
                bounds=[(lo+hi)//2]*2 if variant=='equal' else [hi-1,lo+1]
                before=fields()
                gb.memory[sp+6],gb.memory[sp+7]=bounds
                inflight[0]=dict(variant=variant,case=index,mission=mission,camera=[x,y,yaw],
                    original_span=original,staged_span=bounds,record_interval=[lo,hi],
                    record_slot=slot,record_depth=gb.memory[0xd336+off],clip_depth=depth,
                    entry_sp=sp,before=before)
                return
        def returned(_):
            pending=inflight[0]
            if pending is None:return
            before=pending.pop('before');after=fields()
            pending['queue_unchanged']=before==after
            pending['changed_queue_bytes']=[i for i,(x,y) in enumerate(zip(before,after)) if x!=y]
            pending['before_sha256']=hashlib.sha256(before).hexdigest()
            pending['after_sha256']=hashlib.sha256(after).hexdigest()
            result.update(pending);inflight[0]=None
        gb.hook_register(bank,pc,entered,None)
        gb.hook_register(bank,pc+exits[0],returned,None)
        camera.view(x-level.ox,level.oy-y,yaw,1,hidden=range(level.objects))
        clear_actors(gb);finish_pages(gb);gb.stop(save=False)
        if result:break
    assert result, 'No suitable real pending-queue invocation was found'
    records.append(result)
report=dict(rom=str(a.rom.resolve()),sha256=hashlib.sha256(raw).hexdigest(),
    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    measurement='Native routine contract with staged RAM arguments; no ROM instruction or scene geometry changes.',
    unchanged=a.rom.read_bytes()==raw,records=records)
a.output.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
assert report['unchanged'] and all(r['queue_unchanged'] for r in records)
