"""Bounded native portal routing audit at exact mesh vertices and tangent rays.

Observational hooks validate every painted physical ray against independent
exact convex halfplanes. No native work/camera is skipped or repaired. These
are adversarial geometry cameras, including unwalkable boundary positions;
results are correctness diagnostics, not native FPS or visual-fidelity scores.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter,defaultdict
import argparse,hashlib,json,math,re,struct,sys,time
import numpy as np
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests')]
from test_episode_consistency import Camera,Mission,Wad,position
from test_ledge_visibility import clear_actors
P=argparse.ArgumentParser();P.add_argument('--rom',type=Path,default=ROOT/'build/doom-portal-experiment-v54.gbc');P.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/round3/portal/vertex-audit');P.add_argument('--limit',type=int);P.add_argument('--stop-after-bad-successes',type=int,default=5);a=P.parse_args();a.out.mkdir(parents=True,exist_ok=True)
raw=a.rom.read_bytes();sy={k:int(v,16)for k,v in re.findall(r'^DEF (\S+) (0x\w+)$',Path(str(a.rom)+'.debug/symbols.noi').read_text(),re.M)}
N=ROOT/'build/optimization-lab/round3/portal/native';meta=json.loads((N/'metadata.json').read_text());blob=(N/'mesh.bin').read_bytes();assert hashlib.sha256(blob).hexdigest()==meta['sha256'];assert raw[498*16384:498*16384+len(blob)]==blob
source=ROOT/'build/optimization-lab/round3/portal/official/source-candidate.c';local=N/'linked/source_bsp';assert source.read_bytes()==local.with_suffix('.c').read_bytes()
off={k:int(v,16)for k,v in re.findall(r'^\s*8\s+_(\w+)\s+(\w+)\s+[GR]+',local.with_suffix('.sym').read_text(),re.M)}
public=sy['_render_source_bsp'];bank=public>>16;base=(public&65535)-off['render_source_bsp'];private={name:(bank,base+off[name])for name in ['source_ray_depth','portal_route']};checks={}
for name,(physical,pc)in private.items():
 for line in local.with_suffix('.lst').read_text().splitlines():
  m=re.match(r'\s*([0-9A-F]{8})\s+([0-9A-F]{2}(?:\s+[0-9A-F]{2})*)(?:\s+\[|\s+\d)',line)
  if m and off[name]<=int(m[1],16)<off[name]+8:
   delta=int(m[1],16)-off[name];prefix=bytes.fromhex(m[2]);at=physical*16384+pc+delta-16384;assert raw[at:at+len(prefix)]==prefix,(name,hex(pc),prefix.hex(),raw[at:at+len(prefix)].hex());checks[name]=dict(bank=physical,pc=pc,offset=delta,prefix=prefix.hex());break
 else:raise AssertionError(('listing-auth',name))
o=meta['offsets'];cells=[struct.unpack_from('<HBB',blob,4*i)for i in range(meta['cells'])];segments=[blob[o['PORTAL_SEGS_OFFSET']+12*i:o['PORTAL_SEGS_OFFSET']+12*(i+1)]for i in range(meta['edges'])];normals=[struct.unpack_from('<hh',blob,o['PORTAL_NORMALS_OFFSET']+4*i)for i in range(meta['normals'])];vertices=[struct.unpack_from('<HH',raw,462*16384+16+4*i)for i in range(467)];sine=list(struct.unpack_from('<256h',blob,o['PORTAL_TRIG_OFFSET']));planes=[];cellrows=[]
for idx,z in enumerate(segments):
 va,vb,near,far,flags,axis,n=struct.unpack_from('<HHBBBBB',z);nx,ny=normals[n];plane=int.from_bytes(z[9:12],'little',signed=True);planes.append((nx,ny,plane));assert 0<=va<467 and 0<=vb<467 and plane==nx*vertices[va][0]+ny*vertices[va][1]
for first,count,sector in cells:cellrows.append(list(range(first,first+count)))
used=sorted(set(v for z in segments for v in struct.unpack_from('<HH',z)));point_cells=defaultdict(set)
for cell,row in enumerate(cellrows):
 for edge in row:
  for v in struct.unpack_from('<HH',segments[edge]):point_cells[v].add(cell)
def strict_cell(x,y):
 for cell,row in enumerate(cellrows):
  if all(plane-nx*x-ny*y>0 for edge in row for nx,ny,plane in [planes[edge]]):return cell
 return None
# Native source coordinates, no rounded original-map conversion.
fixtures=[]
for v in used:
 for yaw in range(0,256,32):fixtures.append(dict(kind='camera-on-vertex',vertex=v,source_pose=[*vertices[v],yaw],degree=len(point_cells[v])))
tangents=[];seen=set()
# Each selected interior camera has a representative native ray exactly
# through a mesh vertex. This targets traversal through a vertex rather than
# just camera ownership at the vertex. Keep a bounded spread of vertex IDs.
for v in used:
 x,y=vertices[v];accepted=0
 for yaw in [0,64,128,192]:
  cs,sn=sine[(yaw+64)&255],sine[yaw]
  for col in [0,5,9,10,14,19]:
   s=8*col-76;rx,ry=80*cs-s*sn,80*sn+s*cs;div=math.gcd(rx,ry);rx//=div;ry//=div;p=(x-4*rx,y-4*ry,yaw)
   if p in seen or not(0<=p[0]<65536 and 0<=p[1]<65536):continue
   cell=strict_cell(*p[:2])
   if cell is None:continue
   seen.add(p);tangents.append(dict(kind='ray-through-vertex',vertex=v,source_pose=list(p),column=col,initial_cell=cell,degree=len(point_cells[v])));accepted+=1
   if accepted>=2:break
  if accepted>=2:break
# Interleave both classes, so a bounded early stop cannot omit tangent tests.
combined=[]
for i in range(max(len(fixtures),len(tangents))):
 if i<len(fixtures):combined.append(fixtures[i])
 if i<len(tangents):combined.append(tangents[i])
fixtures=combined[:a.limit]if a.limit else combined
(a.out/'fixtures.json').write_text(json.dumps(dict(camera_on_vertex_total=len(used)*8,ray_through_vertex_total=len(tangents),selected=len(fixtures),records=fixtures),indent=2)+'\n')
wad=Wad('/tmp/doom-sprite-splicing/doom1.wad');mission=Mission(raw,wad,1);cam=Camera(raw,mission,1,sound=True,readiness_refreshes=900);records=[];started=time.monotonic();bad=0
for index,fixture in enumerate(fixtures):
 x,y,yaw=fixture['source_pose'];state=dict(active=False,result=None,events=0,route_events=0,violations=[],last_depth={},entered_at={},expected_cache={},source_entries=0,first_cpu=None);hooks=[]
 cs,sn=sine[(yaw+64)&255],sine[yaw];K=1<<96;rays=[((80*cs-(8*c-76)*sn)*K-sn,(80*sn+(8*c-76)*cs)*K+cs)for c in range(20)]
 def exit_cell(cell,col):
  key=(cell,col)
  if key in state['expected_cache']:return state['expected_cache'][key]
  lo=F(0);hi=None;exits=[];rx,ry=rays[col]
  for edge in cellrows[cell]:
   nx,ny,plane=planes[edge];dist=plane-nx*x-ny*y;den=nx*rx+ny*ry
   if not den:
    if dist<0:state['expected_cache'][key]=None;return None
    continue
   t=F(dist,den)
   if den>0:
    if hi is None or t<hi:hi=t;exits=[edge]
    elif t==hi:exits.append(edge)
   else:lo=max(lo,t)
  result=dict(edges=exits,entry=max(lo,F(0)),exit=hi) if hi is not None and hi>max(lo,F(0))else None
  state['expected_cache'][key]=result;return result
 try:
  g=cam.view(x,y,yaw,1,geometry=True,hidden=range(mission.objects));clear_actors(g)
  def source_entry(_):
   if state['result']is not None:return
   state.update(active=True,events=0,route_events=0,violations=[],last_depth={},entered_at={},source_entries=state['source_entries']+1,first_cpu=g._cycles())
  def depth_entry(_):
   if not state['active']or state['result']is not None:return
   cell=g.memory[3,0xa616];col=g.memory[3,0xa474];seg=bytes(g.memory[3,0xa420:0xa42c]);state['events']+=1
   if cell>=len(cells)or col>=20:state['violations'].append(dict(kind='index-out-of-bounds',cell=cell,col=col));return
   expected=exit_cell(cell,col);actual=[e for e in cellrows[cell]if segments[e]==seg]
   if not expected or not any(e in expected['edges'] for e in actual):
    state['violations'].append(dict(kind='wrong-cell-or-exit',cell=cell,col=col,actual_edges=actual,expected_edges=expected['edges'] if expected else None))
   if expected and expected['exit']<=state['entered_at'].get(col,F(0)):
    state['violations'].append(dict(kind='physical-depth-regressed',cell=cell,col=col))
   near=seg[4];owner=g.memory[3,0xa49e+col]
   if near!=cells[cell][2]or owner!=near:state['violations'].append(dict(kind='sector-owner',cell=cell,col=col,near=near,owner=owner,cell_sector=cells[cell][2]))
   n,d=struct.unpack('<ii',bytes(g.memory[3,0xa4d0:0xa4d8]));shift=g.memory[3,0xa475];norm=d>>shift if d>0 else 0
   q=n//norm if norm and n>=0 else 0;q=max(1,q)if norm and 0<=q<32768 else 0
   state['last_depth'][col]=q
  def routed(_):
   if not state['active']or state['result']is not None:return
   cell=g.memory[3,0xa616];first,end=struct.unpack('<hh',bytes(g.memory[3,0xa4be:0xa4c2]));seg=bytes(g.memory[3,0xa420:0xa42c])
   if cell>=len(cells)or not(0<=first<=20 and 0<=end<=20):state['violations'].append(dict(kind='route-bounds',cell=cell,first=first,end=end));return
   for col in range(first,end):
    if g.memory[3,0xa600+col]!=cell or g.memory[3,0xa476+col]>=g.memory[3,0xa48a+col]:continue
    state['route_events']+=1;expected=exit_cell(cell,col);actual=[e for e in cellrows[cell]if segments[e]==seg];previous=state['entered_at'].get(col,F(0))
    if not expected or not any(e in expected['edges'] for e in actual):
     state['violations'].append(dict(kind='route-wrong-cell-or-exit',cell=cell,col=col,actual_edges=actual,expected_edges=expected['edges'] if expected else None));continue
    if expected['entry']!=previous or expected['exit']<=previous:
     state['violations'].append(dict(kind='nonmonotonic-or-nonadjacent-route',cell=cell,col=col,entry=str(expected['entry']),previous=str(previous),exit=str(expected['exit'])))
    state['entered_at'][col]=expected['exit']
  def packed(_):
   if not state['active']or state['result']is not None:return
   state['result']='source';state['active']=False
   canvas=bytes(g.memory[3,0xa800:0xaa30]);depth=struct.unpack('<40H',bytes(g.memory[0xc1b8:0xc208]));closed=g.memory[3,0xa473];top=list(g.memory[3,0xa476:0xa48a]);bottom=list(g.memory[3,0xa48a:0xa49e])
   if closed!=20 or any(t<b for t,b in zip(top,bottom))or any(v>=8 for v in canvas):state['violations'].append(dict(kind='incomplete-source-page',closed=closed,top=top,bottom=bottom,max_ink=max(canvas)))
   for col in range(20):
    if depth[2*col]!=depth[2*col+1]or not 0<depth[2*col]<32768 or depth[2*col]!=state['last_depth'].get(col):state['violations'].append(dict(kind='closing-depth',col=col,pair=depth[2*col:2*col+2],last_expected=state['last_depth'].get(col)))
   state['canvas_sha256']=hashlib.sha256(canvas).hexdigest();state['depth_sha256']=hashlib.sha256(bytes(g.memory[0xc1b8:0xc208])).hexdigest()
  def fallback(_):
   if state['result']is None:state['result']='fallback';state['active']=False
  def finish(_):
   if state['result']is not None and'draw_cycles'not in state:state['draw_cycles']=g._cycles()-(state['first_cpu']or g._cycles())
  for z,callback in [(sy['_render_source_bsp'],source_entry),(sy['_geometry_source_pack'],packed),(sy['_render_columns'],fallback),(sy['_finish_frame'],finish),(private['source_ray_depth'][0]<<16|private['source_ray_depth'][1],depth_entry),(private['portal_route'][0]<<16|private['portal_route'][1],routed)]:
   site=(z>>16,z&65535);g.hook_register(*site,callback,None);hooks.append(site)
  for refresh in range(1200):
   g.memory[0xc1a6]=1;g.tick(1,False)
   if'draw_cycles'in state:break
  else:raise AssertionError(('timeout',state['result'],g.memory[0xc180]))
  assert position(g)==(x,y)
  row=dict(index=index,**fixture,result=state['result'],source_entries=state['source_entries'],painted_physical_rays=state['events'],routed_portal_rays=state['route_events'],violations=state['violations'],refreshes=refresh+1,draw_cycles=state['draw_cycles'],**{k:state[k]for k in ['canvas_sha256','depth_sha256']if k in state})
  if state['result']=='source'and state['violations']:
   bad+=1;np.savez_compressed(a.out/('bad-success-%03d.npz'%index),canvas=np.array(g.memory[3,0xa800:0xaa30]),depth=np.array(g.memory[0xc1b8:0xc208]),lcd=np.asarray(g.screen.ndarray))
 except Exception as e:row=dict(index=index,**fixture,error=str(e))
 finally:
  for site in hooks:g.hook_deregister(*site)
 records.append(row)
 if len(records)%40==0:print(json.dumps(dict(done=len(records),selected=len(fixtures),bad_successes=bad,counts=dict(Counter(r.get('result','error')for r in records)),seconds=time.monotonic()-started)),flush=True)
 if bad>=a.stop_after_bad_successes:break
cam.gb.stop(save=False)
report=dict(method=__doc__,rom=str(a.rom),sha256=hashlib.sha256(raw).hexdigest(),metadata_sha256=hashlib.sha256(blob).hexdigest(),source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),hook_authentication=checks,cases_selected=len(fixtures),cases_tested=len(records),stopped_at_bad_success_limit=bad>=a.stop_after_bad_successes,bad_successes=bad,counts=dict(Counter(r.get('result','error')for r in records)),seconds=time.monotonic()-started,records=records,limitations=['Exact convex-cell membership/exit checks use the authored integer mesh and native Q256 ray with a positive screen-X symbolic limit.','Every active routed ray also checks exact edge-neighbor entry adjacency and strictly increasing exit distance; this includes artificial cell seams.', 'Fallback rays may carry routing violations; only violations on a completed source pack are scored as bad successes.','No full visual/RGB/original-PC semantic fidelity claim. Geometry-only mode hides actors; sound remains natively enabled.','Camera-on-wall/vertex views can be unwalkable diagnostic positions; this does not establish ordinary-route gameplay reachability.','Hooks are observational but these heavily instrumented traces are not timing/FPS measurements.'])
(a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if k not in['records','limitations']},indent=2))
