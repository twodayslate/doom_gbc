"""Compile original classic Doom BSP geometry for the source renderer.

The original split vertices, directed segs and live sector IDs are retained.
Only empty same-sector segs are omitted; masked middles remain.  The initial
allocation is one explicit bank for Hangar.  Other maps may be analyzed, but
are never generated into unallocated cartridge banks.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct


FORMATS = {
    "VERTEXES": "<2h", "LINEDEFS": "<7H", "SIDEDEFS": "<hh8s8s8sH",
    "SECTORS": "<hh8s8s3h", "SEGS": "<6H", "SSECTORS": "<2H",
    "NODES": "<12h2H",
}
DATA_BANK = 462
HEADER_BYTES = 16
VERTEX_BYTES, NODE_BYTES, LEAF_BYTES, SEG_BYTES = 4, 28, 4, 8
OPAQUE, MASKED, HAS_UPPER = 1, 2, 4
BANK_BYTES = 16384


def read_maps(path: Path) -> tuple[str, dict[str, dict[str, bytes]]]:
    raw = path.read_bytes()
    if len(raw) < 12:
        raise ValueError("Truncated WAD header")
    magic, count, directory = struct.unpack_from("<4sII", raw)
    if magic not in (b"IWAD", b"PWAD") or directory + 16 * count > len(raw):
        raise ValueError("Invalid classic WAD directory")
    lumps = []
    for offset, size, label in struct.iter_unpack(
            "<II8s", raw[directory:directory + 16 * count]):
        if offset + size > len(raw):
            raise ValueError("WAD lump extends beyond file")
        lumps.append((label.rstrip(b"\0").decode("ascii"), raw[offset:offset+size]))
    maps = {}
    for index, (label, _payload) in enumerate(lumps):
        if len(label) == 4 and label[0] == "E" and label[2] == "M" and label[1::2].isdigit():
            maps[label] = dict(lumps[index + 1:index + 11])
    return hashlib.sha256(raw).hexdigest(), maps


def unpack(chunks: dict[str, bytes], key: str) -> list[tuple]:
    raw = chunks[key]
    fmt = FORMATS[key]
    if len(raw) % struct.calcsize(fmt):
        raise ValueError(f"Invalid classic {key} record size")
    return list(struct.iter_unpack(fmt, raw))


def middle(side: tuple) -> bool:
    return side[4].rstrip(b"\0") not in (b"", b"-")


def analyze(chunks: dict[str, bytes], map_name: str) -> dict:
    vertices = unpack(chunks, "VERTEXES")
    lines = unpack(chunks, "LINEDEFS")
    sides = unpack(chunks, "SIDEDEFS")
    sectors = unpack(chunks, "SECTORS")
    segs = unpack(chunks, "SEGS")
    leaves = unpack(chunks, "SSECTORS")
    nodes = unpack(chunks, "NODES")
    if not vertices or not leaves or not nodes:
        raise ValueError("Expected a nonempty classic node-built map")
    if len(sectors) > 253:
        raise ValueError("Original sector IDs overlap native marker253")
    if max(len(nodes), len(leaves)) >= 0x8000:
        raise ValueError("Classic child node/leaf references exceed15bits")
    if len(vertices) > 65535 or len(segs) > 65535:
        raise ValueError("Geometry exceeds16bit endpoint/range indices")
    origin_x = (min(x for x, _ in vertices) // 16 - 2) * 16
    origin_y = (max(y for _, y in vertices) // 16 + 3) * 16
    native_vertices = [(x-origin_x, origin_y-y) for x, y in vertices]
    if any(not 0 <= v <= 65535 for point in native_vertices for v in point):
        raise ValueError("Transformed vertices exceed unsigned16bit world coordinates")

    selected, provenance, skip, kinds = [], [], [], Counter()
    original_endpoints = {v for line in lines for v in line[:2]}
    split_error = []
    for index, (a, b, angle, line_id, direction, offset) in enumerate(segs):
        if a >= len(vertices) or b >= len(vertices) or line_id >= len(lines) or direction not in (0, 1):
            raise ValueError(f"Invalid seg reference {index}")
        la, lb, line_flags, special, tag, right, left = lines[line_id]
        if la >= len(vertices) or lb >= len(vertices):
            raise ValueError(f"Invalid linedef vertex {line_id}")
        near_side, far_side = (right, left) if direction == 0 else (left, right)
        if near_side == 65535 or near_side >= len(sides):
            raise ValueError(f"Seg {index} lacks its directed front sidedef")
        if far_side != 65535 and far_side >= len(sides):
            raise ValueError(f"Invalid far sidedef for seg {index}")
        near = sides[near_side][-1]
        far = sides[far_side][-1] if far_side != 65535 else 255
        if near >= len(sectors) or far != 255 and far >= len(sectors):
            raise ValueError(f"Invalid original live sector for seg {index}")
        has_middle = middle(sides[near_side])
        if far == near and not has_middle:
            skip.append(index)
            continue
        dx = native_vertices[b][0] - native_vertices[a][0]
        dy = native_vertices[b][1] - native_vertices[a][1]
        if not (dx or dy):
            raise ValueError(f"Zero-length source seg {index}")
        flags = (OPAQUE if far == 255 else 0) | (MASKED if far != 255 and has_middle else 0)
        if sides[near_side][2].rstrip(b"\0") not in (b"", b"-"):
            flags |= HAS_UPPER
        axis = int(abs(dy) > abs(dx))
        selected.append((a, b, near, far, flags, axis))
        provenance.append(dict(source_seg=index, linedef=line_id, direction=direction))
        kinds["one_sided" if far == 255 else "masked" if has_middle else "portal"] += 1
        va, vb = vertices[la], vertices[lb]
        ldx, ldy = vb[0]-va[0], vb[1]-va[1]
        length = math.hypot(ldx, ldy)
        for vertex_id in (a, b):
            px, py = vertices[vertex_id]
            cross = ldx*(py-va[1]) - ldy*(px-va[0])
            if cross and length:
                split_error.append(abs(cross)/length)

    # Each classic subsector is a convex directed boundary with one source
    # sector.  An explicit sector is necessary even if every empty self-line
    # is removed; its floor/ceiling still exists.
    seen_seg = Counter()
    compiled_leaves, cursor = [], 0
    selected_ids = {p["source_seg"] for p in provenance}
    for leaf_id, (count, first) in enumerate(leaves):
        if not count or first + count > len(segs):
            raise ValueError(f"Invalid source subsector range {leaf_id}")
        source_ids = range(first, first+count)
        owners = {sides[lines[segs[s][3]][5+segs[s][4]]][-1] for s in source_ids}
        if len(owners) != 1:
            raise ValueError(f"Subsector {leaf_id} has multiple source sectors")
        kept = sum(s in selected_ids for s in source_ids)
        if kept > 255:
            raise ValueError("Leaf count exceeds proposed compact8bit count")
        compiled_leaves.append((cursor, kept, owners.pop()))
        cursor += kept
        seen_seg.update(source_ids)
    if len(seen_seg) != len(segs) or set(seen_seg.values()) != {1}:
        raise ValueError("Subsectors must partition the original seg array exactly")
    if cursor != len(selected):
        raise AssertionError("Filtered subsector ranges do not cover selected segs")

    visited, paths, axes, primitive_ranges = set(), [], 0, []
    pending = [(len(nodes)-1, 0)]
    while pending:
        ref, depth = pending.pop()
        if ref & 0x8000:
            leaf_id = ref & 0x7fff
            if leaf_id >= len(leaves):
                raise ValueError("BSP references an invalid subsector")
            paths.append((leaf_id, depth))
            continue
        if ref >= len(nodes) or ref in visited:
            raise ValueError("BSP is not a finite rooted tree")
        visited.add(ref)
        for child in nodes[ref][-2:]:
            pending.append((child, depth+1))
    if len(visited) != len(nodes) or sorted(leaf for leaf, _ in paths) != list(range(len(leaves))):
        raise ValueError("BSP root does not cover every original node and leaf")
    for x, y, dx, dy, *_ in nodes:
        divisor = math.gcd(dx, dy)
        if not divisor:
            raise ValueError("Zero-length BSP partition")
        axes += int(not dx or not dy)
        primitive_ranges.extend((abs(dx//divisor), abs(dy//divisor)))
        if any(not -32768 <= v <= 32767 for v in (x-origin_x, origin_y-y, dx//divisor, -dy//divisor)):
            raise ValueError("Transformed BSP partition exceeds signed16bit")
    size = dict(header=HEADER_BYTES, vertices=4*len(vertices), nodes=28*len(nodes), leaves=4*len(leaves), segs=8*len(selected))
    return dict(map=map_name, original_counts={key:len(unpack(chunks,key)) for key in FORMATS},
                origin=dict(x=origin_x,y=origin_y), source_split_vertices=len(vertices)-len(original_endpoints),
                selected_segs=len(selected), skipped_source_segs=skip, kinds=dict(kinds),
                max_leaf_segs=max(row[1] for row in compiled_leaves), empty_filtered_leaves=sum(row[1]==0 for row in compiled_leaves),
                max_depth=max(depth for _,depth in paths), axis_partitions=axes,
                primitive_partition_component_max=max(primitive_ranges),
                off_linedef_endpoint_occurrences=len(split_error), max_source_split_offset=max(split_error,default=0),
                proposed_bytes=size, proposed_total=sum(size.values()),
                source_seg_provenance=provenance)


def reflected_side(x: int, y: int, node: tuple) -> int:
    """Original Doom child index in the reflected native coordinate system.

    Axis ties deliberately follow R_PointOnSide, rather than a blanket cross
    product >= test.  GCD reduction preserves both the sign and these ties.
    """
    nx, ny, dx, dy = node[:4]
    if not dx:
        return int(dy < 0 if x <= nx else dy > 0)
    if not dy:
        return int(dx < 0 if y >= ny else dx > 0)
    return int(dx*(y-ny) - dy*(x-nx) <= 0)


def compile_map(chunks: dict[str, bytes], map_name: str) -> tuple[bytes, dict]:
    """Return a self-contained little-endian blob and source provenance."""
    report = analyze(chunks, map_name)
    vertices = unpack(chunks, "VERTEXES")
    lines, sides = unpack(chunks, "LINEDEFS"), unpack(chunks, "SIDEDEFS")
    source_segs = unpack(chunks, "SEGS")
    source_leaves = unpack(chunks, "SSECTORS")
    source_nodes = unpack(chunks, "NODES")
    ox, oy = report["origin"]["x"], report["origin"]["y"]
    points = [(x-ox, oy-y) for x, y in vertices]
    vertex_data = b"".join(struct.pack("<2H", *point) for point in points)
    node_data = bytearray()
    for x, y, dx, dy, *tail in source_nodes:
        divisor = math.gcd(dx, dy)
        native = (x-ox, oy-y, dx//divisor, -dy//divisor)
        bounds = []
        for child in range(2):
            top, bottom, left, right = tail[4*child:4*child+4]
            box = (left-ox, right-ox, oy-top, oy-bottom)
            if any(not 0 <= value <= 65535 for value in box) or box[0] > box[1] or box[2] > box[3]:
                raise ValueError("Transformed child bounds exceed native world coordinates")
            bounds.extend(box)
        node_data.extend(struct.pack("<4h10H", *native, *bounds, *tail[-2:]))

    leaf_data, seg_data, provenance = bytearray(), bytearray(), []
    for count, first in source_leaves:
        sector = sides[lines[source_segs[first][3]][5+source_segs[first][4]]][-1]
        compiled_first = len(seg_data)//SEG_BYTES
        for source_id in range(first, first+count):
            a, b, _angle, line_id, direction, _offset = source_segs[source_id]
            line = lines[line_id]
            near_side, far_side = (line[5], line[6]) if direction == 0 else (line[6], line[5])
            near = sides[near_side][-1]
            far = sides[far_side][-1] if far_side != 65535 else 255
            has_middle = middle(sides[near_side])
            if near == far and not has_middle:
                continue
            # Shade orientation belongs to the original finite wall.  Integer
            # BSP split coordinates can deviate slightly from that support.
            la, lb = points[line[0]], points[line[1]]
            axis = int(abs(lb[1]-la[1]) > abs(lb[0]-la[0]))
            flags = (OPAQUE if far == 255 else 0) | (MASKED if far != 255 and has_middle else 0)
            if sides[near_side][2].rstrip(b"\0") not in (b"", b"-"):
                flags |= HAS_UPPER
            seg_data.extend(struct.pack("<2H4B", a, b, near, far, flags, axis))
            provenance.append(dict(source_seg=source_id, linedef=line_id, direction=direction))
        kept = len(seg_data)//SEG_BYTES-compiled_first
        leaf_data.extend(struct.pack("<HBB", compiled_first, kept, sector))
    offsets = [HEADER_BYTES]
    for data in (vertex_data, node_data, leaf_data):
        offsets.append(offsets[-1]+len(data))
    counts = (len(points), len(source_nodes), len(source_leaves), len(seg_data)//SEG_BYTES)
    if offsets[-1]+len(seg_data) > 65535:
        raise ValueError("BSP blob offsets exceed16bits")
    header = struct.pack("<8H", *counts, *offsets)
    blob = header+vertex_data+node_data+leaf_data+seg_data
    if len(blob) != report["proposed_total"]:
        raise AssertionError("BSP serialized size disagrees with sizing report")
    report.update(schema=1, counts=dict(zip(("vertices","nodes","leaves","segs"), counts)),
                  offsets=dict(zip(("vertices","nodes","leaves","segs"), offsets)),
                  root=len(source_nodes)-1, bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
                  source_seg_provenance=provenance)
    return blob, report


def c_header(report: dict) -> str:
    counts, offsets = report["counts"], report["offsets"]
    return f'''/* Generated by tools/source_bsp.py. Original source BSP, schema1. */
#ifndef SOURCE_BSP_H
#define SOURCE_BSP_H
#include "doom.h"

#define SOURCE_BSP_BANK {DATA_BANK}u
#define SOURCE_BSP_ROM {{206u,(const uint8_t *)0xc000u}}
#define SOURCE_BSP_BYTES {report["bytes"]}u
#define SOURCE_BSP_VERTEX_COUNT {counts["vertices"]}u
#define SOURCE_BSP_NODE_COUNT {counts["nodes"]}u
#define SOURCE_BSP_LEAF_COUNT {counts["leaves"]}u
#define SOURCE_BSP_SEG_COUNT {counts["segs"]}u
#define SOURCE_BSP_ROOT {report["root"]}u
#define SOURCE_BSP_VERTICES_OFFSET {offsets["vertices"]}u
#define SOURCE_BSP_NODES_OFFSET {offsets["nodes"]}u
#define SOURCE_BSP_LEAVES_OFFSET {offsets["leaves"]}u
#define SOURCE_BSP_SEGS_OFFSET {offsets["segs"]}u
#define SOURCE_BSP_VERTEX_BYTES {VERTEX_BYTES}u
#define SOURCE_BSP_NODE_BYTES {NODE_BYTES}u
#define SOURCE_BSP_LEAF_BYTES {LEAF_BYTES}u
#define SOURCE_BSP_SEG_BYTES {SEG_BYTES}u
#define SOURCE_BSP_CHILD_LEAF 0x8000u
#define SOURCE_BSP_NO_SECTOR 255u
#define SOURCE_BSP_OPAQUE {OPAQUE}u
#define SOURCE_BSP_MASKED {MASKED}u
#define SOURCE_BSP_HAS_UPPER {HAS_UPPER}u
#define SOURCE_BSP_MIN_X 0u
#define SOURCE_BSP_MAX_X 1u
#define SOURCE_BSP_MIN_Y 2u
#define SOURCE_BSP_MAX_Y 3u

typedef struct {{
    uint16_t vertices, nodes, leaves, segs;
    uint16_t vertices_offset, nodes_offset, leaves_offset, segs_offset;
}} SourceBspHeader;
typedef struct {{ uint16_t x, y; }} SourceBspVertex;
typedef struct {{
    int16_t x, y, dx, dy;
    uint16_t bounds[2][4];
    uint16_t children[2];
}} SourceBspNode;
typedef struct {{ uint16_t first; uint8_t count, sector; }} SourceBspLeaf;
typedef struct {{ uint16_t a, b; uint8_t near, far, flags, axis; }} SourceBspSeg;
typedef char SourceBspHeaderSize[(sizeof(SourceBspHeader)==16)?1:-1];
typedef char SourceBspVertexSize[(sizeof(SourceBspVertex)==4)?1:-1];
typedef char SourceBspNodeSize[(sizeof(SourceBspNode)==28)?1:-1];
typedef char SourceBspLeafSize[(sizeof(SourceBspLeaf)==4)?1:-1];
typedef char SourceBspSegSize[(sizeof(SourceBspSeg)==8)?1:-1];
typedef char SourceBspBankFit[(SOURCE_BSP_BYTES<=16384u)?1:-1];

/* E1M1 only. Other missions retain their existing renderer data.
   Coordinates use exactly the importer's x'=x-origin_x, y'=origin_y-y.
   Split vertices are never snapped back onto the original linedef.
   Nodes keep ORIGINAL child order and matching boxes. Directions are reduced
   by a positive gcd, with dy reflected. Select original child index as:
     dx==0: (x<=nx) ? (dy<0) : (dy>0)
     dy==0: (y>=ny) ? (dx<0) : (dx>0)
     else:  dx*(y-ny)-dy*(x-nx)<=0  (signed32bit products)
   Axis equality follows original Doom; a blanket cross-product tie does not.
   Children with bit15 set index a leaf; the remaining values index nodes.
   Near/far/leaf sector are ORIGINAL live IDs, never canonical plane aliases.
   OPAQUE means one-sided; MASKED means a two-sided nonempty middle texture.
   HAS_UPPER records a nonempty upper texture on the directed near sidedef.
   Neither collision flags nor initial door heights imply permanent opacity.
   Axis is the original linedef's abs(dy)>abs(dx), independent of split error.
   Blob/header offsets are bank-relative; SOURCE_BSP_ROM uses the established
   nine-bit fixed-copy pointer convention, not GBDK's eight-bit BANK() ABI. */
extern const uint8_t source_bsp_1[];
#endif
'''


def write_projection_tables(engine: Path) -> None:
    """Separate source precision tables; keep the legacy renderer unchanged."""
    def table(name, values):
        rows = [",".join(map(str, values[i:i+16])) for i in range(0, len(values), 16)]
        return "/* Generated by tools/source_bsp.py. */\nstatic const int16_t " + name + "[]={\n" + ",\n".join(rows) + "\n};\n"
    trig = [round(256*math.sin(i*math.tau/256)) for i in range(256)]
    # The rasterizer consumes four-pixel bands, not intermediate pixel rows.
    # A band b starts at raw projected pixel4*b-2.5 after both roundings.
    # Positive offsets cross14..28 as depth falls; negative offsets cross
    # 0..14 as depth grows. Exact integer thresholds need only14 words/height.
    thresholds = []
    for relative in range(-32, 32):
        delta = 41-8*relative
        if delta>0:
            thresholds.extend(delta*640//(3*(8*b-117)) for b in range(15,29))
        else:
            thresholds.extend((-delta*640)//(3*(117-8*b))+1
                              for b in range(1,15))
    (engine/"include/source_trig.inc").write_text(table("source_sin", trig))
    (engine/"include/source_projection.inc").write_text(table("source_band_thresholds", thresholds))
    # Same live-height floor ramp as source_bsp.c, precomputed per relative
    # height and band. Rows are padded to32 for a shift-only row address.
    far = (3,1,-1,-4,-6,-9,-11,-13,-16,-18,-21,-23,-25,-28)
    dark = (4,3,2,0,-1,-2,-3,-4,-6,-7,-8,-9,-10,-12)
    mid = (4,4,3,3,2,1,1,0,0,-1,-2,-2,-3,-3)
    floor_rows=[]
    for relative in range(-32,32):
        for band in range(32):
            ink=7
            if 14<=band<28 and relative<6:
                row=band-14
                ink=7 if relative<=far[row] else 1 if relative<=dark[row] else 0 if relative<=mid[row] else 2
            floor_rows.append(ink)
    rows=[",".join(map(str,floor_rows[i:i+32])) for i in range(0,len(floor_rows),32)]
    (engine/"include/source_floor_rows.inc").write_text(
        "/* Generated by tools/source_bsp.py; live-height floor shades. */\n"
        "static const uint8_t source_floor_rows[2048]={\n"+",\n".join(rows)+"\n};\n")


def write_compiled(blob: bytes, report: dict, engine: Path) -> None:
    if report["map"] != "E1M1":
        raise ValueError("Only Hangar has an allocated source-BSP data bank")
    if len(blob) > BANK_BYTES:
        raise ValueError("Hangar source BSP exceeds its allocated bank")
    write_projection_tables(engine)
    (engine/"include/source_bsp.h").write_text(c_header(report))
    rows = [",".join(f"0x{b:02x}" for b in blob[i:i+32])+"," for i in range(0,len(blob),32)]
    (engine/"src/data/source_bsp_1.c").write_text(
        f"/* Generated by tools/source_bsp.py; {report['sha256']}. */\n"
        f"#pragma bank {DATA_BANK}\n#include <stdint.h>\n"
        "const uint8_t source_bsp_1[]={\n"+"\n".join(rows)+"\n};\n")


def write_source_bsp(wad, engine: Path) -> dict:
    """Importer entry point. Keep explicit allocation limited to Hangar."""
    index = next(i for i, (label, _) in enumerate(wad.lumps) if label == "E1M1")
    chunks = dict(wad.lumps[index+1:index+11])
    blob, report = compile_map(chunks, "E1M1")
    write_compiled(blob, report, Path(engine))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wad", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--map", default="E1M1")
    parser.add_argument("--analyze-all", action="store_true")
    parser.add_argument("--write", action="store_true", help="Write the allocated Hangar C/header")
    parser.add_argument("--engine", type=Path, default=Path(__file__).resolve().parents[1]/"plugins/phobos/engine")
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    sha, maps = read_maps(args.wad)
    blob, selected = compile_map(maps[args.map], args.map)
    rows = [compile_map(maps[f"E1M{i}"], f"E1M{i}")[1] for i in range(1, 10)] if args.analyze_all else [selected]
    report = dict(wad=str(args.wad), wad_sha256=sha, schema=1, generated_map=args.map if args.write else None,
                  allocated_bank=DATA_BANK, descriptor=dict(bank=206,pointer=0xc000), maps=rows)
    if args.write:
        write_compiled(blob, selected, args.engine)
    if args.binary:
        args.binary.parent.mkdir(parents=True, exist_ok=True)
        args.binary.write_bytes(blob)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({"report":str(args.report), "selected_bytes":len(blob), "sha256":selected["sha256"], "maps":len(rows)}))


if __name__ == "__main__":
    main()
