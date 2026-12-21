"""Actual per-draw first-use vertex trace; read-only official v49 ROM."""
from pathlib import Path
import hashlib,json,re,sys
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'experiments/optimization-lab'));import measure_variant as mv
from test_episode_consistency import Camera,Mission,Wad
from test_ledge_visibility import clear_actors,finish_pages
raw=(R/'build/doom-source-bsp-v49.gbc').read_bytes();assert hashlib.sha256(raw).hexdigest()=='82506d364f04d3fd7716ebf3bef1398ff87de151d3512bdfed82bfcca1538afd'
s={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) 0x(\w+)$',(R/'build/doom-source-bsp-v49.gbc.debug/symbols.noi').read_text(),re.M)}
# Private entry independently bound through exact-reproduced v49 module .sym.
local=int(re.search(r'^\s*8 _read_vertex\s+(\w+) R',(R/'build/optimization-lab/baseline-relink/source_bsp.sym').read_text(),re.M)[1],16);addr=0x4000+local;bank=s['_render_source_bsp']>>16
assert raw[bank*16384+local:bank*16384+local+4]==bytes.fromhex('e8e4f81a')
m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);records=[]
for name,x,y,yaw,opened in mv.CASES:
 g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g)
 state={'ids':None,'finished':None,'calls':0}
 def start(_):state['ids']=[];state['seen']=set();state['calls']=0
 def vertex(_):
  if state['ids'] is None:return
  i=g.register_file.D*256+g.register_file.E;state['calls']+=1
  if i not in state['seen']:state['ids'].append(i);state['seen'].add(i)
 def end(_):
  if state['ids'] is not None:state['finished']=dict(name=name,pose=[x,y,yaw],ids=state['ids'],read_vertex_calls=state['calls']);state['ids']=None
 for a,f in ((s['_render_source_bsp'],start),(bank<<16|addr,vertex),(s['_finish_frame'],end)):g.hook_register(a>>16,a&65535,f,None)
 for refresh in range(2000):
  g.memory[0xc1a6]=1;g.tick(1,False)
  if state['finished'] is not None:break
 else:raise AssertionError(name)
 for a in (s['_render_source_bsp'],bank<<16|addr,s['_finish_frame']):g.hook_deregister(a>>16,a&65535)
 assert state['finished']['ids'] and state['finished']['read_vertex_calls']>0,(name,state)
 records.append(state['finished']);print(name,len(state['finished']['ids']),state['finished']['read_vertex_calls'],flush=True)
cam.gb.stop(save=False)
(R/'build/optimization-lab/transform_tables/actual-visits.json').write_text(json.dumps(dict(method=__doc__,rom_sha256=hashlib.sha256(raw).hexdigest(),private_read_entry=hex(bank<<16|addr),records=records),indent=2))
