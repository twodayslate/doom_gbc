"""Offline source-BSP visibility experiments; production is never modified.

Subtree sector masks are exact metadata. Region PVS conservatively excludes
back-facing segments or segments completely behind one immutable finite
one-sided source wall for EVERY point of the convex BSP camera region.
This is a restricted certified PVS, not Dread's full portal-beam compiler.
"""
from __future__ import annotations
import argparse, hashlib, json, struct, sys, time
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
import source_bsp_v49 as source_bsp


def sha(raw):return hashlib.sha256(raw).hexdigest()
def bit_count(value):return bin(value).count('1')
def cross(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
def dot_plane(node,p):
    x,y,dx,dy=node[:4]
    return dx*(p[1]-y)-dy*(p[0]-x)
def clip(poly,node,side):
    if not poly:return []
    out=[];old=poly[-1];od=dot_plane(node,old)*(1 if side else -1)
    for point in poly:
        d=dot_plane(node,point)*(1 if side else -1)
        if (od<0)!=(d<0):
            t=od/(od-d)
            out.append((old[0]+t*(point[0]-old[0]),old[1]+t*(point[1]-old[1])))
        if d>=0:out.append(point)
        old,od=point,d
    clean=[]
    for point in out:
        if not clean or point!=clean[-1]:clean.append(point)
    if len(clean)>1 and clean[-1]==clean[0]:clean.pop()
    return clean

def homogeneous(point):
    x,y=point;den=x.denominator*y.denominator
    return (x.numerator*y.denominator,y.numerator*x.denominator,den)
def orient_h(a,b,p):
    # a,b are integer endpoints, p is a rational point in homogeneous form.
    x,y,d=p;return (b[0]-a[0])*(y-a[1]*d)-(b[1]-a[1])*(x-a[0]*d)
def connection_side(p,target,end):
    # Orientation of p->target against end, multiplied by p.denominator.
    x,y,d=p;tx,ty=target;ex,ey=end
    return d*(tx*ey-ty*ex)+x*(ty-ey)+y*(ex-tx)

def records(chunks,key):return source_bsp.unpack(chunks,key)

class Experiment:
    def __init__(self,wad):
        self.wad_sha,maps=source_bsp.read_maps(wad);self.map=maps['E1M1']
        self.vertices=records(self.map,'VERTEXES');self.nodes=records(self.map,'NODES')
        self.leaves=records(self.map,'SSECTORS');self.source_segs=records(self.map,'SEGS')
        self.sides=records(self.map,'SIDEDEFS');self.lines=records(self.map,'LINEDEFS')
        self.sectors=records(self.map,'SECTORS')
        self.blob,self.analysis=source_bsp.compile_map(self.map,'E1M1')
        nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',self.blob)
        self.compiled_leaves=list(struct.iter_unpack('<HBB',self.blob[lo:so]))
        self.segs=list(struct.iter_unpack('<2H4B',self.blob[so:]))
        self.sector_bits=[];self.segment_bits=[]
        @lru_cache(None)
        def descendants(child):
            if child&32768:
                first,count,sector=self.compiled_leaves[child&32767]
                return 1<<sector,((1<<count)-1)<<first
            a,b=self.nodes[child][-2:];sa,ea=descendants(a);sb,eb=descendants(b)
            return sa|sb,ea|eb
        for i in range(nn):
            sectors,segs=descendants(i);self.sector_bits.append(sectors);self.segment_bits.append(segs)
        self.polygons=self.camera_regions()
        self.hpolys=[[homogeneous(p)for p in poly]for poly in self.polygons]
        self.occluders=[(i,self.vertices[a],self.vertices[b])for i,(a,b,n,f,flags,axis)in enumerate(self.segs)if flags&1]

    def camera_regions(self):
        # Closed BSP partition regions are clipped only by the entire map box,
        # not by sampled camera locations or a sector's approximate convex hull.
        xs=[p[0]for p in self.vertices];ys=[p[1]for p in self.vertices]
        box=[(Fraction(min(xs)),Fraction(min(ys))),(Fraction(max(xs)),Fraction(min(ys))),
             (Fraction(max(xs)),Fraction(max(ys))),(Fraction(min(xs)),Fraction(max(ys)))]
        result=[None]*len(self.leaves)
        def visit(child,poly):
            if child&32768:result[child&32767]=poly;return
            for side in range(2):visit(self.nodes[child][-2+side],clip(poly,self.nodes[child],side))
        visit(len(self.nodes)-1,box)
        assert all(poly is not None and len(poly)>=3 for poly in result)
        return result

    def mask_payload(self,base_offset=None):
        # u16 directory entries are absolute offsets within the source bank.
        # Packet high nibble=len-1, low nibble=first sector-byte index.
        base=len(self.blob) if base_offset is None else base_offset;pool_base=base+2*len(self.nodes);pool=bytearray();directory=[];seen={}
        for mask in self.sector_bits:
            if mask not in seen:
                low=((mask&-mask).bit_length()-1)//8;high=(mask.bit_length()-1)//8
                raw=mask.to_bytes(11,'little')[low:high+1]
                seen[mask]=pool_base+len(pool);pool.append((len(raw)-1)<<4|low);pool.extend(raw)
            directory.append(seen[mask])
        payload=b''.join(struct.pack('<H',p)for p in directory)+pool
        assert len(payload)==1004 and base+len(payload)<=16384
        # Decode every compiled record and compare to source descendant owners.
        bank=bytes(base)+payload
        for i,expected in enumerate(self.sector_bits):
            pos=struct.unpack_from('<H',bank,base+2*i)[0];head=bank[pos];first=head&15;n=(head>>4)+1
            assert first+n<=11 and pos+12<=16384
            actual=int.from_bytes(bank[pos+1:pos+1+n],'little')<<(8*first)
            assert actual==expected
        return payload,{'directory_offset':base,'directory_bytes':2*len(self.nodes),'pool_offset':pool_base,
                        'pool_bytes':len(pool),'unique_masks':len(seen),'payload_bytes':len(payload),
                        'end_offset':base+len(payload),'bank_spare_bytes':16384-base-len(payload),
                        'packet':'u8((length-1)<<4|first_sector_byte), followed by length mask bytes',
                        'source_blob_sha256':sha(self.blob),'payload_sha256':sha(payload)}

    def prove_masks(self):
        # Independently collect original WAD leaf owners from original source
        # seg/sidedef records, not the compiled masks or compiler's tree helper.
        owners=[self.sides[self.lines[self.source_segs[first][3]][5+self.source_segs[first][4]]][-1]
                for count,first in self.leaves]
        checked=0
        for node,mask in enumerate(self.sector_bits):
            todo=[node];expected=set()
            while todo:
                child=todo.pop()
                if child&32768:expected.add(owners[child&32767])
                else:todo.extend(self.nodes[child][-2:])
            assert {i for i in range(85)if mask>>i&1}==expected;checked+=1
            # For any active subset, intersection is zero iff no subtree leaf
            # owner is active. Basis states plus broad deterministic mixtures.
            for active in [0,(1<<85)-1,*[1<<i for i in range(85)],
                           *[((1<<85)-1)//j for j in range(3,128,2)]]:
                assert bool(mask&active)==any(active>>i&1 for i in expected)
        return {'independent_original_nodes':checked,'basis_and_mixture_queries':checked*(87+63),
                'proof':'Subtree contains only these original near-sector owners. With no active owner, no descendant can change any ray or activate another owner. Applies at the time a subtree is entered; doors/heights do not change source owners.'}

    def compile_pvs(self):
        rows=[];certs=[];tests=0;started=time.monotonic()
        for region,hpoly in enumerate(self.hpolys):
            # A wall can occlude the entire region only with every camera on
            # its directed front side. Boundary/tie cases stay visible.
            occluders=[(oid,a,b)for oid,a,b in self.occluders if all(orient_h(a,b,p)<0 for p in hpoly)]
            bits=0;row_certs={}
            for sid,(a_id,b_id,near,far,flags,axis)in enumerate(self.segs):
                a,b=self.vertices[a_id],self.vertices[b_id]
                if all(orient_h(a,b,p)>0 for p in hpoly):
                    row_certs[sid]=['backface'];continue
                blocked=None
                for oid,oa,ob in occluders:
                    tests+=1
                    if cross(oa,ob,a)<=0 or cross(oa,ob,b)<=0:continue
                    # All extreme camera->target links cross this same finite
                    # wall. Fractional-linear intersection extrema occur at
                    # polygon/segment vertices because signs never change.
                    if all(connection_side(p,t,oa)*connection_side(p,t,ob)<0
                           for p in hpoly for t in (a,b)):
                        blocked=oid;break
                if blocked is None:bits|=1<<sid
                else:row_certs[sid]=['opaque',blocked]
            rows.append(bits);certs.append(row_certs)
        return rows,certs,{'seconds':time.monotonic()-started,'finite_wall_tests':tests,
                         'regions':len(rows),'row_bytes':(len(self.segs)+7)//8,
                         'raw_bitset_bytes':len(rows)*((len(self.segs)+7)//8),
                         'visible_segments':dict(min=min(map(bit_count,rows)),max=max(map(bit_count,rows)),
                                                 mean=sum(map(bit_count,rows))/len(rows)),
                         'excluded_pairs':sum(len(r)for r in certs),
                         'exclusion_reasons':dict(Counter(v[0]for row in certs for v in row.values())),
                         'scope':'Whole exact convex BSP camera partition clipped by full authored map bounds; all two-sided lines treated open at every height. Single immutable finite one-sided-wall certificates, not sampled-view visibility or a complete portal beam compiler.'}

    def verify_pvs(self,rows,certificates):
        # Deliberately use Fraction geometry here, not integer-homogeneous
        # compiler predicates. Verify each exclusion from original records.
        checked=links=0
        for rid,row in enumerate(certificates):
            assert {sid for sid in range(len(self.segs)) if not rows[rid]>>sid&1}==set(row)
            poly=self.polygons[rid]
            for sid,why in row.items():
                a_id,b_id,*_=self.segs[sid];a,b=self.vertices[a_id],self.vertices[b_id]
                if why[0]=='backface':assert all(cross(a,b,p)>0 for p in poly)
                else:
                    oid=why[1];oa,ob,*tail=self.segs[oid];assert tail[2]&1
                    # Authenticate immutable status against original linedef
                    # sidedef slots, not merely the generated flags byte.
                    original_id=self.analysis['source_seg_provenance'][oid]['source_seg']
                    original=self.source_segs[original_id]
                    line=self.lines[original[3]];direction=original[4]
                    assert (oa,ob)==original[:2]
                    assert line[6 if direction==0 else 5]==65535
                    oa,ob=self.vertices[oa],self.vertices[ob]
                    assert all(cross(oa,ob,p)<0 for p in poly)
                    assert cross(oa,ob,a)>0 and cross(oa,ob,b)>0
                    for camera in poly:
                        for target in (a,b):
                            ca,cb=cross(oa,ob,camera),cross(oa,ob,target)
                            f=ca/(ca-cb)
                            ix=camera[0]+f*(target[0]-camera[0]);iy=camera[1]+f*(target[1]-camera[1])
                            assert cross(oa,ob,(ix,iy))==0
                            assert (ix,iy)!=oa and (ix,iy)!=ob
                            assert min(oa[0],ob[0])<=ix<=max(oa[0],ob[0])
                            assert min(oa[1],ob[1])<=iy<=max(oa[1],ob[1]);links+=1
                assert not rows[rid]>>sid&1;checked+=1
        return {'verified_exclusions':checked,'independent_fraction_segment_intersections':links,
                'door_safety':'No two-sided/door/lift/height boundary is an occluder; all possible openings remain candidates. Moving heights cannot invalidate a one-sided XY obstruction certificate.'}

    def write(self,out,do_pvs=True):
        out.mkdir(parents=True,exist_ok=True);payload,layout=self.mask_payload()
        (out/'subtree-masks.bin').write_bytes(payload);(out/'source-with-masks.bin').write_bytes(self.blob+payload)
        header=f'''/* Experimental metadata; source blob SHA256 {sha(self.blob)}. */\n#define LAB_SOURCE_MASK_DIRECTORY {layout['directory_offset']}u\n#define LAB_SOURCE_MASK_POOL {layout['pool_offset']}u\n#define LAB_SOURCE_MASK_BYTES {len(payload)}u\n''';(out/'subtree-masks.h').write_text(header)
        report={'wad_sha256':self.wad_sha,'source_counts':self.analysis['counts'],'masks':layout,
                'mask_proof':self.prove_masks(),'production_changed':False}
        if do_pvs:
            rows,certs,summary=self.compile_pvs();proof=self.verify_pvs(rows,certs)
            (out/'region-pvs.bin').write_bytes(b''.join(v.to_bytes(92,'little')for v in rows))
            (out/'region-pvs-certificates.json').write_text(json.dumps(certs,separators=(',',':'))+'\n')
            (out/'camera-regions.json').write_text(json.dumps([[[str(x),str(y)]for x,y in poly]for poly in self.polygons])+'\n')
            report['pvs']=summary;report['pvs_proof']=proof
        (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--wad',type=Path,required=True);p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/visibility');p.add_argument('--masks-only',action='store_true');a=p.parse_args();print(json.dumps(Experiment(a.wad).write(a.out,not a.masks_only),indent=2))
if __name__=='__main__':main()
