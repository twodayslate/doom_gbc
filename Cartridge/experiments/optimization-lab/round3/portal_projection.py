"""Check native half-open endpoint spans against exact portal ray exits.

This separates the target traversal's cheap endpoint/plane selection from
the Fraction ray/edge intersection used by the geometry host model.
"""
from pathlib import Path
import argparse,json,math,time
from portal_replay import PortalRenderer,Experiment,OUT,fixtures

def hardware_exit(p,cs,sn,col,edge):
    a,b=edge['b'],edge['a'];ax,ay=a[0]-p[0],p[1]-a[1];bx,by=b[0]-p[0],p[1]-b[1];dx,dy=bx-ax,by-ay
    normal=(dy,-dx);plane=normal[0]*ax+normal[1]*ay
    if plane<=0:return False
    za=ax*cs+ay*sn;zb=bx*cs+by*sn
    if za<=0 and zb<=0:return False
    la=ay*cs-ax*sn;lb=by*cs-bx*sn
    start=min(224,max(-64,80+(la*80+za-1)//za))if za>0 else -64
    end=min(224,max(-64,80+(lb*80+zb-1)//zb))if zb>0 else 224
    return start<=4+8*col<end
def main():
    a=argparse.ArgumentParser();a.add_argument('--limit',type=int);args=a.parse_args();mesh=OUT/'linedef-mesh';cells=json.loads((mesh/'cells.json').read_text());edges=json.loads((mesh/'edges.json').read_text());e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));r=PortalRenderer(e,cells,edges)
    rows=fixtures(e,cells)
    if args.limit:rows=rows[:args.limit]
    original=r.exit;state={};failures=[];count=0;start=time.monotonic()
    def checked(p,ray,lid,previous,stats):
        nonlocal count
        t,q,n=original(p,ray,lid,previous,stats);col=state['columns'][ray];candidates=[edge for edge in edges[lid]if hardware_exit(p,state['cs'],state['sn'],col,edge)];count+=1
        if len(candidates)!=1 or candidates[0]!=q:failures.append(dict(name=state['name'],pose=state['pose'],column=col,cell=lid,expected=q,candidates=candidates))
        return t,q,n
    r.exit=checked
    results=[]
    for row in rows:
        x,y,yaw=row['pose'];cs,sn=r.sin[(yaw+64)&255],r.sin[yaw];den=1<<96
        state.update(name=row['name'],pose=row['pose'],cs=cs,sn=sn,columns={((80*cs-(8*c-76)*sn)*den-sn,(-80*sn-(8*c-76)*cs)*den-cs):c for c in range(20)})
        got=r.run(x,y,yaw,row['opened'],row['changes'],False,row.get('eye_override'));results.append(dict(name=row['name'],pose=row['pose'],closed=got.get('closed'),error=got.get('error'),traversal_errors=got.get('errors')))
    report=dict(method=__doc__,seconds=time.monotonic()-start,cases=len(rows),exact_vs_endpoint_exit_checks=count,failures=len(failures),traversal_failures=sum(bool(row['error']or row['traversal_errors']or row['closed']!=20)for row in results),scope='Expanded finite host fixtures; independent plane/endpoint selection versus Fraction intersections. Exact mesh/topology certificate separately covers entire cells.')
    out=OUT/'projection-proof';out.mkdir(exist_ok=True)
    for name,value in [('report',report),('failures',failures),('records',results)]:
        (out/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
