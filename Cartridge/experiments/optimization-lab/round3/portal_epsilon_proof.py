"""Bound symbolic positive-screen half-open ray perturbation exactly.

For integer native cameras inside the authored XY box, every relevant
orientation/order predicate is N0+epsilon*N1 with integer coefficients.
Nonzero N0 has magnitude>=1. The selected denominator exceeds all bounded
|N1|, preserving every strict sign while resolving only exact ties.
"""
from pathlib import Path
import json
from portal_compile import Experiment,OUT
e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'))
mesh=OUT/'linedef-mesh';cells=json.loads((mesh/'cells.json').read_text())
points=[tuple(p)for c in cells for p in c['poly']];xs,ys=zip(*e.vertices);box=[(min(xs),min(ys)),(min(xs),max(ys)),(max(xs),min(ys)),(max(xs),max(ys))]
dist=den1=endpoint=0
for c in cells:
    p=c['poly']
    for a,b in zip(p,p[1:]+p[:1]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        dist=max(dist,*(abs(dx*(y-a[1])-dy*(x-a[0]))for x,y in box))
        den1=max(den1,256*(abs(dx)+abs(dy)))
for x,y in box:
    for a,b in points:endpoint=max(endpoint,256*(abs(x-a)+abs(y-b)))
bound=max(2*dist*den1,den1,endpoint);den=1<<96
assert den>bound and bound>0
report=dict(method=__doc__,camera_box=box,max_integer_edge_camera_determinant=dist,max_screen_derivative_edge_determinant=den1,max_screen_derivative_endpoint_orientation=endpoint,maximum_linear_order_coefficient=2*dist*den1,epsilon_denominator=str(den),minimum_strict_sign_margin=1,all_nonzero_signs_preserved=den>bound,normal_depth_uses_unperturbed_Q256_ray=True,scope='Exact integer camera positions inside authored map bounds; convex mesh vertices are original integer WAD coordinates. Ray intersection cross-order products are linear in the common screen perturbation, not quadratic. Dynamic heights do not enter XY predicates.')
(OUT/'epsilon-proof.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
