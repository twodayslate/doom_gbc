"""Fixed-pose native full-draw cycles, actual canvas/depth/LCD snapshots.

Actor-free fixed-camera redraw costs are not complete gameplay FPS. Sound is
enabled. Only a draw containing a source entry, exactly one source pack, and
no fallback is sampled. No-source/unfinished redraws are counted separately.
"""
from pathlib import Path
import argparse,hashlib,json,re,statistics,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'tests'))
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors,finish_pages
CASES=[('entrance',1056,-3616,64,()),('computer',2131,-2518,220,()),
 ('basic69',3232,-3856,129,()),('basic0',1596,-2533,61,()),
 ('stairs-bottom',405,-3232,128,()),('stairs-top',120,-3232,128,()),
 ('toxic-walkway',3024,-3278,28,()),('door-closed',1460,-2496,0,()),('door-open',1460,-2496,0,(4,))]
def run(rom,out,draws=3,scenes=None):
 raw=rom.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(rom)+'.debug/symbols.noi').read_text(),re.M)}
 out.mkdir(parents=True,exist_ok=True);wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');m=Mission(raw,wad,1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);records=[]
 for name,x,y,yaw,opened in CASES:
  if scenes and name not in scenes:continue
  g=cam.view(x-m.ox,m.oy-y,yaw,1,hidden=range(m.objects),geometry=True,opened=opened);clear_actors(g);finish_pages(g)
  state=dict(start=None,costs=[],source=0,pack=0,fallback=0,excluded_finishes=0,draw_source=0,draw_pack=0,draw_fallback=0)
  def start(_):
   state['start']=g._cycles()
   for name in ['source','pack','fallback']:state['draw_'+name]=0
  def end(_):
   if state['start'] is not None:
    if state['draw_source'] and state['draw_pack']==1 and not state['draw_fallback']:state['costs'].append(g._cycles()-state['start'])
    else:state['excluded_finishes']+=1
    state['start']=None
  def event(name):
   def f(_):state[name]+=1;state['draw_'+name]+=1
   return f
  hooks=[]
  for n,f in [('_draw_performance',start),('_finish_frame',end),('_render_source_bsp',event('source')),('_geometry_source_pack',event('pack')),('_render_columns',event('fallback'))]:
   z=sy[n];g.hook_register(z>>16,z&65535,f,None);hooks.append((z>>16,z&65535))
  for refresh in range(3000):
   g.memory[0xc1a6]=1;g.tick(1,False)
   if len(state['costs'])>=draws:break
  else:raise AssertionError((name,state))
  for bank,pc in hooks:g.hook_deregister(bank,pc)
  finish_pages(g);assert position(g)==(x-m.ox,m.oy-y)
  state.pop('start');costs=state['costs'];state.update(name=name,pose=[x,y,yaw],median_cycles=statistics.median(costs),draw_only_fps_ceiling=8388608/statistics.median(costs),refreshes=refresh+1)
  pixels=np.asarray(g.screen.ndarray).copy();canvas=np.array(g.memory[3,0xa800:0xaa30],dtype=np.uint8);depth=np.array(g.memory[0xc1b8:0xc208],dtype=np.uint8)
  np.savez_compressed(out/(name+'.npz'),pixels=pixels,canvas=canvas,depth=depth)
  state.update(canvas_sha256=hashlib.sha256(canvas.tobytes()).hexdigest(),lcd_sha256=hashlib.sha256(pixels.tobytes()).hexdigest())
  records.append(state);print(json.dumps(state),flush=True)
  (out/'report.json').write_text(json.dumps(dict(method=__doc__,rom=str(rom),sha256=hashlib.sha256(raw).hexdigest(),records=records),indent=2)+'\n')
 cam.gb.stop(save=False)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--rom',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--draws',type=int,default=3);p.add_argument('--scenes',nargs='+');a=p.parse_args();run(a.rom,a.out,a.draws,a.scenes)
