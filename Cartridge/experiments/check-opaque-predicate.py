"""Exercise the literal native opaque predicate against independent rational source geometry."""
import sys,struct,math,random,json,re,hashlib,subprocess,argparse,shutil
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests')]
p=argparse.ArgumentParser(description='Compare the native finite opaque-edge predicate with exact original-map rational endpoints.');p.add_argument('--wad',type=Path,required=True);p.add_argument('--output',type=Path,default=ROOT/'build/edge-join-audit/opaque-predicate-native.json');p.add_argument('--lcc',type=Path);p.add_argument('--origin-mode',choices=('exact','compiled'),default='exact',help='Exact integer camera phases, or retained four-unit compiled-ray centers.');args=p.parse_args();args.output.parent.mkdir(parents=True,exist_ok=True)
from test_walls import Wad,level_chunks
from pyboy import PyBoy
source=(ROOT/'plugins/phobos/engine/src/states/opaque_cells.c').read_text();function=source[source.index('static uint8_t possible_crossing'):source.index('/* Called by the copied')]
w=Wad(args.wad);edges=[]
for mission in range(1,10):
 chunks=level_chunks(w,1,mission);v=list(struct.iter_unpack('<hh',chunks['VERTEXES']))
 for a,b,_,_,_,r,l in struct.iter_unpack('<7H',chunks['LINEDEFS']):
  if l!=65535:continue
  A=(v[a][0],-v[a][1]);B=(v[b][0],-v[b][1]);vx=B[0]-A[0];vy=B[1]-A[1];g=math.gcd(vx,vy)
  if g:edges.append((A,B,vy//g,-vx//g))
rng=random.Random(5362);cases=[];true_hits=0;categories={};phase_counts={};maximum_normal=0;actual_phases={};bounded_cases=0
while len(cases)<512:
 category='finite-hit' if len(cases)<256 else 'max-normal' if len(cases)<288 else 'endpoint' if len(cases)<416 else 'random'
 A,B,nx,ny=rng.choice([e for e in edges if max(abs(e[2]),abs(e[3]))==540]) if category=='max-normal' else rng.choice(edges);u=rng.random();cx=math.floor((A[0]+u*(B[0]-A[0]))/16)*16;cy=math.floor((A[1]+u*(B[1]-A[1]))/16)*16
 left=max(0,min(A[0],B[0])-cx);right=min(16,max(A[0],B[0])-cx);top=max(0,min(A[1],B[1])-cy);bottom=min(16,max(A[1],B[1])-cy);c=nx*(A[0]-cx)+ny*(A[1]-cy)
 if left>right or top>bottom or abs(c)>32767:continue
 points=set()
 if ny:
  for x in(left,right):
   y=Fraction(c-nx*x,ny)
   if top<=y<=bottom:points.add((Fraction(x),y))
 if nx:
  for y in(top,bottom):
   x=Fraction(c-ny*y,nx)
   if left<=x<=right:points.add((x,Fraction(y)))
 if not points:continue
 phase=len(cases)%16
 if args.origin_mode=='compiled':
  rx=rng.randrange(-11,12)*16+2+4*(phase&3);ry=rng.randrange(-11,12)*16+2+4*(phase>>2)
 else:
  rx=rng.randrange(-11,12)*16+(phase&3);ry=rng.randrange(-11,12)*16+(phase>>2)
  if category=='max-normal':
   rx=(200 if not(phase&3) else 196+(phase&3));ry=-184+(phase>>2)
 target=sorted(points)[0] if category=='endpoint' else tuple(sum(p[j] for p in points)/len(points) for j in (0,1))
 bearing=(round(math.atan2(float(target[1])-ry,float(target[0])-rx)*256/math.tau)+(rng.choice((-1,0,1)) if category=='endpoint' else 0))&255 if category!='random' else rng.randrange(256)
 angle=bearing*math.tau/256;dx=round(1024*math.cos(angle));dy=round(1024*math.sin(angle));margin=abs(dx)+abs(dy)
 sides=[dx*(4*y-4*ry)-dy*(4*x-4*rx)for x,y in points]
 expected=int(not(all(s>margin for s in sides) or all(s<-margin for s in sides)))
 # A true finite source hit must never be certified empty by the rounded-vector predicate.
 den=nx*math.cos(angle)+ny*math.sin(angle);hit=False
 if abs(den)>1e-8:
  t=(c-nx*rx-ny*ry)/den;x=rx+t*math.cos(angle);y=ry+t*math.sin(angle)
  if t>=0 and left-1e-8<=x<=right+1e-8 and top-1e-8<=y<=bottom+1e-8:
   hit=True;assert expected,(A,B,cx,cy,rx,ry,bearing)
 if category=='finite-hit' and not hit:continue
 phasekey=f'{rx&3},{ry&3}';actual_phases[phasekey]=actual_phases.get(phasekey,0)+1;bounded_cases+=int(max(abs(rx),abs(ry))>=184)
 true_hits+=hit;maximum_normal=max(maximum_normal,abs(nx),abs(ny));categories[category]=categories.get(category,0)+1;phase_counts[phase]=phase_counts.get(phase,0)+1
 cases.append((nx,ny,c,left,right,top,bottom,4*rx,4*ry,dx,dy,expected))
header='#include <gb/gb.h>\n#include <stdint.h>\ntypedef struct{int16_t nx,ny,c;uint8_t left,right,top,bottom;}OpaqueEdge;\n'
header+=function+'\ntypedef struct{OpaqueEdge edge;int16_t rx,ry,dx,dy;uint8_t expected;}Case;\nstatic const Case cases[]={\n'
for nx,ny,c,l,r,t,b,rx,ry,dx,dy,exp in cases:header+='{{'+','.join(map(str,(nx,ny,c,l,r,t,b)))+'},'+','.join(map(str,(rx,ry,dx,dy,exp)))+'},\n'
header+='};\nvoid main(void){uint16_t i;for(i=0;i<512;++i){const Case*p=cases+i;uint8_t actual=possible_crossing(&p->edge,p->rx,p->ry,p->dx,p->dy);if(actual!=p->expected){*(uint16_t*)0xcff1=i;*(uint8_t*)0xcff3=actual;*(uint8_t*)0xcff4=p->expected;*(uint8_t*)0xcff0=0xee;while(1);}}*(uint8_t*)0xcff0=0xa5;while(1);}\n'
p=args.output.with_suffix('.c');p.write_text(header);native_rom=args.output.with_suffix('.gbc')
lcc=str(args.lcc or shutil.which('lcc') or (Path.home()/'Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc'));subprocess.run([lcc,'-Wm-yt0x1E','-Wm-yo4','-Wm-ya4','-Wm-yC','-o',str(native_rom),str(p)],check=True)
gb=PyBoy(str(native_rom),window='null');gb.set_emulation_speed(0)
for ticks in range(2000):
 gb.tick(1,False)
 if gb.memory[0xcff0]in(0xa5,0xee):break
result={'case_count':512,'origin_mode':args.origin_mode,'origin_integer_mod4_counts':actual_phases,'at_bounds_cases':bounded_cases,'source_sha256':hashlib.sha256(function.encode()).hexdigest(),'native_status':gb.memory[0xcff0],'ticks':ticks,'true_source_hits_no_false_negative':true_hits,'categories':categories,'source_cell_phase_counts':phase_counts,'maximum_source_normal':maximum_normal,'degenerate_bbox_cases':sum(c[3]==c[4] or c[5]==c[6] for c in cases),'failure_index':int.from_bytes(bytes(gb.memory[0xcff1:0xcff3]),'little'),'actual':gb.memory[0xcff3],'expected':gb.memory[0xcff4]};print(json.dumps(result));assert gb.memory[0xcff0]==0xa5,result;gb.stop(save=False);args.output.write_text(json.dumps(result,indent=2)+'\n');assert true_hits>=256 and len(phase_counts)==16 and maximum_normal==540
assert len(actual_phases)==(16 if args.origin_mode=='exact' else 1)
if args.origin_mode=='exact':assert bounded_cases>=32
