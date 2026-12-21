"""Independent source-tree induction checks and paired renderer replay for programs.

The certificate checks compile-time branch deletion at all polygon extrema.
Replay adds endpoint/tie/door probes; sampled replay alone is not the proof.
"""
from pathlib import Path
from fractions import Fraction
from functools import lru_cache
import argparse,collections,json,random,struct,sys,time
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'experiments/optimization-lab'),str(Path(__file__).parent)]
from visibility import Experiment
from visibility_replay import renderer
import visibility_replay
import source_bsp_v49 as sb
from regions_program import OUT

def source_leaf_order(e,row,x,y):
 todo=[len(e.nodes)-1];result=[]
 while todo:
  ref=todo.pop()
  if ref&32768:
   leaf=ref&32767;first,count,_=e.compiled_leaves[leaf]
   if any((row>>s)&1 for s in range(first,first+count)):result.append(ref)
  else:
   # Independent original Doom signed-side conventions in unreflected XY.
   nx,ny,dx,dy=e.nodes[ref][:4]
   if not dx:side=int(dy>0 if x<=nx else dy<0)
   elif not dy:side=int(dx<0 if y<=ny else dx>0)
   else:side=int((y-ny)*dx-(x-nx)*dy>=0)
   a,b=e.nodes[ref][-2:];todo.extend((a if side else b,b if side else a))
 return result

