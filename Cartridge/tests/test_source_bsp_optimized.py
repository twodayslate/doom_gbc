"""Independently check compact BSP records against schema1 and original WAD.

No runtime decoder or compiler normal/plane helper supplies expected values.
Removed node boxes are reconstructed from the original WAD solely to prove
that all retained partition fields/child order expand to the old28B records.
Optional --rom verifies the actual linked Hangar bank, not a generated file.
"""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
import source_bsp
import source_bsp_optimized as optimized

WAD = Path(os.environ["DOOM_WAD"]) if "DOOM_WAD" in os.environ else None
ROM = REPORT = None
METRICS = dict(maps=[], vertices=0, nodes=0, segs=0, linked=False)


def records(chunks, key, fmt):
    return list(struct.iter_unpack(fmt, chunks[key]))


def synthetic():
    side = lambda texture: struct.pack("<hh8s8s8sH", 0,0,b"-",b"-",texture,0)
    return dict(
        VERTEXES=b"".join(struct.pack("<2h", *p) for p in ((0,0),(0,16),(16,0),(16,16))),
        LINEDEFS=struct.pack("<14H",0,1,4,0,0,0,1,2,3,4,0,0,2,3),
        SIDEDEFS=side(b"-")+side(b"-")+side(b"GRATE")+side(b"-"),
        SECTORS=struct.pack("<hh8s8s3h",0,128,b"FLOOR",b"CEIL",160,0,0),
        SEGS=struct.pack("<12H",0,1,0,0,0,0,2,3,0,1,0,0),
        SSECTORS=struct.pack("<4H",1,0,1,1),
        NODES=struct.pack("<12h2H",8,8,0,16,16,0,8,16,16,0,0,8,0x8000,0x8001))


