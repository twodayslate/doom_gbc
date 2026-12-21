"""Native portal-midpoint sweep and independent one-sided-limit oracle.

Camera on a portal uses the positive horizontal-ray epsilon limit to determine
its immediately adjacent sector. Strict band cores are scored only where the
live eye lies inside that adjacent volume; zero-distance vertical faces are
explicitly excluded. This tests a bounded set, not every camera or vertex tie.
"""
from pathlib import Path
import argparse,collections,hashlib,json,math,re,struct,sys,time
import numpy as np
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'tests'))
from test_episode_consistency import Camera,Mission,Wad,position
from test_source_bsp_render import original_map,LinedefOracle
p=argparse.ArgumentParser();p.add_argument('--rom',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--limit',type=int);a=p.parse_args();a.output.parent.mkdir(parents=True,exist_ok=True)
raw=a.rom.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
o=LinedefOracle(original_map(Path('/tmp/doom-sprite-splicing/doom1.wad')));fixtures=[]
for i,line in enumerate(o.lines):
 va,vb,*_,r,l=line
 if l==65535:continue
 n,f=o.sides[r][-1],o.sides[l][-1]
 if n==f or min(o.sectors[n][1]-o.sectors[n][0],o.sectors[f][1]-o.sectors[f][0])<56:continue
 ax,ay=o.vertices[va];bx,by=o.vertices[vb]
 if (ax+bx)%2 or (ay+by)%2:continue
 for yaw in [0,64,128,192]:fixtures.append((i,(ax+bx)//2,(ay+by)//2,yaw,n,f))
if a.limit:fixtures=fixtures[:a.limit]
m=Mission(raw,Wad('/tmp/doom-sprite-splicing/doom1.wad'),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);rows=[];start=time.monotonic()
for line,x,y,yaw,n,f in fixtures:
 state={};hooks=[]
 try:
  g=cam.view(x-m.ox,m.oy-y,yaw,1,geometry=True,hidden=range(m.objects))
  def entry(_):state['start']=g._cycles()
  def end(_):
   if 'start'in state:state['cycles']=g._cycles()-state['start']
  def capture(kind):
   def f(_):
    if 'result'in state:return
    state['result']=kind;state['canvas']=list(g.memory[3,0xa800:0xaa30]);state['depth']=list(g.memory[0xc1b8:0xc208]);state['eye']=struct.unpack('b',bytes([g.memory[0xc2d9]]))[0]*8+41;state['heights']=[[8*struct.unpack('b',bytes([g.memory[0xc500+8*s+k]]))[0]for k in [0,1]]for s in range(len(o.sectors))]
   return f
  for name,fun in [('_draw_performance',entry),('_finish_frame',end),('_geometry_source_pack',capture('source')),('_render_columns',capture('fallback'))]:
   z=sy[name];g.hook_register(z>>16,z&65535,fun,None);hooks.append((z>>16,z&65535))
  g.memory[0xc1a6]=1
  for refresh in range(1000):
   g.tick(1,False)
   if 'result'in state and 'cycles'in state:break
  else:raise AssertionError(('timeout',state))
  assert position(g)==(x-m.ox,m.oy-y)
  canvas=np.asarray(state.pop('canvas')).reshape(20,28);depth=state.pop('depth');heights=state.pop('heights');eye=state['eye'];errors=[];core=excluded=0
  for col in range(20):
   angle=-yaw*math.tau/256;screen=(4+8*col-80)/80;rx=math.cos(angle)+screen*math.sin(angle);ry=math.sin(angle)-screen*math.cos(angle)
   ray=o.ray(x+0.0001*rx,y+0.0001*ry,yaw,col,heights)
   # Restore depths to the exact original camera origin. The epsilon only
   # selects initial ownership; it must not perturb an exact distance shade.
   for hit in ray['hits']:
    hit['t']+=0.0001
    if abs(hit['t']-round(hit['t']))<1e-7:hit['t']=float(round(hit['t']))
   fl,ce=heights[ray['owner']]
   if not fl<eye<ce:excluded+=28;continue
   for band in range(28):
    py=4*band+2;q=o.surface(ray,eye,py);near=[o.surface(ray,eye,py+d)for d in [-2.25,2.25]]
    key=lambda r:(r['kind'],r['sector'],r['line'],r['ink'])
    if q['kind']=='unbounded' or ray['endpoint_tie'] or any(key(t)!=key(q)for t in near):excluded+=1;continue
    core+=1
    if q['ink']!=canvas[col,band]:errors.append([col,band,int(canvas[col,band]),q])
  row=dict(line=line,pose=[x,y,yaw],sectors=[n,f],**state,refreshes=refresh+1,reference_core=core,excluded=excluded,core_errors=len(errors),examples=errors[:12],canvas_sha256=hashlib.sha256(canvas.astype(np.uint8).tobytes()).hexdigest())
 except Exception as e:row=dict(line=line,pose=[x,y,yaw],sectors=[n,f],error=str(e))
 finally:
  for site in hooks:g.hook_deregister(*site)
 rows.append(row)
 if len(rows)%40==0:print(json.dumps(dict(done=len(rows),total=len(fixtures),seconds=time.monotonic()-start,counts=dict(collections.Counter(r.get('result','error')for r in rows)))),flush=True)
cam.gb.stop(save=False)
result=dict(method=__doc__,rom=str(a.rom),sha256=hashlib.sha256(raw).hexdigest(),seconds=time.monotonic()-start,counts=dict(collections.Counter(r.get('result','error')for r in rows)),records=rows)
a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k!='records'},indent=2))
