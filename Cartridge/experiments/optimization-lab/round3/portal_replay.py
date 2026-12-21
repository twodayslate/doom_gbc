"""Live-height original-linedef portal traversal host correctness experiment.

Portal task rays use exact Fraction intersections with the certified convex
mesh. Surface projection uses the existing Q256 trigonometry and 20x28 ink
rules. Original-WAD analytic crossings independently score PC core bands.
Host work counts are not native cycles or FPS.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter,defaultdict
import argparse,inspect,json,math,sys,textwrap,time
import numpy as np
from portal_mesh import Experiment,ROOT,OUT,cross,area,inside_triangle,between
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab')]
from test_source_bsp_render import LinedefOracle,original_map
from measure_variant import CASES
from visibility_replay import renderer

# Fork only the independent oracle's camera-ray basis, preserving its
# original-linedef crossing, surface classification and core-mask logic.
# The real-PC trigonometric comparison remains a separately recorded result.
_qray=textwrap.dedent(inspect.getsource(LinedefOracle.ray)).replace('math.cos(angle)','self.cs').replace('math.sin(angle)','self.sn')
_qray=_qray.replace('owner = self.sector_at(x,y)','owner = self.owner_override[col]').replace('owner=self.sector_at(x,y)','owner=self.owner_override[col]')
_qenv={'math':math};exec(compile(_qray,'<original WAD oracle, Q256 camera rays>','exec'),_qenv)
class QOracle(LinedefOracle):ray=_qenv['ray']

def vector_cross(a,b):return a[0]*b[1]-a[1]*b[0]
def inside_direction(p,ray,poly):
    for a,b in zip(poly,poly[1:]+poly[:1]):
        d=cross(a,b,p)
        if d<0:return False
        if d==0 and vector_cross((b[0]-a[0],b[1]-a[1]),ray)<0:return False
    return True
class PortalRenderer:
    def __init__(self,e,cells,edges):
        self.e=e;self.cells=cells;self.edges=edges
        self.oracle=LinedefOracle(original_map(Path('/tmp/doom-sprite-splicing/doom1.wad')))
        self.qoracle=QOracle(original_map(Path('/tmp/doom-sprite-splicing/doom1.wad')))
        text=(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text();self.sin=list(map(int,text.split('{')[1].split('}')[0].split(',')))
        self.vertex_cells=defaultdict(set)
        for i,p in enumerate(edges):
            for q in p:
                for vertex in(q['a'],q['b']):self.vertex_cells[tuple(vertex)].add(i)
    def seed(self,p,rays):
        # Exact interior or infinitesimal ray containment. Multiple matches
        # are allowed only along artificial same-sector convex-cell seams.
        result=[]
        for ray in rays:
            choices=[i for i,c in enumerate(self.cells)if inside_direction(p,ray,c['poly'])]
            if not choices:raise ValueError(('seed-outside',p,ray))
            if len({self.cells[c]['sector']for c in choices})!=1:raise ValueError(('seed-sector-tie',p,ray,choices))
            result.append(min(choices))
        return result
    def exit(self,p,ray,lid,previous,stats):
        hits=[]
        for q in self.edges[lid]:
            a,b=q['a'],q['b'];edge=(b[0]-a[0],b[1]-a[1]);den=vector_cross(edge,ray);dist=cross(a,b,p);stats['edge_tests']+=1
            if den>=0:continue
            t=F(-dist,den)
            if t<=previous:continue
            at=(p[0]+t*ray[0],p[1]+t*ray[1])
            if not between(a,b,at):continue
            hits.append((t,q,at))
        if not hits:raise ValueError(('no-exit',lid,previous))
        t=min(h[0]for h in hits);selected=[h for h in hits if h[0]==t]
        if len(selected)>1:
            physical=[h for h in selected if h[1]['linedef']!=65535]
            if len(physical)>1:raise ValueError(('physical-vertex-tie',lid,t,[h[1]for h in physical]))
            if physical:selected=physical
            stats['exit_vertex_ties']+=1
        _,q,at=selected[0];neighbor=q['neighbor']
        # A ray may cross a convex split vertex directly into a cell that
        # touches by that vertex, rather than through a finite edge.
        if neighbor!=65535 and not inside_direction(at,ray,self.cells[neighbor]['poly']):
            choices=[i for i in self.vertex_cells.get(tuple(at),())if i!=lid and inside_direction(at,ray,self.cells[i]['poly'])]
            if not choices:raise ValueError(('vertex-fan-no-exit',lid,at))
            sectors={self.cells[i]['sector']for i in choices}
            if len(sectors)!=1:raise ValueError(('vertex-fan-sector-tie',lid,at,choices))
            neighbor=min(choices);stats['vertex_fan_handoffs']+=1
        return t,q,neighbor
    def run(self,x,y,yaw,opened=(),changes=None,pc=True,eye_override=None):
        e=self.e;cs,sn=self.sin[(yaw+64)&255],self.sin[yaw];p=(x,y)
        # Half-open projected spans select the surface immediately to the
        # right of an exact shared endpoint. A symbolic positive screen-X
        # perturbation realizes that convention, while depth uses the exact
        # unperturbed hardware ray. 2^-96 is below the certified integer
        # determinant order bound; this is not a sampled epsilon guess.
        epsilon_den=1<<96
        rays=[((80*cs-(8*c-76)*sn)*epsilon_den-sn,(-80*sn-(8*c-76)*cs)*epsilon_den-cs)for c in range(20)]
        stats=Counter();canvas=np.zeros((20,28),np.uint8);depths=[0]*20;tops=[0]*20;bottoms=[28]*20;visited=[[]for _ in range(20)];physical=[];errors=[]
        heights=[list(s[:2])for s in e.sectors]
        for sec in opened:heights[sec][1]=88
        if changes:
            for sec,fl,ce in changes:heights[sec]=[fl,ce]
        try:
            seeds=self.seed(p,rays)
            # Eye is physical camera floor, independent of each ray's forward
            # sector at exact step boundaries. Interior fixtures have one owner.
            floor_sectors={self.cells[s]['sector']for s in seeds}
            eye=max(heights[s][0]for s in floor_sectors)+41
            if eye_override is not None:eye=eye_override
        except ValueError as ex:return dict(error=str(ex),stats=dict(stats))
        def band(sec,d,ceil):return(min(112,max(0,round(56+(eye-heights[sec][ceil])*(320/3)/d)))+2)//4
        def solid(c,first,end,ink):
            if first<end:canvas[c,first:end]=ink
        def floor(c,first,end,sec):
            for b in range(first,end):
                dy=4*b+2-56;h=eye-heights[sec][0];distance=h*(320/3)/dy if dy>0 and h>0 else float('inf')
                canvas[c,b]=7 if distance>=512 else 1 if distance>=256 else 0 if distance>=128 else 2
        for col,(seed,ray)in enumerate(zip(seeds,rays)):
            current=seed;previous=F(-1);top,bottom=0,28
            for step in range(len(self.cells)+1):
                if current in visited[col]:errors.append(('cell-cycle',col,current));break
                visited[col].append(current);stats['cell_visits']+=1
                try:t,q,neighbor=self.exit(p,ray,current,previous,stats)
                except ValueError as ex:errors.append((col,str(ex)));break
                sector=self.cells[current]['sector']
                if q['linedef']!=65535:
                    sid=q['linedef'];a,b,_fl,_sp,_tag,right,left=e.lines[sid];near_side=right if q['side']==0 else left
                    far_side=left if q['side']==0 else right
                    near=e.sides[near_side][-1];far=255 if far_side==65535 else e.sides[far_side][-1]
                    if q['side']:a,b=b,a
                    # Use original full linedef endpoints, never rounded SEGS.
                    ax,ay=e.vertices[a];bx,by=e.vertices[b];dx,dy=bx-ax,ay-by;g=math.gcd(dx,dy);nx,ny=dy//g,-dx//g
                    ax-=x;ay=y-ay;plane=nx*ax+ny*ay;along=nx*cs+ny*sn;across=ny*cs-nx*sn;den=along*80+across*(8*col-76)
                    if plane<=0 or den<=0:errors.append(('physical-plane',col,sid,plane,den));break
                    d=max(1,plane*20480//den);stats['surface_hits']+=1;physical.append(sid)
                    nc,nf=band(near,d,1),band(near,d,0)
                    opaque=(far==255 or heights[far][1]<=heights[far][0]or heights[far][1]<=heights[near][0]or heights[far][0]>=heights[near][1])
                    sky=(not opaque and e.sectors[near][3].rstrip(bytes(1))==b'F_SKY1'and e.sectors[far][3].rstrip(bytes(1))==b'F_SKY1')
                    if sky:nc=band(far,d,1)
                    solid(col,top,min(bottom,nc),0);floor(col,max(top,nf),bottom,near)
                    if opaque:
                        axis=int(abs(dy)>abs(dx));solid(col,max(top,nc),min(bottom,nf),5-axis-(d>=288));top=bottom
                    else:
                        fc=nc if sky else band(far,d,1);ff=band(far,d,0);upper=e.sides[near_side][2].rstrip(b'\0')not in(b'',b'-')
                        if not sky and upper and fc>nc:solid(col,max(top,nc),min(bottom,nf,fc),7)
                        if ff<nf:solid(col,max(top,nc,ff),min(bottom,nf),6)
                        top=max(top,nc,fc if upper else nc);bottom=min(bottom,nf,ff)
                    if top>=bottom:depths[col]=d;break
                    if neighbor==65535 or self.cells[neighbor]['sector']!=far:errors.append(('open-portal-no-neighbor',col,sid,neighbor,far));break
                elif neighbor==65535 or self.cells[neighbor]['sector']!=sector:errors.append(('partition-no-neighbor',col,current,neighbor));break
                current=neighbor;previous=t
            tops[col],bottoms[col]=top,bottom
        stats['unique_cells']=len(set(c for row in visited for c in row));stats['unique_physical_lines']=len(set(physical));stats['maximum_ray_cells']=max(map(len,visited))
        result=dict(canvas=canvas.tolist(),depth=depths,top=tops,bottom=bottoms,closed=sum(t>=b for t,b in zip(tops,bottoms)),stats=dict(stats),errors=errors,eye=eye)
        if pc and not errors:
            self.qoracle.cs=cs/256;self.qoracle.sn=-sn/256
            physical_boundary=any(between(e.vertices[a],e.vertices[b],p)for a,b,*_ in e.lines)
            if physical_boundary:
                # Independent one-sided-limit ownership from original WAD
                # winding, not the compiled mesh or its seed results.
                self.qoracle.owner_override=[self.qoracle.sector_at(F(x)+F(rx,1<<192),F(y)+F(ry,1<<192))for rx,ry in rays]
            else:self.qoracle.owner_override=[self.qoracle.sector_at(x,y)]*20
            if self.qoracle.owner_override!=[self.cells[s]['sector']for s in seeds]:result['seed_oracle_disagreement']=dict(mesh=[self.cells[s]['sector']for s in seeds],original=self.qoracle.owner_override)
            try:ref,core,*_=self.qoracle.reference(x,y,yaw,eye,heights)
            except ValueError as ex:result['pc_error']=str(ex);return result
            mismatch=[(c,b,int(canvas[c,b]),int(ref[c,b]))for c in range(20)for b in range(28)if core[c,b]and canvas[c,b]!=ref[c,b]]
            result['original_three_probe_core_mismatches']=len(mismatch)
            # A three-probe core can miss a narrow intervening portal whose
            # two outside probes return to the same sector. Exclude every
            # analytic floor/ceiling transition neighborhood, even hidden ones,
            # and the native integer-depth uncertainty interval explicitly.
            for col in range(20):
                ray=self.qoracle.ray(x,y,yaw,col,heights)
                start=ray['owner']
                if not heights[start][0]<eye<heights[start][1]:core[col,:]=False
                boundaries=[]
                for hit in ray['hits']:
                    for sec in (hit['near'],hit['far']):
                        if sec==255:continue
                        for z in heights[sec]:
                            a=56+(eye-z)*(320/3)/hit['t'];b=56+(eye-z)*(320/3)/max(1,int(hit['t']))
                            boundaries.append((min(a,b)-2.25,max(a,b)+2.25))
                for band in range(28):
                    if any(lo<=4*band+2<=hi for lo,hi in boundaries):core[col,band]=False
            mismatch=[(c,b,int(canvas[c,b]),int(ref[c,b]))for c in range(20)for b in range(28)if core[c,b]and canvas[c,b]!=ref[c,b]]
            result.update(pc_core_bands=int(core.sum()),pc_core_mismatches=len(mismatch),pc_examples=mismatch[:12],oracle_camera='original WAD analytic rays with the actual Q256 native basis; conservative analytic transition neighborhoods')
            if not physical_boundary:
                real_ref,real_core,*_=self.oracle.reference(x,y,yaw,eye,heights)
                result['real_pc_angle_core_mismatches']=sum(bool(real_core[c,b]and canvas[c,b]!=real_ref[c,b])for c in range(20)for b in range(28))
        return result

def fixtures(e,cells):
    rows=[]
    for name,x,y,yaw,opened in CASES:
        for turn in(0,16,64,128):
            for label,changes in [('authored',None),('open',[(4,e.sectors[4][0],88)]),('partial',[(4,e.sectors[4][0],32)]),('raised',[(4,40,88)])]:
                rows.append(dict(name=name+'-'+label,pose=[x,y,(yaw+turn)&255],opened=opened,changes=changes))
    for rid,c in enumerate(cells):
        p=c['poly'];x=round(sum(a for a,b in p)/len(p));y=round(sum(b for a,b in p)/len(p))
        for yaw in range(0,256,32):rows.append(dict(name='cell%d'%rid,pose=[x,y,yaw],opened=(),changes=None))
    boundary=json.loads((ROOT/'build/optimization-lab/round2/retained-v52/boundary-v52.json').read_text())
    for row in boundary['records']:rows.append(dict(name='boundary-line%d'%row['line'],pose=row['pose'],opened=(),changes=None,eye_override=row['eye']))
    return rows
def main():
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int);p.add_argument('--no-pc',action='store_true');a=p.parse_args();out=OUT/'replay';out.mkdir(parents=True,exist_ok=True)
    mesh=OUT/'linedef-mesh';cells=json.loads((mesh/'cells.json').read_text());edges=json.loads((mesh/'edges.json').read_text());e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));r=PortalRenderer(e,cells,edges);rows=fixtures(e,cells)
    if a.limit:rows=rows[:a.limit]
    results=[];start=time.monotonic();totals=Counter()
    for i,row in enumerate(rows):
        got=r.run(*row['pose'],row['opened'],row['changes'],not a.no_pc,row.get('eye_override'));results.append(dict(row,result=got))
        totals['cases']+=1;totals['seed_failures']+=int('error'in got);totals['traversal_failures']+=int(bool(got.get('errors')));totals['not_closed']+=int(got.get('closed',0)!=20);totals['pc_error_cases']+=int('pc_error'in got);totals['pc_core_mismatching_cases']+=int(got.get('pc_core_mismatches',0)>0);totals['pc_core_mismatches']+=got.get('pc_core_mismatches',0);totals['pc_core_bands']+=got.get('pc_core_bands',0)
        totals['seed_oracle_disagreements']+=int('seed_oracle_disagreement'in got)
        if(i+1)%100==0:print(json.dumps(dict(done=i+1,total=len(rows),totals=dict(totals))),flush=True)
    summary=dict(kind=__doc__,seconds=time.monotonic()-start,totals=dict(totals),first_failures=[x for x in results if 'error'in x['result']or x['result'].get('errors')or x['result'].get('pc_core_mismatches')][:5],fixture_work=[dict(name=x['name'],pose=x['pose'],stats=x['result'].get('stats'),closed=x['result'].get('closed'))for x in results[:144:16]])
    (out/'records.json').write_text(json.dumps(results,separators=(',',':'))+'\n');(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
