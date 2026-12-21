"""Read native queued partial-face offers and final background pixels for a join camera."""
import sys,re,json,hashlib,argparse
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
from test_surface_joins import CASES,displayed_ink
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rom',type=Path,required=True)
p.add_argument('--wad',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--case',type=int,default=132)
a=p.parse_args();rom=a.rom;raw=rom.read_bytes()
symbols={k:int(v,16) for k,v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
wad=Wad(a.wad)
out=[]
for mode in [1,3]:
 number,x,y,yaw,*_=CASES[a.case]; level=Mission(raw,wad,number)
 camera=Camera(raw,level,number);g=camera.gb; records=[];epoch=[0]
 def pals():
  old=g.memory[0xff68];d=[]
  for i in range(64):g.memory[0xff68]=i;d.append(g.memory[0xff69])
  g.memory[0xff68]=old
  packed=[d[i]+256*d[i+1] for i in range(0,64,2)]
  return [[[((c>>s)&31)*8 for s in (0,5,10)] for c in packed[p*4:p*4+4]] for p in range(8)]
 def queue(_):
  epoch[0]+=1
  rec=[]
  for slot in range(16,18):
   off=slot//10*32+slot%10
   fields=[g.memory[b+off] for b in (0xd036,0xd0b6,0xd136,0xd236,0xd2b6,0xd336)]
   rec.append(dict(slot=slot,fields=fields,masks=list(g.memory[3,0xaac0+slot*2:0xaac2+slot*2])))
  records.append(dict(event='queue',epoch=epoch[0],records=rec,palettes=pals(),svbk=g.memory[0xff70]))
 def pub(_):
  sp=g.register_file.SP;cell=g.memory[sp+6]+256*g.memory[sp+7]
  if cell%32==8:
   records.append(dict(event='publish',epoch=epoch[0],row=cell//32,palette=g.memory[sp+8],data=list(g.memory[3,0xbf80:0xbf90]),palettes=pals()))
 def offered(_):
  if g.memory[0xffa8]==8:
   records.append(dict(event='queue_offer',epoch=epoch[0],palette=g.memory[g.register_file.SP+6],top=g.memory[0xd5a6],bottom=g.memory[0xd5a7],depth=g.memory[0xce03],skip=g.memory[0xce05],full_rows=g.memory[0xffd1],typed=g.memory[0xd216],ffd5=g.memory[0xffd5],material=g.memory[0xffdd],source=g.memory[0xffb8],post=g.memory[0xd1b4]))
 for name,cb in [('_paint_flat_faces',queue),('_publish_flat_face',pub),('_queue_flat_faces',offered)]:
  addr=symbols[name];g.hook_register(addr>>16,addr&65535,cb,None)
 camera.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects));clear_actors(g);finish_pages(g)
 ink,rgb=displayed_ink(g,True)
 out.append(dict(mode=mode,records=records,final_ink_x70=ink[88:104,70].tolist(),final_rgb_x70=rgb[88:104,70].tolist(),palettes=pals()))
 g.stop(save=False)
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps(dict(rom_sha256=hashlib.sha256(raw).hexdigest(),script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),case=a.case,records=out),indent=2)+'\n')
assert rom.read_bytes()==raw
print([{k:v for k,v in r.items() if k not in ('records','palettes')} for r in out])