def native_side(e,nid,x,y):
 # Authenticate tie behavior directly through transformed original fields.
 x-=e.analysis['origin']['x'];y=e.analysis['origin']['y']-y
 node=e.nodes[nid];xx,yy,dx,dy=node[:4];g=__import__('math').gcd(dx,dy)
 n=(xx-e.analysis['origin']['x'],e.analysis['origin']['y']-yy,dx//g,-dy//g)
 return sb.reflected_side(x,y,n)

def interpret(e,program,x,y):
 result=[];todo=[(0,len(program))];sides=[]
 while todo:
  pc,end=todo.pop()
  while pc<end:
   op=program[pc];pc+=1
   if op!=255:result.append(op|32768);continue
   nid=program[pc];aa,bb=struct.unpack_from('<HH',program,pc+1);pc+=5;a=pc;b=a+aa;after=b+bb
   assert after<=end
   side=native_side(e,nid,x,y);sides.append(nid)
   # Preserve both child programs in source near-to-far order.
   if after<end:todo.append((after,end))
   if side:todo.extend(((a,b),(b,after)))
   else:todo.extend(((b,after),(a,b)))
   break
 return result,sides

def prove(e,rows,programs):
 totals=collections.Counter()
 for rid,(row,raw,poly)in enumerate(zip(rows,programs,e.polygons)):
  def source(ref):
   if ref&32768:
    lid=ref&32767;first,count,_=e.compiled_leaves[lid]
    # Recompute candidate membership from each source segment, not cached
    # subtree masks or the compiler's relevant-node routine.
    keep=any((row>>sid)&1 for sid in range(first,first+count));totals['leaf_membership']+=1
    return bytes((lid,))if keep else b''
   a,b=e.nodes[ref][-2:];aa,bb=source(a),source(b)
   if not aa or not bb:totals['empty_child_deletions']+=1;return aa+bb
   nx,ny,dx,dy=e.nodes[ref][:4]
   # Fraction proof independent of compiler dot_plane helper.
   determinants=[Fraction(dx)*(y-ny)-Fraction(dy)*(x-nx)for x,y in poly]
   if all(d<0 for d in determinants):totals['strict_side_extrema']+=len(poly);totals['constant_nodes']+=1;return aa+bb
   if all(d>0 for d in determinants):totals['strict_side_extrema']+=len(poly);totals['constant_nodes']+=1;return bb+aa
   totals['retained_dynamic_nodes']+=1
   return bytes((255,ref))+struct.pack('<HH',len(aa),len(bb))+aa+bb
  expected=source(len(e.nodes)-1)
  assert expected==raw,rid
 return dict(totals)

def make_replay(e,rows,programs):
 def program_order(region,x,y):return interpret(e,programs[region],x,y)[0]
 src=Path(visibility_replay.__file__).read_text();start=src.index('def renderer(');end=src.index('\ndef main():',start);block=src[start:end]
 block=block.replace("stop=text.index(' ref,core,*_=oracle.reference')", "text=text.replace(' stack=[root]',\" stack=list(reversed(program_order(region,ox,oy))) if mode=='program' else [root]\")\n    stop=text.index(' ref,core,*_=oracle.reference')")
 block=block.replace("env=dict(experiment=experiment,pvs=pvs,__name__='visibility_replay_model')", "env=dict(experiment=experiment,pvs=pvs,program_order=program_order,__name__='visibility_replay_model')")
 env=dict(visibility_replay.__dict__,program_order=program_order);exec(compile(block,'<program replay builder>','exec'),env)
 return env['renderer'](e,rows)

def main():
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int);cli=p.parse_args();e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));raw=(ROOT/'build/optimization-lab/visibility/region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)];programs=[bytes.fromhex(s)for s in json.loads((OUT/'programs.json').read_text())]
 operand_checks=stack_bound=0
 for raw in programs:
  todo=[(0,len(raw))]
  while todo:
   pc,end=todo.pop()
   while pc<end:
    op=raw[pc];pc+=1;operand_checks+=1
    if op!=255:assert op<237;continue
    nid=raw[pc];aa,bb=struct.unpack_from('<HH',raw,pc+1);pc+=5;assert nid<236 and aa>0 and bb>0
    a=pc;b=a+aa;after=b+bb;assert after<=end
    if after<end:todo.append((after,end))
    todo.extend(((a,b),(b,after)));stack_bound=max(stack_bound,len(todo));break
 assert max(map(len,programs))<=956 and stack_bound<64
 proof=prove(e,rows,programs);run,cases=make_replay(e,rows,programs);fixtures=[];order_tests=0;order_fail=[]
 # Extrema + strict interior, including exact partition ties, and all authored
 # source vertices. Point ownership is obtained from the actual source BSP.
 def region_at(x,y):
  ref=len(e.nodes)-1
  while not ref&32768:ref=e.nodes[ref][-2+native_side(e,ref,x,y)]
  return ref&32767
 probes=set(e.vertices)
 for poly in e.polygons:
  probes.add((sum(x for x,y in poly)/len(poly),sum(y for x,y in poly)/len(poly)))
  probes.update(poly)
 for x,y in probes:
  rid=region_at(x,y);expected=source_leaf_order(e,rows[rid],x,y);actual,_=interpret(e,programs[rid],x,y);order_tests+=1
  if expected!=actual:order_fail.append(dict(region=rid,pose=[str(x),str(y)]))
 assert not order_fail,order_fail[:3]
 for name,x,y,yaw,opened in cases:
  for turn in (0,16,64,128):
   for state,changes in [('authored',None),('open',[(4,e.sectors[4][0],88)]),('partial',[(4,e.sectors[4][0],32)]),('raised',[(4,40,88)])]:fixtures.append((name,x,y,(yaw+turn)&255,opened,changes))
 for rid,poly in enumerate(e.polygons):
  x,y=round(sum(p[0]for p in poly)/len(poly)),round(sum(p[1]for p in poly)/len(poly))
  for yaw in range(0,256,32):fixtures.append(('region%d'%rid,x,y,yaw,(),None))
 if cli.limit:fixtures=fixtures[:cli.limit]
 fields=('canvas','depth','top','bottom','owner','closed');work=('nodes','leaves','segments','projected','hits');records=[];failures=[];started=time.monotonic()
 for i,(name,x,y,yaw,opened,changes)in enumerate(fixtures):
  base=run(x,y,yaw,opened,'base',changes)
  if 'error'in base:continue
  got=run(x,y,yaw,opened,'program',changes);bad=[k for k in fields if got.get(k)!=base[k]]
  if bad:failures.append(dict(name=name,pose=[x,y,yaw],fields=bad,base=base,actual=got))
  records.append(dict(name=name,pose=[x,y,yaw],base={k:base[k]for k in work},program={k:got.get(k)for k in work}))
  if(i+1)%250==0:print(json.dumps(dict(done=i+1,total=len(fixtures),failures=len(failures))),flush=True)
 summary=dict(kind=__doc__,immutable_operand_checks=operand_checks,fixed_order_pending_interval_high_water=stack_bound,all_child_orders_pending_bound=2*e.analysis['max_depth'],work_count_limitation='program.nodes excludes dynamic program interpretation and is not a CPU work saving claim',independent_induction=proof,order_probes=order_tests,order_failures=order_fail,replay_cases=len(records),replay_failures=len(failures),seconds=time.monotonic()-started,work={mode:{k:sum(r[mode][k]for r in records)for k in work}for mode in ['base','program']})
 (OUT/'proof-summary.json').write_text(json.dumps(summary,indent=2)+'\n');(OUT/'replay-records.json').write_text(json.dumps(records,separators=(',',':'))+'\n');(OUT/'replay-failures.json').write_text(json.dumps(failures,separators=(',',':'))+'\n');print(json.dumps(summary,indent=2));assert not failures
if __name__=='__main__':main()
