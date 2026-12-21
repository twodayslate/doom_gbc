"""Observe exact v50 stair-walk source fallback without mutating ROM/runtime."""
from pathlib import Path
import argparse,hashlib,json,re,struct,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'tests'))
from test_episode_consistency import Camera,Mission,Wad,position
from benchmark_live_turns import measure
p=argparse.ArgumentParser();p.add_argument('--rom',type=Path,default=ROOT/'build/doom-source-tables-v50.gbc');p.add_argument('--symbols',type=Path,default=ROOT/'build/optimization-lab/source-v50.sym');p.add_argument('--output',type=Path,default=ROOT/'build/optimization-lab/round2/stairs/probe.json');args=p.parse_args();ROM=args.rom;raw=ROM.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(ROM)+'.debug/symbols.noi').read_text(),re.M)}
loc={k:int(v,16)for k,v in re.findall(r'^\s*8\s+_(\w+)\s+(\w+)\s+[GR]+',args.symbols.read_text(),re.M)}
bank=sy['_render_source_bsp']>>16;base=(sy['_render_source_bsp']&65535)-loc['render_source_bsp'];assert base==0x4000
wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');m=Mission(raw,wad,1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900)
g=cam.view(84-m.ox,m.oy+3264,128,1,geometry=True);g.tick(90,True)
records=[];current=None

def snapshot(kind):
 b=bytes(g.memory[3,0xa400:0xa400+482]);sp=g.register_file.SP
 r=dict(kind=kind,cycles=g._cycles(),frame=g.frame_count,position=list(position(g)),yaw=g.memory[0xc197],ret=hex(int.from_bytes(g.memory[sp:sp+2],'little')),sp=hex(sp),child=struct.unpack_from('<H',b,108)[0],seg_id=struct.unpack_from('<H',b,110)[0],leaf_end=struct.unpack_from('<H',b,112)[0],stack_count=b[114],closed=b[115],col=b[116],side=b[117],top=list(b[118:138]),bottom=list(b[138:158]),owner=list(b[158:178]),depth=struct.unpack_from('<H',b,194)[0],plane=struct.unpack_from('<i',b,196)[0],along=struct.unpack_from('<i',b,200)[0],across=struct.unpack_from('<i',b,204)[0],numerator=struct.unpack_from('<i',b,208)[0],denominator=struct.unpack_from('<i',b,212)[0],segment=list(struct.unpack_from('<HHBBBBB3s',b,32)[:-1]),canvas=list(g.memory[3,0xa800:0xaa30]))
 return r

def enter(_):records.append(snapshot('enter'))
def release(_):records.append(snapshot('release'))
def fallback(_):records.append(snapshot('fallback'))
def paint(_):
 global current
 sp=g.register_file.SP;site=int.from_bytes(g.memory[sp:sp+2],'little');retbank=bank if site>=16384 else 0
 if (retbank,site)not in returns:
  g.hook_register(retbank,site,paint_return,None);returns.add((retbank,site))
def paint_return(_):
 if not g.register_file.A:records.append(snapshot('paint-return-failure'))
returns=set();hooks=[]
for z,f in [(sy['_render_source_bsp'],enter),((bank<<16)|(base+loc['release_workspace']),release),(sy['_render_columns'],fallback),((bank<<16)|(base+loc['paint_segment']),paint)]:
 g.hook_register(z>>16,z&65535,f,None);hooks.append((z>>16,z&65535))
pages,changes,fps,gap=measure(g,'down',144)
for site in hooks+list(returns):g.hook_deregister(*site)
r=dict(rom=str(ROM),sha256=hashlib.sha256(raw).hexdigest(),pages=pages,changes=changes,visible_fps=fps,longest_hold_refreshes=gap,end=list(position(g)),records=records)
out=args.output;out.write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({k:v for k,v in r.items()if k!='records'},indent=2))
for r in records:print(json.dumps({k:v for k,v in r.items()if k not in ['top','bottom','owner','canvas']},indent=2))
g.stop(save=False)
