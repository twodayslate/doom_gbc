"""Compile the tested compact source-BSP layout without changing schema1.

Schema2 retains every schema1 vertex, directed segment, leaf and child order.
It removes unused node boxes and stores each segment's primitive normal and
signed24 supporting-plane constant.  Only Hangar has a cartridge allocation.
The original compiler remains the validation/provenance entry point; callers
that need historical schema1 bytes continue to use source_bsp.compile_map.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

try:
    from . import source_bsp
except ImportError:
    import source_bsp


SCHEMA = 2
HEADER_BYTES = 16
VERTEX_BYTES, NODE_BYTES, LEAF_BYTES, SEG_BYTES, NORMAL_BYTES = 4, 12, 4, 12, 4
# IDs0..3 are decoded directly by the runtime, without a second ROM copy.
AXIAL_NORMALS = ((-1, 0), (0, 1), (0, -1), (1, 0))


def signed24(value: int) -> bytes:
    """Encode exactly, rejecting a plane that the native decoder cannot hold."""
    if not -(1 << 23) <= value < (1 << 23):
        raise ValueError("Source segment plane exceeds signed24bit")
    return value.to_bytes(3, "little", signed=True)


def compile_optimized_map(chunks: dict[str, bytes], map_name: str) -> tuple[bytes, dict]:
    """Return the compact blob and a report, preserving schema1's public API."""
    original, original_report = source_bsp.compile_map(chunks, map_name)
    vc, nc, lc, sc, vo, no, lo, so = struct.unpack_from("<8H", original)
    vertices = list(struct.iter_unpack("<2H", original[vo:no]))
    nodes = b"".join(original[no + i*28:no + i*28 + 8]
                     + original[no + i*28 + 24:no + i*28 + 28]
                     for i in range(nc))
    normals = list(AXIAL_NORMALS)
    normal_ids = {normal: index for index, normal in enumerate(normals)}
    segments, planes = bytearray(), []
    for index in range(sc):
        record = original[so + 8*index:so + 8*(index+1)]
        a, b = struct.unpack_from("<2H", record)
        ax, ay = vertices[a]
        bx, by = vertices[b]
        dx, dy = bx-ax, by-ay
        divisor = math.gcd(dx, dy)
        if not divisor:
            raise ValueError("Zero-length source segment")
        normal = (dy//divisor, -dx//divisor)
        if any(not -32768 <= component <= 32767 for component in normal):
            raise ValueError("Source segment primitive normal exceeds signed16bit")
        if normal not in normal_ids:
            if len(normals) == 256:
                raise ValueError("Source segment normals exceed8bit dictionary indices")
            normal_ids[normal] = len(normals)
            normals.append(normal)
        plane = normal[0]*ax + normal[1]*ay
        segments.extend(record + bytes((normal_ids[normal],)) + signed24(plane))
        planes.append(plane)

    offsets = dict(vertices=HEADER_BYTES)
    offsets["nodes"] = offsets["vertices"] + vc*VERTEX_BYTES
    offsets["leaves"] = offsets["nodes"] + nc*NODE_BYTES
    offsets["segs"] = offsets["leaves"] + lc*LEAF_BYTES
    offsets["normals"] = offsets["segs"] + sc*SEG_BYTES
    total = offsets["normals"] + len(normals)*NORMAL_BYTES
    if total > 65535:
        raise ValueError("Optimized BSP blob offsets exceed16bits")
    header = struct.pack("<8H", vc, nc, lc, sc,
                         *(offsets[key] for key in ("vertices", "nodes", "leaves", "segs")))
    blob = (header + original[vo:no] + nodes + original[lo:so]
            + bytes(segments) + b"".join(struct.pack("<2h", *normal) for normal in normals))
    if len(blob) != total:
        raise AssertionError("Optimized BSP serialization size mismatch")
    report = dict(original_report)
    sizes = dict(header=HEADER_BYTES, vertices=vc*VERTEX_BYTES, nodes=nc*NODE_BYTES,
                 leaves=lc*LEAF_BYTES, segs=sc*SEG_BYTES, normals=len(normals)*NORMAL_BYTES)
    report.update(schema=SCHEMA, offsets=offsets, bytes=total,
                  sha256=hashlib.sha256(blob).hexdigest(),
                  counts=dict(vertices=vc, nodes=nc, leaves=lc, segs=sc, normals=len(normals)),
                  record_bytes=dict(vertices=VERTEX_BYTES, nodes=NODE_BYTES, leaves=LEAF_BYTES,
                                    segs=SEG_BYTES, normals=NORMAL_BYTES),
                  proposed_bytes=sizes, proposed_total=total,
                  schema1_bytes=len(original), schema1_sha256=original_report["sha256"],
                  removed_node_bounds_bytes=16*nc, axial_normals=[list(p) for p in AXIAL_NORMALS],
                  plane_min=min(planes, default=0), plane_max=max(planes, default=0),
                  signed24_proved=True)
    return blob, report


def c_header(report: dict) -> str:
    """Keep the old28B workspace node while describing the compact disk ABI."""
    if report["schema"] != SCHEMA:
        raise ValueError("Expected optimized source-BSP schema2 report")
    header = source_bsp.c_header(report)
    header = header.replace("tools/source_bsp.py. Original source BSP, schema1.",
                            "tools/source_bsp_optimized.py. Source BSP, schema2.")
    header = header.replace("#define SOURCE_BSP_BANK", "#define SOURCE_BSP_SCHEMA 2u\n#define SOURCE_BSP_BANK", 1)
    header = header.replace("#define SOURCE_BSP_NODE_BYTES 28u", "#define SOURCE_BSP_NODE_BYTES 12u")
    header = header.replace("#define SOURCE_BSP_SEG_BYTES 8u", "#define SOURCE_BSP_SEG_BYTES 12u")
    extra = f'''#define SOURCE_BSP_NORMALS_OFFSET {report["offsets"]["normals"]}u
#define SOURCE_BSP_NORMAL_COUNT {report["counts"]["normals"]}u
#define SOURCE_BSP_NORMAL_BYTES 4u
/* Disk nodes are12B. SourceBspNode remains28B for the established SRAM
   workspace ABI; SourceBspSeg remains the original8B prefix type. */
typedef struct {{ int16_t x,y,dx,dy; uint16_t children[2]; }} SourceBspHotNode;
typedef struct {{
    uint16_t a,b;
    uint8_t near,far,flags,axis,normal,plane[3];
}} SourceBspCompiledSeg;
typedef struct {{ int16_t nx,ny; }} SourceBspNormal;
typedef char SourceBspHotNodeSize[(sizeof(SourceBspHotNode)==12)?1:-1];
typedef char SourceBspCompiledSegSize[(sizeof(SourceBspCompiledSeg)==12)?1:-1];
typedef char SourceBspNormalSize[(sizeof(SourceBspNormal)==4)?1:-1];
/* The last3 segment bytes encode P=nx*x+ny*y, signed24 little-endian.
   Sign-extend before use. Normals derive from the ACTUAL split endpoints.
   Normal IDs0..3 are(-1,0),(0,1),(0,-1),(1,0); all others use the dictionary.
   Geometry remains static; live sector heights and doors are never baked. */
'''
    header = header.replace("typedef char SourceBspHeaderSize", extra+"typedef char SourceBspHeaderSize", 1)
    header = header.replace("Nodes keep ORIGINAL child order and matching boxes.",
                            "Disk nodes keep ORIGINAL child order; unused child boxes are omitted.")
    return header


def write_compiled(blob: bytes, report: dict, engine: Path) -> None:
    """Write only the allocated bank, preserving historical writer behavior."""
    if report["map"] != "E1M1":
        raise ValueError("Only Hangar has an allocated source-BSP data bank")
    if report.get("schema") != SCHEMA:
        raise ValueError("Expected optimized source-BSP schema2 report")
    if len(blob) > source_bsp.BANK_BYTES:
        raise ValueError("Hangar source BSP exceeds its allocated bank")
    if len(blob) != report["bytes"] or hashlib.sha256(blob).hexdigest() != report["sha256"]:
        raise ValueError("Optimized BSP blob and report disagree")
    engine = Path(engine)
    source_bsp.write_projection_tables(engine)
    (engine/"include/source_bsp.h").write_text(c_header(report))
    rows = [",".join(f"0x{b:02x}" for b in blob[i:i+32])+"," for i in range(0,len(blob),32)]
    (engine/"src/data/source_bsp_1.c").write_text(
        f"/* Generated by tools/source_bsp_optimized.py; {report['sha256']}. */\n"
        f"#pragma bank {source_bsp.DATA_BANK}\n#include <stdint.h>\n"
        "const uint8_t source_bsp_1[]={\n"+"\n".join(rows)+"\n};\n")


def write_source_bsp(wad, engine: Path) -> dict:
    """Opt-in importer entry; schema1's entry remains unchanged."""
    index = next(i for i, (label, _) in enumerate(wad.lumps) if label == "E1M1")
    blob, report = compile_optimized_map(dict(wad.lumps[index+1:index+11]), "E1M1")
    write_compiled(blob, report, engine)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wad", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--map", default="E1M1")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--engine", type=Path, default=Path(__file__).resolve().parents[1]/"plugins/phobos/engine")
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    wad_sha, maps = source_bsp.read_maps(args.wad)
    blob, report = compile_optimized_map(maps[args.map], args.map)
    report.update(wad_sha256=wad_sha, allocated_bank=source_bsp.DATA_BANK,
                  descriptor=dict(bank=206,pointer=0xc000))
    if args.write:
        write_compiled(blob, report, args.engine)
    if args.binary:
        args.binary.parent.mkdir(parents=True, exist_ok=True)
        args.binary.write_bytes(blob)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(dict(report=str(args.report), bytes=len(blob), sha256=report["sha256"])))


if __name__ == "__main__":
    main()
