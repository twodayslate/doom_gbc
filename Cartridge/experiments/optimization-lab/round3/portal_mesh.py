"""Exact original-linedef sector triangulation and convex merge experiment.

No original BSP split endpoint is treated as a watertight portal. Triangles
must pass independent original boundary, area and pairwise-overlap checks.
All generated mesh vertices are original integer WAD vertices.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import defaultdict,Counter
import json,math,sys,time
from portal_compile import Experiment,ROOT,OUT,linekey,parameter,point
from visibility import cross,clip
from regions_compile import area

def inside_triangle(p,a,b,c,strict=False):
    v=(cross(a,b,p),cross(b,c,p),cross(c,a,p))
    return all(x>0 for x in v)if strict else all(x>=0 for x in v)
def between(a,b,p):return cross(a,b,p)==0 and min(a[0],b[0])<=p[0]<=max(a[0],b[0])and min(a[1],b[1])<=p[1]<=max(a[1],b[1])
def proper(a,b,c,d):return cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
def winding(p,loop):
    x,y=p;inside=False
    for a,b in zip(loop,loop[1:]+loop[:1]):
        if(a[1]>y)!=(b[1]>y)and x<F(b[0]-a[0],b[1]-a[1])*(y-a[1])+a[0]:inside=not inside
    return inside
def sector_loops(e):
    bysector=defaultdict(list)
    for lid,(a,b,_flags,_special,_tag,right,left)in enumerate(e.lines):
        near=e.sides[right][-1];far=255 if left==65535 else e.sides[left][-1]
        if near==far:continue
        bysector[near].append((e.vertices[a],e.vertices[b],lid,0))
        if far!=255:bysector[far].append((e.vertices[b],e.vertices[a],lid,1))
    loops={};source={}
    for sec,edges in bysector.items():
        outgoing=defaultdict(list)
        for i,(a,b,*_)in enumerate(edges):outgoing[a].append(i)
        used=set();found=[]
        for start in range(len(edges)):
            if start in used:continue
            path=[];cur=start
            while cur not in used:
                used.add(cur);a,b,*_=edges[cur];path.append(a)
                choices=outgoing[b]
                if len(choices)==1:cur=choices[0]
                else:
                    back=math.atan2(a[1]-b[1],a[0]-b[0])
                    cur=min(choices,key=lambda k:(math.atan2(edges[k][1][1]-b[1],edges[k][1][0]-b[0])-back)%(2*math.pi))
            assert cur==start,(sec,start,cur,path)
            assert len(path)>=3 and area(path)!=0,(sec,path)
            found.append(path)
        assert len(used)==len(edges)
        loops[sec]=found;source[sec]=edges
    return loops,source
def visible(a,b,loops):
    if a==b:return False
    for loop in loops:
        for c,d in zip(loop,loop[1:]+loop[:1]):
            if proper(a,b,c,d):return False
            # A nonincident vertex may not lie in the open bridge.
            if c!=a and c!=b and between(a,b,c):return False
    mid=(F(a[0]+b[0],2),F(a[1]+b[1],2))
    return sum(winding(mid,l)for l in loops)%2==1
def bridge_holes(outer,holes):
    # Ear clipping uses CCW outer/CW holes. Keep duplicated bridge vertices;
    # they encode two sides of a zero-width cut, not an extra physical wall.
    outer=list(reversed(outer))if area(outer)<0 else list(outer)
    all_loops=[outer]+holes
    for hole in sorted(holes,key=lambda h:max(x for x,y in h),reverse=True):
        hole=list(reversed(hole))if area(hole)>0 else list(hole)
        k=max(range(len(hole)),key=lambda i:(hole[i][0],-hole[i][1]));h=hole[k]
        choices=[i for i,v in enumerate(outer)if visible(h,v,all_loops)]
        assert choices,('no bridge',h)
        i=min(choices,key=lambda j:(outer[j][0]-h[0])**2+(outer[j][1]-h[1])**2)
        outer=outer[:i+1]+hole[k:]+hole[:k+1]+[outer[i]]+outer[i+1:]
    return outer
def ears(poly):
    p=list(poly);result=[];guard=0
    while len(p)>3:
        found=False
        for i,b in enumerate(p):
            a,c=p[i-1],p[(i+1)%len(p)]
            turn=cross(a,b,c)
            if turn==0 and a!=c:
                del p[i];found=True;break
            if turn<=0:continue
            if any(q not in(a,b,c)and inside_triangle(q,a,b,c)for q in p):continue
            # Diagonals must not cross a nonincident boundary, including a
            # bridge whose duplicated endpoints occur elsewhere in the list.
            if any(proper(a,c,u,v)for u,v in zip(p,p[1:]+p[:1])if u not in(a,c)and v not in(a,c)):continue
            result.append([a,b,c]);del p[i];found=True;break
        guard+=1
        if not found:raise ValueError(('ear stall',len(p),p))
        assert guard<10000
    if cross(*p)>0:result.append(p)
    return result
def triangulate(e):
    loops,source=sector_loops(e);triangles=[];stats=Counter();errors=[]
    for sec,parts in loops.items():
        outers=[p for p in parts if area(p)<0];holes=[p for p in parts if area(p)>0]
        stats['outer_loops']+=len(outers);stats['hole_loops']+=len(holes)
        for outer in outers:
            owned=[h for h in holes if winding(h[0],outer)]
            try:tris=ears(bridge_holes(outer,owned))
            except Exception as ex:errors.append(dict(sector=sec,error=str(ex)));continue
            for t in tris:triangles.append(dict(sector=sec,poly=t))
    return loops,source,triangles,dict(stats),errors
def merged_poly(a,b):
    shared=[(i,j)for i,(x,y)in enumerate(zip(a,a[1:]+a[:1]))for j,(v,u)in enumerate(zip(b,b[1:]+b[:1]))if x==u and y==v]
    if len(shared)!=1:return None
    i,j=shared[0];p=a[i+1:]+a[:i+1];q=b[j+1:]+b[:j+1];out=p+q[1:-1]
    # Remove collinear join points only after the polygon is proven convex.
    if not all(cross(out[k-1],out[k],out[(k+1)%len(out)])>=0 for k in range(len(out))):return None
    if area(out)<=0:return None
    return out
def merge(triangles):
    cells=[dict(t)for t in triangles];changed=True
    while changed:
        changed=False;edges={}
        for i,t in enumerate(cells):
            p=t['poly']
            for a,b in zip(p,p[1:]+p[:1]):
                if(t['sector'],b,a)in edges:
                    j=edges[t['sector'],b,a]
                    got=merged_poly(cells[j]['poly'],p)
                    if got is not None:
                        cells[j]=dict(sector=t['sector'],poly=got);del cells[i];changed=True;break
                edges[t['sector'],a,b]=i
            if changed:break
    return cells
def certificate(e,loops,source,cells):
    issues=[];counts=Counter()
    for sec,parts in loops.items():
        owned=[c['poly']for c in cells if c['sector']==sec]
        expected=-sum(area(p)for p in parts);actual=sum(area(p)for p in owned)
        if expected!=actual:issues.append(dict(kind='area',sector=sec,expected=str(expected),actual=str(actual)))
        counts['sector_area_equalities']+=1
        for p in owned:
            if area(p)<=0 or any(cross(p[k-1],p[k],p[(k+1)%len(p)])<0 for k in range(len(p))):issues.append(dict(kind='nonconvex',sector=sec,poly=p))
            mid=(F(sum(x for x,y in p),len(p)),F(sum(y for x,y in p),len(p)))
            if sum(winding(mid,q)for q in parts)%2!=1:issues.append(dict(kind='outside',sector=sec,poly=p))
            for a,b in zip(p,p[1:]+p[:1]):
                for c,d,*_ in source[sec]:
                    if proper(a,b,c,d):issues.append(dict(kind='crosses-boundary',sector=sec,edge=[a,b],boundary=[c,d]))
                    counts['boundary_crossing_tests']+=1
            # Also reject a whole hole or a boundary passing only through
            # convex-cell vertices: proper edge intersections alone miss it.
            for c,d,*_ in source[sec]:
                low,high=F(0),F(1)
                for a,b in zip(p,p[1:]+p[:1]):
                    old=cross(a,b,c);delta=cross(a,b,d)-old
                    if not delta:
                        if old<0:high=F(-1);break
                    elif delta>0:low=max(low,F(-old,delta))
                    else:high=min(high,F(-old,delta))
                if low<high:
                    t=(low+high)/2;q=(c[0]+t*(d[0]-c[0]),c[1]+t*(d[1]-c[1]))
                    if all(cross(a,b,q)>0 for a,b in zip(p,p[1:]+p[:1])):issues.append(dict(kind='boundary-in-cell-interior',sector=sec,poly=p,boundary=[c,d]))
                counts['exact_boundary_segment_clips']+=1
        for i,p in enumerate(owned):
            for q in owned[i+1:]:
                clipped=[(F(x),F(y))for x,y in p]
                for a,b in zip(q,q[1:]+q[:1]):clipped=clip(clipped,(*a,b[0]-a[0],b[1]-a[1]),1)
                if len(clipped)>=3 and area(clipped)>0:issues.append(dict(kind='overlap',sector=sec,a=p,b=q))
                counts['exact_overlap_tests']+=1
    for i,c in enumerate(cells):
        p=c['poly']
        for d in cells[i+1:]:
            if c['sector']==d['sector']:continue
            q=d['poly'];clipped=[(F(x),F(y))for x,y in p]
            for a,b in zip(q,q[1:]+q[:1]):clipped=clip(clipped,(*a,b[0]-a[0],b[1]-a[1]),1)
            if len(clipped)>=3 and area(clipped)>0:issues.append(dict(kind='cross-sector-overlap',a_sector=c['sector'],b_sector=d['sector'],a=p,b=q))
            counts['cross_sector_exact_overlap_tests']+=1
    return dict(counts),issues
def adjacency(e,cells):
    groups=defaultdict(list);sources=defaultdict(list)
    for lid,c in enumerate(cells):
        p=c['poly']
        for a,b in zip(p,p[1:]+p[:1]):
            key=linekey(a,b);aa,bb=parameter(a,key),parameter(b,key)
            groups[key].append((lid,min(aa,bb),max(aa,bb),int(aa>bb)))
    for linedef,(a,b,flags,special,tag,right,left)in enumerate(e.lines):
        near=e.sides[right][-1];far=255 if left==65535 else e.sides[left][-1]
        if near==far:continue
        a,b=e.vertices[a],e.vertices[b];key=linekey(a,b);aa,bb=parameter(a,key),parameter(b,key)
        sources[key].append((linedef,min(aa,bb),max(aa,bb),near,far))
    edges=[[]for _ in cells];issues=[]
    for key,items in groups.items():
        breaks=sorted(set(t for _l,a,b,_d in items for t in(a,b))|set(t for _l,a,b,_n,_f in sources[key]for t in(a,b)))
        for lo,hi in zip(breaks,breaks[1:]):
            owners=[q for q in items if q[1]<=lo and q[2]>=hi]
            if not owners:continue
            if len(owners)>2:issues.append(dict(kind='overlap-edge',owners=owners));continue
            a,b=point(lo,key),point(hi,key)
            assert all(v.denominator==1 for p in(a,b)for v in p),(a,b)
            a,b=tuple(map(int,a)),tuple(map(int,b))
            physical=[s for s,aa,bb,_n,_f in sources[key]if aa<=lo and bb>=hi]
            for lid,_a,_b,rev in owners:
                neighbor=next((r for r,*_ in owners if r!=lid),65535)
                sid=physical[0]if len(physical)==1 else 65535
                if rev:aa,bb=b,a
                else:aa,bb=a,b
                if sid!=65535:
                    line=e.lines[sid];right,left=line[-2:];near=e.sides[right][-1];far=255 if left==65535 else e.sides[left][-1]
                    # Polygon edges are CCW, source near-sector faces CW.
                    side=0 if cells[lid]['sector']==near else 1
                    expected=far if side==0 else near
                    actual=255 if neighbor==65535 else cells[neighbor]['sector']
                    if actual!=expected:issues.append(dict(kind='neighbor-sector',cell=lid,neighbor=neighbor,line=sid,expected=expected,actual=actual))
                else:
                    side=255
                    if neighbor==65535 or cells[lid]['sector']!=cells[neighbor]['sector']:issues.append(dict(kind='unmapped-edge',cell=lid,neighbor=neighbor,edge=[aa,bb]))
                edges[lid].append(dict(a=aa,b=bb,neighbor=neighbor,linedef=sid,side=side))
    return edges,issues
def main():
    start=time.monotonic();e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));loops,source,tris,stats,errors=triangulate(e);cells=merge(tris);proof,issues=certificate(e,loops,source,cells);edges,edgeissues=adjacency(e,cells)
    out=OUT/'linedef-mesh';out.mkdir(parents=True,exist_ok=True)
    points=set(p for c in cells for p in c['poly']);sourcepoints=set(e.vertices)
    summary=dict(kind=__doc__,wad_sha256=e.wad_sha,seconds=time.monotonic()-start,loops=stats,triangles=len(tris),convex_cells=len(cells),maximum_vertices=max(len(c['poly'])for c in cells),vertices=len(points),nonoriginal_vertices=len(points-sourcepoints),directed_edges=sum(map(len,edges)),physical_directed_edges=sum(x['linedef']!=65535 for q in edges for x in q),triangulation_failures=len(errors),geometry_failures=len(issues),adjacency_failures=len(edgeissues),certificate=proof,capacity_estimate=dict(directory_4B=4*len(cells),edge_endpoints_neighbor_linedef_side_9B=9*sum(map(len,edges))))
    for name,v in [('cells',cells),('edges',edges),('triangulation-failures',errors),('geometry-failures',issues),('adjacency-failures',edgeissues),('summary',summary)]:
        (out/(name+'.json')).write_text(json.dumps(v,indent=2)+'\n')
    print(json.dumps(summary,indent=2));assert not(errors or issues or edgeissues),(errors[:2],issues[:2],edgeissues[:2])
if __name__=='__main__':main()
