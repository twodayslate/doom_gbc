"""Finite exact-vertex/tangent host projection checks, not native proof.

Seeds outside the authored mesh are retained as conservative rejections.
Besides cameras on every mesh vertex, interior integer cameras are placed
one primitive unperturbed column-ray vector before each vertex, forcing the
native half-open endpoint calculation to decide an exact projected tie.
"""
from pathlib import Path
import json,math,time
from portal_projection import hardware_exit
from portal_replay import PortalRenderer,Experiment,OUT

def main():
    mesh=OUT/'linedef-mesh';cells=json.loads((mesh/'cells.json').read_text());edges=json.loads((mesh/'edges.json').read_text());e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));r=PortalRenderer(e,cells,edges)
    # Include collinear atom endpoints, not just merged polygon corners.
    vertices=sorted({tuple(edge[key])for row in edges for edge in row for key in('a','b')});rows=[]
    for v in vertices:
        for yaw in range(0,256,32):rows.append(dict(kind='camera-on-vertex',pose=[*v,yaw],vertex=v))
        for yaw in range(0,256,64):
            cs,sn=r.sin[(yaw+64)&255],r.sin[yaw]
            for col in(0,10):
                rx,ry=80*cs-(8*col-76)*sn,-80*sn-(8*col-76)*cs;g=math.gcd(rx,ry)
                rows.append(dict(kind='exact-projected-vertex',pose=[v[0]-rx//g,v[1]-ry//g,yaw],vertex=v,column=col))
    original=r.exit;state={};failures=[];count=0;start=time.monotonic()
    def checked(p,ray,lid,previous,stats):
        nonlocal count
        t,q,n=original(p,ray,lid,previous,stats);col=state['columns'][ray];candidates=[edge for edge in edges[lid]if hardware_exit(p,state['cs'],state['sn'],col,edge)];count+=1
        if len(candidates)!=1 or candidates[0]!=q:failures.append(dict(fixture=state['row'],column=col,cell=lid,expected=q,candidates=candidates))
        return t,q,n
    r.exit=checked;results=[]
    for row in rows:
        x,y,yaw=row['pose'];cs,sn=r.sin[(yaw+64)&255],r.sin[yaw];den=1<<96
        state.update(row=row,cs=cs,sn=sn,columns={((80*cs-(8*c-76)*sn)*den-sn,(-80*sn-(8*c-76)*cs)*den-cs):c for c in range(20)})
        got=r.run(x,y,yaw,pc=False);results.append(dict(**row,closed=got.get('closed'),error=got.get('error'),traversal_errors=got.get('errors'),stats=got.get('stats')))
    rejected=[q for q in results if q['error']];traversal=[q for q in results if not q['error']and(q['traversal_errors']or q['closed']!=20)]
    report=dict(method=__doc__,seconds=time.monotonic()-start,vertices=len(vertices),cases=len(rows),conservative_seed_rejections=len(rejected),completed=len(rows)-len(rejected)-len(traversal),traversal_failures=len(traversal),exit_checks=count,endpoint_selection_failures=len(failures),vertex_fan_handoffs=sum(q['stats'].get('vertex_fan_handoffs',0)for q in results),exit_vertex_ties=sum(q['stats'].get('exit_vertex_ties',0)for q in results))
    out=OUT/'vertex-proof';out.mkdir(exist_ok=True)
    for n,v in [('report',report),('records',results),('failures',failures)]: (out/(n+'.json')).write_text(json.dumps(v,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
