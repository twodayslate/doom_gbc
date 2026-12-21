"""Check source-BSP tables against original WAD geometry and Doom side rules.

The expected seg endpoints, sectors, flags, child ownership and tree walk come
directly from the original map lumps, not from the grid/plane renderer tables.
Optional --rom checks the linked physical banks; --baseline additionally proves
every upper cartridge bank except allocated462 and collision relocation463 is
unchanged. The latter exception is accepted only after proving its source
collision payload and the live E1M5 Level.blocks pointer descriptors exactly.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
import source_bsp

WAD = Path(os.environ["DOOM_WAD"]) if "DOOM_WAD" in os.environ else None
ROM = BASELINE = REPORT = None
METRICS = {"maps": [], "point_walks": 0, "records": 0}


def resolved_surfaces(raw,rom_path,maps):
    """Decode actual linked Rom descriptors, then compare pointed-to bytes."""
    symbols=Path(str(rom_path)+".debug/symbols.noi").read_text()
    table=int(re.search(r"^DEF _perf_maps (0x[0-9A-Fa-f]+)$",symbols,re.M).group(1),16)
    table=(table>>16)*16384+(table&16383)
    def physical(bank,address):
        if not 0x4000<=(address&0x7fff)<0x8000:
            raise AssertionError(("Invalid banked ROM pointer",bank,address))
        return (bank+256*bool(address&0x8000))*16384+(address&16383)
    result=[]
    for number in range(1,10):
        vertices=records(maps[f"E1M{number}"],"VERTEXES","<2h")
        ox=(min(x for x,_ in vertices)//16-2)*16
        oy=(max(y for _,y in vertices)//16+3)*16
        width=(max(x-ox for x,_ in vertices)//16+3+7)//8
        height=(max(oy-y for _,y in vertices)//16+3+7)//8
        bank,address=struct.unpack_from("<BH",raw,table+3*(number-1))
        start=physical(bank,address)
        payload=[]
        for index in range(width*height):
            block_bank,block_address,metadata=struct.unpack_from("<BHB",raw,start+4*index)
            offset=physical(block_bank,block_address)
            if offset//16384!=(offset+255)//16384:
                raise AssertionError("Surface payload crosses physical bank")
            payload.append(bytes([metadata])+raw[offset:offset+256])
        result.append(dict(bank=start//16384,offset=start%16384,count=width*height,payload=payload))
    return result


def records(chunks, key, fmt):
    return list(struct.iter_unpack(fmt, chunks[key]))


def original_side(x, y, node):
    """Integer-coordinate form of original Doom R_PointOnSide."""
    nx, ny, dx, dy = node[:4]
    if dx == 0:
        return int(dy > 0 if x <= nx else dy < 0)
    if dy == 0:
        return int(dx < 0 if y <= ny else dx > 0)
    return int((y-ny)*dx >= (x-nx)*dy)


def synthetic():
    # Leaf0 is an empty self-referencing linedef.  Leaf1 has a middle texture
    # in that very same sector and MUST remain, including both leaf owners.
    side = lambda texture: struct.pack("<hh8s8s8sH", 0, 0, b"-", b"-", texture, 0)
    return dict(
        VERTEXES=b"".join(struct.pack("<2h", *p) for p in ((0,0),(0,16),(16,0),(16,16))),
        LINEDEFS=struct.pack("<14H", 0,1,4,0,0,0,1, 2,3,4,0,0,2,3),
        SIDEDEFS=side(b"-")+side(b"-")+side(b"GRATE")+side(b"-"),
        SECTORS=struct.pack("<hh8s8s3h", 0,128,b"FLOOR",b"CEIL",160,0,0),
        SEGS=struct.pack("<12H", 0,1,0,0,0,0, 2,3,0,1,0,0),
        SSECTORS=struct.pack("<4H", 1,0,1,1),
        NODES=struct.pack("<12h2H", 8,8,0,16,16,0,8,16,16,0,0,8,0x8000,0x8001),
    )


class SourceBspSynthetic(unittest.TestCase):
    def test_empty_self_line_keeps_leaf_and_masked_self_line(self):
        blob, result = source_bsp.compile_map(synthetic(), "E1M1")
        _, _, leaves, segs, _, _, leaf_offset, seg_offset = struct.unpack_from("<8H", blob)
        self.assertEqual((leaves,segs), (2,1))
        self.assertEqual(struct.unpack_from("<HBB",blob,leaf_offset), (0,0,0))
        self.assertEqual(struct.unpack_from("<HBB",blob,leaf_offset+4), (0,1,0))
        self.assertEqual(struct.unpack_from("<2H4B",blob,seg_offset), (2,3,0,0,2,1))
        self.assertEqual(result["source_seg_provenance"], [dict(source_seg=1,linedef=1,direction=0)])

    def test_upper_presence_comes_from_directed_front_sidedef(self):
        for front_upper,back_upper in ((b"UPPER",b"-"),(b"-",b"UPPER"),(b"",b"UPPER")):
            with self.subTest(front=front_upper,back=back_upper):
                chunks=synthetic()
                sides=bytearray(chunks["SIDEDEFS"])
                struct.pack_into("<8s",sides,2*30+4,front_upper)
                struct.pack_into("<8s",sides,3*30+4,back_upper)
                chunks["SIDEDEFS"]=bytes(sides)
                blob,_=source_bsp.compile_map(chunks,"E1M1")
                seg_offset=struct.unpack_from("<H",blob,14)[0]
                flags=struct.unpack_from("<2H4B",blob,seg_offset)[4]
                self.assertEqual(flags,2|(4 if front_upper not in (b"",b"-") else 0))

    def test_malformed_record_and_cycle_are_rejected(self):
        chunks = synthetic()
        for key in ("VERTEXES","NODES","SEGS","SSECTORS"):
            with self.subTest(key=key):
                broken = dict(chunks); broken[key] += b"x"
                with self.assertRaises(ValueError):
                    source_bsp.compile_map(broken,"E1M1")
        broken = dict(chunks)
        node = bytearray(broken["NODES"]); struct.pack_into("<H",node,24,0)
        broken["NODES"] = bytes(node)
        with self.assertRaises(ValueError):
            source_bsp.compile_map(broken,"E1M1")

    def test_no_unallocated_map_generation(self):
        blob, result = source_bsp.compile_map(synthetic(), "E1M2")
        with self.assertRaises(ValueError):
            source_bsp.write_compiled(blob,result,ROOT/"plugins/phobos/engine")


@unittest.skipUnless(WAD, "Supply --wad for original Episode One integration")
class SourceBspOriginal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wad_sha, cls.maps = source_bsp.read_maps(WAD)

    def test_all_episode_source_geometry_and_tree_walks(self):
        for number in range(1,10):
            name = f"E1M{number}"
            with self.subTest(map=name):
                chunks = self.maps[name]
                vertices = records(chunks,"VERTEXES","<2h")
                lines = records(chunks,"LINEDEFS","<7H")
                sides = records(chunks,"SIDEDEFS","<hh8s8s8sH")
                segs = records(chunks,"SEGS","<6H")
                leaves = records(chunks,"SSECTORS","<2H")
                nodes = records(chunks,"NODES","<12h2H")
                blob, result = source_bsp.compile_map(chunks,name)
                vc,nc,lc,sc,vo,no,lo,so = struct.unpack_from("<8H",blob)
                self.assertEqual((vc,nc,lc), (len(vertices),len(nodes),len(leaves)))
                ox = (min(x for x,_ in vertices)//16-2)*16
                oy = (max(y for _,y in vertices)//16+3)*16
                self.assertEqual(list(struct.iter_unpack("<2H",blob[vo:no])), [(x-ox,oy-y) for x,y in vertices])
                compiled_nodes = list(struct.iter_unpack("<4h10H",blob[no:lo]))
                for source, native in zip(nodes,compiled_nodes):
                    x,y,dx,dy,*tail = source
                    self.assertEqual(native[:2], (x-ox,oy-y))
                    # Check the supporting plane and direction, without using
                    # the compiler's gcd routine as the expected result.
                    self.assertEqual(native[2]*(-dy)-native[3]*dx,0)
                    self.assertGreater(native[2]*dx-native[3]*dy,0)
                    self.assertEqual(math.gcd(native[2],native[3]),1)
                    self.assertEqual(native[-2:],source[-2:])
                    for child in range(2):
                        top,bottom,left,right = tail[4*child:4*child+4]
                        self.assertEqual(native[4+child*4:8+child*4], (left-ox,right-ox,oy-top,oy-bottom))
                expected_segs, expected_leaves, provenance = [], [], []
                for count, first in leaves:
                    owner = sides[lines[segs[first][3]][5+segs[first][4]]][-1]
                    start = len(expected_segs)
                    for source_id in range(first,first+count):
                        a,b,_angle,line_id,direction,_off = segs[source_id]
                        line = lines[line_id]
                        front = sides[line[5+direction]]
                        other_id = line[6-direction]
                        near,far = front[-1],sides[other_id][-1] if other_id!=65535 else 255
                        has_middle = front[4].strip(b"\0") not in (b"",b"-")
                        if near==far and not has_middle:
                            continue
                        pa,pb = vertices[line[0]],vertices[line[1]]
                        flags = (1 if far==255 else 2 if has_middle else 0) | (4 if front[2].strip(b"\0") not in (b"",b"-") else 0)
                        axis = int(abs(pb[1]-pa[1])>abs(pb[0]-pa[0]))
                        expected_segs.append((a,b,near,far,flags,axis))
                        provenance.append(dict(source_seg=source_id,linedef=line_id,direction=direction))
                    expected_leaves.append((start,len(expected_segs)-start,owner))
                self.assertEqual(sc,len(expected_segs))
                self.assertEqual(list(struct.iter_unpack("<2H4B",blob[so:])),expected_segs)
                self.assertEqual(list(struct.iter_unpack("<HBB",blob[lo:so])),expected_leaves)
                self.assertEqual(result["source_seg_provenance"],provenance)

                # Vertices, every partition origin and nearby integer ties,
                # plus a reproducible broad map survey select the exact same
                # subsector as the original WAD BSP at the same world point.
                points = list(vertices)
                for x,y,*_ in nodes:
                    points.extend((x+dx,y+dy) for dx,dy in ((0,0),(-1,0),(1,0),(0,-1),(0,1)))
                rng = random.Random(number)
                points.extend((rng.randint(min(x for x,_ in vertices)-32,max(x for x,_ in vertices)+32),
                               rng.randint(min(y for _,y in vertices)-32,max(y for _,y in vertices)+32)) for _ in range(1000))
                for x,y in points:
                    original,native = len(nodes)-1,len(compiled_nodes)-1
                    while not original&0x8000:
                        node = nodes[original]
                        original = node[12+original_side(x,y,node)]
                    while not native&0x8000:
                        node = compiled_nodes[native]
                        native = node[12+source_bsp.reflected_side(x-ox,oy-y,node)]
                    self.assertEqual(native,original,(name,x,y))
                METRICS["point_walks"] += len(points)
                METRICS["records"] += vc+nc+lc+sc
                METRICS["maps"].append(dict(map=name,counts=[vc,nc,lc,sc],bytes=len(blob),point_walks=len(points),sha256=result["sha256"]))

    def test_generated_and_optional_linked_bank_match_wad(self):
        # Schema1 remains the independent all-map preservation/walk target
        # above. Production now serializes its exact compact schema2 form.
        from source_bsp_optimized import compile_optimized_map
        blob,result = compile_optimized_map(self.maps["E1M1"],"E1M1")
        data = (ROOT/"plugins/phobos/engine/src/data/source_bsp_1.c").read_text()
        self.assertIn("#pragma bank 462",data)
        self.assertEqual(bytes(int(v,16) for v in re.findall(r"0x([0-9a-f]{2})",data)),blob)
        self.assertEqual(len(blob),result["bytes"])
        self.assertLessEqual(len(blob),16384)
        if ROM:
            rom = ROM.read_bytes()
            bank = rom[462*16384:463*16384]
            self.assertEqual(bank[:len(blob)],blob)
            self.assertEqual(bank[len(blob):],b"\xff"*(16384-len(blob)))
            METRICS["rom"] = dict(path=str(ROM),sha256=hashlib.sha256(rom).hexdigest(),bank462_sha256=hashlib.sha256(bank).hexdigest(),unused_bank_bytes=16384-len(blob))
            # Rebuild only mapdata's collision grid, not graphics/audio/art
            # assets. This proves every relocated byte against the source
            # map and prevents a blanket second-bank preservation exception.
            from import_episode import Banks,mapdata
            from wad import Wad
            import contextlib
            import io
            output=Banks()
            with contextlib.redirect_stdout(io.StringIO()):
                level=mapdata(Wad(WAD),5,output)
            collision=output.raw["E1M5blocks0"]+output.raw["E1M5blocks1"]
            self.assertEqual(len(collision),16384)
            self.assertEqual(rom[463*16384:464*16384],collision)
            header=struct.pack("<BBHHBHHBBBH",*level[1:-1])
            self.assertEqual(rom.count(header),1)
            level_offset=rom.index(header)
            self.assertEqual(rom[level_offset+34:level_offset+40],struct.pack("<BHBH",207,0xc000,207,0xe000))
            METRICS["relocated_collision"] = dict(bank=463,map="E1M5",blocks=[0,1],bytes=len(collision),
                                                  sha256=hashlib.sha256(collision).hexdigest(),level_descriptor=level_offset,
                                                  exact_live_descriptors=True)
            if BASELINE:
                before = BASELINE.read_bytes()
                self.assertEqual(len(before),len(rom))
                self.assertEqual(before[462*16384:463*16384],b"\xff"*16384)
                self.assertEqual(before[463*16384:464*16384],b"\xff"*16384)
                self.assertEqual(before.count(collision),1)
                METRICS["relocated_collision"]["previous_physical_bank"]=before.index(collision)//16384
                # These explicit upper directories contain linker-resolved
                # lower-bank pointers. New code can move their targets even
                # though every surface and metadata byte is unchanged.
                # Authenticate every record and all directory-bank padding
                # before accepting either metadata relocation exception.
                surface_banks={461,496}
                changed_surfaces={b for b in surface_banks if rom[b*16384:(b+1)*16384]!=before[b*16384:(b+1)*16384]}
                if changed_surfaces:
                    old_surfaces=resolved_surfaces(before,BASELINE,self.maps)
                    new_surfaces=resolved_surfaces(rom,ROM,self.maps)
                    for old,new in zip(old_surfaces,new_surfaces):
                        self.assertEqual(old["payload"],new["payload"])
                    for bank_id in changed_surfaces:
                        old_ranges=[s for s in old_surfaces if s["bank"]==bank_id]
                        new_ranges=[s for s in new_surfaces if s["bank"]==bank_id]
                        self.assertEqual([(s["offset"],s["count"]) for s in old_ranges],[(s["offset"],s["count"]) for s in new_ranges])
                        mask=bytearray(16384)
                        for entry in new_ranges:
                            for index in range(entry["offset"],entry["offset"]+4*entry["count"]):mask[index]=1
                        for index,used in enumerate(mask):
                            if not used:self.assertEqual(before[bank_id*16384+index],rom[bank_id*16384+index])
                    METRICS["resolved_surface_records"]=sum(s["count"] for s in new_surfaces)
                    METRICS["resolved_surface_bytes_equal"]=True
                    METRICS["relocated_surface_directory_banks"]=sorted(changed_surfaces)
                for bank_id in range(256,len(rom)//16384):
                    if bank_id not in ({462,463}|changed_surfaces):
                        self.assertEqual(rom[bank_id*16384:(bank_id+1)*16384],before[bank_id*16384:(bank_id+1)*16384],bank_id)
                METRICS["preserved_upper_banks"] = len(rom)//16384-258-len(changed_surfaces)


def main():
    global WAD,ROM,BASELINE,REPORT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wad",type=Path,default=WAD)
    parser.add_argument("--rom",type=Path)
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--report",type=Path)
    args,remaining = parser.parse_known_args()
    if args.baseline and not args.rom:
        parser.error("--baseline requires --rom for linked-bank preservation")
    WAD,ROM,BASELINE,REPORT = args.wad,args.rom,args.baseline,args.report
    SourceBspOriginal.__unittest_skip__ = not bool(WAD)
    program = unittest.main(argv=[sys.argv[0],*remaining],exit=False)
    if REPORT:
        REPORT.parent.mkdir(parents=True,exist_ok=True)
        REPORT.write_text(json.dumps(dict(pass_=program.result.wasSuccessful(),tests_run=program.result.testsRun,
                                         failures=len(program.result.failures),errors=len(program.result.errors),**METRICS),indent=2)+"\n")
    raise SystemExit(not program.result.wasSuccessful())


if __name__=="__main__":
    main()