def independent_expected(chunks):
    """Derive serialized geometry directly from classic WAD source records."""
    vertices = records(chunks,"VERTEXES","<2h")
    nodes = records(chunks,"NODES","<12h2H")
    leaves = records(chunks,"SSECTORS","<2H")
    segs = records(chunks,"SEGS","<6H")
    lines = records(chunks,"LINEDEFS","<7H")
    sides = records(chunks,"SIDEDEFS","<hh8s8s8sH")
    ox = (min(p[0] for p in vertices)//16-2)*16
    oy = (max(p[1] for p in vertices)//16+3)*16
    points = [(x-ox,oy-y) for x,y in vertices]
    compiled_nodes=[]
    for x,y,dx,dy,*tail in nodes:
        divisor=math.gcd(dx,dy)
        bounds=[]
        for child in range(2):
            top,bottom,left,right=tail[4*child:4*child+4]
            bounds.extend((left-ox,right-ox,oy-top,oy-bottom))
        compiled_nodes.append((x-ox,oy-y,dx//divisor,-dy//divisor,*bounds,*tail[-2:]))
    compiled_segs,compiled_leaves,provenance=[],[],[]
    for count,first in leaves:
        start=len(compiled_segs)
        owner=sides[lines[segs[first][3]][5+segs[first][4]]][-1]
        for source_id in range(first,first+count):
            a,b,_angle,line_id,direction,_offset=segs[source_id]
            line=lines[line_id]
            front=sides[line[5+direction]]
            back=line[6-direction]
            near,far=front[-1],sides[back][-1] if back!=65535 else 255
            middle=front[4].rstrip(b"\0") not in (b"",b"-")
            if near==far and not middle:
                continue
            flags=(1 if far==255 else 2 if middle else 0)
            if front[2].rstrip(b"\0") not in (b"",b"-"):
                flags|=4
            p,q=vertices[line[0]],vertices[line[1]]
            axis=int(abs(q[1]-p[1])>abs(q[0]-p[0]))
            compiled_segs.append((a,b,near,far,flags,axis))
            provenance.append(dict(source_seg=source_id,linedef=line_id,direction=direction))
        compiled_leaves.append((start,len(compiled_segs)-start,owner))
    normals=[(-1,0),(0,1),(0,-1),(1,0)]
    descriptors=[]
    for a,b,*_ in compiled_segs:
        ax,ay=points[a];bx,by=points[b]
        dx,dy=bx-ax,by-ay
        divisor=math.gcd(dx,dy)
        n=(dy//divisor,-dx//divisor)
        if n not in normals:
            normals.append(n)
        descriptors.append((normals.index(n),n[0]*ax+n[1]*ay))
    return points,compiled_nodes,compiled_leaves,compiled_segs,provenance,normals,descriptors


def check_blob(test, chunks, blob, report, original):
    points,nodes,leaves,segs,provenance,normals,descriptors=independent_expected(chunks)
    vc,nc,lc,sc,vo,no,lo,so=struct.unpack_from("<8H",blob)
    test.assertEqual((vc,nc,lc,sc),(len(points),len(nodes),len(leaves),len(segs)))
    test.assertEqual((vo,no,lo,so),(16,16+4*vc,16+4*vc+12*nc,16+4*vc+12*nc+4*lc))
    normal_offset=so+12*sc
    test.assertEqual(len(blob),normal_offset+4*len(normals))
    test.assertEqual(report["offsets"]["normals"],normal_offset)
    test.assertEqual(report["counts"]["normals"],len(normals))
    test.assertEqual(list(struct.iter_unpack("<2H",blob[vo:no])),points)
    expanded_nodes=bytearray()
    for index,expected in enumerate(nodes):
        node=struct.unpack_from("<4h2H",blob,no+12*index)
        test.assertEqual(node,expected[:4]+expected[-2:])
        # The removed boxes have a source oracle, rather than being read from
        # schema1 output. Reinserting them must exactly recover the old ABI.
        expanded_nodes.extend(struct.pack("<4h10H",*node[:4],*expected[4:12],*node[-2:]))
        test.assertEqual(math.gcd(node[2],node[3]),1)
        for child in node[-2:]:
            test.assertLess(child&0x7fff,lc if child&0x8000 else nc)
    test.assertEqual(list(struct.iter_unpack("<HBB",blob[lo:so])),leaves)
    decoded_normals=list(struct.iter_unpack("<2h",blob[normal_offset:]))
    test.assertEqual(decoded_normals,normals)
    expanded_segs=bytearray()
    for index,expected in enumerate(segs):
        record=blob[so+12*index:so+12*(index+1)]
        test.assertEqual(struct.unpack_from("<2H4B",record),expected)
        normal_id=record[8]
        plane=int.from_bytes(record[9:12],"little",signed=True)
        test.assertEqual((normal_id,plane),descriptors[index])
        test.assertLess(normal_id,len(decoded_normals))
        nx,ny=decoded_normals[normal_id]
        test.assertEqual(math.gcd(nx,ny),1)
        test.assertTrue(-32768<=nx<=32767 and -32768<=ny<=32767)
        test.assertTrue(-(1<<23)<=plane<(1<<23))
        a,b=expected[:2]
        for vertex in (a,b):
            test.assertEqual(nx*points[vertex][0]+ny*points[vertex][1],plane)
        test.assertEqual(nx*(points[b][0]-points[a][0])+ny*(points[b][1]-points[a][1]),0)
        expanded_segs.extend(record[:8])
    ov,on,ol,os,ovo,ono,olo,oso=struct.unpack_from("<8H",original)
    test.assertEqual((ov,on,ol,os),(vc,nc,lc,sc))
    test.assertEqual(blob[vo:no],original[ovo:ono])
    test.assertEqual(bytes(expanded_nodes),original[ono:olo])
    test.assertEqual(blob[lo:so],original[olo:oso])
    test.assertEqual(bytes(expanded_segs),original[oso:])
    test.assertEqual(report["source_seg_provenance"],provenance)
    test.assertEqual(report["schema1_sha256"],hashlib.sha256(original).hexdigest())
    test.assertEqual(report["sha256"],hashlib.sha256(blob).hexdigest())
    test.assertEqual(report["schema"],2)
    return dict(map=report["map"],bytes=len(blob),nodes=nc,segs=sc,normals=len(normals),sha256=report["sha256"])


class SourceBspOptimizedSynthetic(unittest.TestCase):
    def test_preserved_records_and_dictionary(self):
        chunks=synthetic()
        old,old_report=source_bsp.compile_map(chunks,"E1M1")
        blob,report=optimized.compile_optimized_map(chunks,"E1M1")
        check_blob(self,chunks,blob,report,old)
        self.assertEqual(source_bsp.compile_map(chunks,"E1M1"),(old,old_report))
        self.assertEqual(report["counts"]["normals"],4)

    def test_header_preserves_workspace_and_exposes_disk_types(self):
        blob,report=optimized.compile_optimized_map(synthetic(),"E1M1")
        header=optimized.c_header(report)
        for text in ("#define SOURCE_BSP_SCHEMA 2u","#define SOURCE_BSP_NODE_BYTES 12u",
                     "#define SOURCE_BSP_SEG_BYTES 12u","sizeof(SourceBspNode)==28",
                     "sizeof(SourceBspSeg)==8","sizeof(SourceBspHotNode)==12",
                     "sizeof(SourceBspCompiledSeg)==12","sizeof(SourceBspNormal)==4"):
            self.assertIn(text,header)

    def test_signed24_roundtrip_and_rejection(self):
        for number in (-(1<<23),-(1<<23)+1,-65536,-1,0,1,65535,(1<<23)-1):
            self.assertEqual(int.from_bytes(optimized.signed24(number),"little",signed=True),number)
        for number in (-(1<<23)-1,1<<23):
            with self.assertRaises(ValueError):optimized.signed24(number)

    def test_unrepresentable_split_normals_and_planes_rejected(self):
        # Keep schema1 validation out of this boundary test: these are already
        # serialized native unsigned16 endpoints, where the compact limits act.
        for points,message in ((((0,65535),(65535,65534)),"signed16"),
                               (((60000,60000),(60001,59600)),"signed24")):
            vertex=b"".join(struct.pack("<2H",*p) for p in points)
            raw=struct.pack("<8H",2,0,0,1,16,24,24,24)+vertex+struct.pack("<2H4B",0,1,0,255,1,1)
            with patch.object(source_bsp,"compile_map",return_value=(raw,dict(map="E1M1"))):
                with self.assertRaisesRegex(ValueError,message):optimized.compile_optimized_map({},"E1M1")

    def test_dictionary_overflow_rejected(self):
        points=[(1,1)]+[(2,dy+1) for dy in range(1,254)]
        segs=b"".join(struct.pack("<2H4B",0,i,0,255,1,1) for i in range(1,len(points)))
        vertex=b"".join(struct.pack("<2H",*p) for p in points)
        so=16+len(vertex)
        raw=struct.pack("<8H",len(points),0,0,len(points)-1,16,so,so,so)+vertex+segs
        with patch.object(source_bsp,"compile_map",return_value=(raw,dict(map="E1M1"))):
            with self.assertRaisesRegex(ValueError,"dictionary"):optimized.compile_optimized_map({},"E1M1")

    def test_writer_allocation_and_identity_guards(self):
        blob,report=optimized.compile_optimized_map(synthetic(),"E1M1")
        with tempfile.TemporaryDirectory() as directory:
            engine=Path(directory);(engine/"include").mkdir();(engine/"src/data").mkdir(parents=True)
            optimized.write_compiled(blob,report,engine)
            self.assertIn("#pragma bank 462",(engine/"src/data/source_bsp_1.c").read_text())
            self.assertTrue((engine/"include/source_trig.inc").is_file())
            self.assertTrue((engine/"include/source_projection.inc").is_file())
            with self.assertRaises(ValueError):optimized.write_compiled(blob,dict(report,map="E1M2"),engine)
            with self.assertRaises(ValueError):optimized.write_compiled(blob+b"x",report,engine)


@unittest.skipUnless(WAD,"Supply --wad for original Episode One integration")
class SourceBspOptimizedOriginal(unittest.TestCase):
    def test_original_maps_and_expanded_schema1_identity(self):
        _sha,maps=source_bsp.read_maps(WAD)
        for number in range(1,10):
            name=f"E1M{number}"
            with self.subTest(map=name):
                chunks=maps[name]
                expected=independent_expected(chunks)
                points,nodes,leaves,segs,provenance,normals,descriptors=expected
                old,old_report=source_bsp.compile_map(chunks,name)
                invalid=any(not -(1<<23)<=plane<(1<<23) for _,plane in descriptors)
                invalid|=len(normals)>256 or any(not -32768<=n<=32767 for pair in normals for n in pair)
                if invalid:
                    with self.assertRaises(ValueError):optimized.compile_optimized_map(chunks,name)
                    METRICS["maps"].append(dict(map=name,unsupported_compact_range=True,
                                                schema1_bytes=len(old),schema1_sha256=old_report["sha256"]))
                else:
                    blob,report=optimized.compile_optimized_map(chunks,name)
                    METRICS["maps"].append(check_blob(self,chunks,blob,report,old))
                    if name=="E1M1":
                        self.assertEqual(len(blob),15020)
                        self.assertEqual(report["offsets"]["normals"],14448)
                        self.assertEqual(report["counts"]["normals"],143)
                        self.assertEqual(report["sha256"],"608dc96777faae016baae06eaf2f8d6f6e6edb6f07041ba47964109de2986b8f")
                        if ROM:
                            raw=ROM.read_bytes();start=462*16384
                            self.assertEqual(raw[start:start+len(blob)],blob)
                            METRICS["linked"]=True
                            METRICS["rom_sha256"]=hashlib.sha256(raw).hexdigest()
                # The opt-in compiler never changes historical geometry,
                # including the one map beyond its new compact plane range.
                self.assertEqual(source_bsp.compile_map(chunks,name),(old,old_report))
                METRICS["vertices"]+=len(points);METRICS["nodes"]+=len(nodes);METRICS["segs"]+=len(segs)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wad",type=Path,default=WAD)
    parser.add_argument("--rom",type=Path)
    parser.add_argument("--report",type=Path)
    args,remaining=parser.parse_known_args()
    WAD,ROM,REPORT=args.wad,args.rom,args.report
    # Decorators run before CLI parsing; enable only after an explicit WAD.
    SourceBspOptimizedOriginal.__unittest_skip__=not bool(WAD)
    result=unittest.main(argv=[sys.argv[0],*remaining],exit=False)
    METRICS.update(success=result.result.wasSuccessful(),tests=result.result.testsRun)
    if REPORT:
        REPORT.parent.mkdir(parents=True,exist_ok=True)
        REPORT.write_text(json.dumps(METRICS,indent=2)+"\n")
    raise SystemExit(not result.result.wasSuccessful())
