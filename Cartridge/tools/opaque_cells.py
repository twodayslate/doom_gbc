"""Finite original walls for conservative refinement of solid grid cells.

Open and solid cells within three world units of an irregular wall or finite
aligned endpoint receive records. Every edge touching that expanded cell is
retained. An oversized list keeps the native fallback. Bounds round outward;
the source plane is exact.
Four spare three-bit bound fields retain the actual source finish descriptor.
"""
import argparse
import contextlib
import io
import json
import math
import struct
from fractions import Fraction
from pathlib import Path

# Verified unoccupied upper data banks. Rom's pointer bit15 selects bank bit8.
DATA_BANKS = (tuple(range(305, 320))+tuple(range(395, 400))+
              tuple(range(405, 416))+tuple(range(485, 492))+(494, 495))
MAX_EDGES = 6
BOUND_MASK = 31
BOUND_BIAS = 3
DESCRIPTOR_BYTES = 4


def opaque_candidate_footprint(level):
    """Decode exactly the cells the renderer may temporarily mark253.

    Portal import and finite-wall import must share this footprint. A cell
    need not be solid in the ordinary raster to stop the refined marcher.
    """
    cells = set()
    for index, block in enumerate(level['blocks']):
        if block is None:
            continue
        bx, by = index % level['width'], index // level['width']
        for y in range(8):
            mask = block[2*y]
            cells.update((bx*8+x, by*8+y) for x in range(8) if mask & (1 << x))
    return cells


def collect_opaque_descriptors(chunks, vertices, canonical, names, heights, pier_id):
    """Return identical-finish aliases without merging finite wall geometry."""
    from performance_art import surface_material_helpers
    from wad import name
    sides = list(struct.iter_unpack('<hh8s8s8sH', chunks['SIDEDEFS']))
    sectors = list(struct.iter_unpack('<hh8s8shhh', chunks['SECTORS']))
    _, material, anchor = surface_material_helpers(chunks, vertices, names, pier_id)
    descriptors, source_ids, shared, descriptor_lines = [], {}, {}, []
    for index, (a, b, flags, _special, _tag, right, left) in enumerate(
            struct.iter_unpack('<7H', chunks['LINEDEFS'])):
        if left != 65535 or right == 65535 or vertices[a] == vertices[b]:
            continue
        side = sides[right]
        near, texture = side[-1], name(side[4])
        axis = abs(vertices[b][1]-vertices[a][1]) > abs(vertices[b][0]-vertices[a][0])
        # One-sided middle walls peg to the ceiling, or to floor+texture
        # height when DONTPEGBOTTOM is set. Preserve authored sub-eight V.
        control = 0 if flags & 16 else 1
        base = side[1] + (sectors[near][control] & 7)
        if not control and texture in heights:
            base += heights[texture]
        if texture in names and (control or texture in heights):
            finish = material(texture, near, right, 65535)
            encoded = anchor(texture, near, base, right, axis)
        else:
            finish, encoded = 255, 0  # Geometry still blocks; art falls back.
        row = bytes((int(canonical[near]), finish, encoded, control))
        if row not in shared:
            shared[row] = len(descriptors)
            descriptors.append(row)
            descriptor_lines.append([])
        source_ids[index] = shared[row]
        descriptor_lines[shared[row]].append(index)
    if len(descriptors) > 4096:
        raise ValueError('Opaque source descriptors exceed twelve-bit IDs')
    return dict(source_ids=source_ids, records=descriptors, lines=descriptor_lines)


def clipped_segment(a, b, left, top, size=16):
    lo, hi = Fraction(0), Fraction(1)
    dx, dy = b[0]-a[0], b[1]-a[1]
    for p, q in ((-dx, a[0]-left), (dx, left+size-a[0]),
                 (-dy, a[1]-top), (dy, top+size-a[1])):
        if not p:
            if q < 0:
                return None
        elif p < 0:
            lo = max(lo, Fraction(q, p))
        else:
            hi = min(hi, Fraction(q, p))
        if lo > hi:
            return None
    return ((a[0]+lo*dx-left, a[1]+lo*dy-top),
            (a[0]+hi*dx-left, a[1]+hi*dy-top))


def collect_opaque_cells(chunks, vertices, grid, surfaces=None):
    height, width = grid.shape
    assert width % 8 == height % 8 == 0
    cells, source_lines, ambiguous = {}, {}, set()
    for index, (a, b, _flags, _special, _tag, right, left) in enumerate(
            struct.iter_unpack('<7H', chunks['LINEDEFS'])):
        if left != 65535 or right == 65535:
            continue
        a, b = vertices[a], vertices[b]
        dx, dy = b[0]-a[0], b[1]-a[1]
        divisor = math.gcd(dx, dy)
        if not divisor:
            continue
        nx, ny = -dy//divisor, dx//divisor
        for cy in range(max(0, (min(a[1], b[1])-BOUND_BIAS-1)//16),
                        min(height-1, (max(a[1], b[1])+BOUND_BIAS)//16)+1):
            for cx in range(max(0, (min(a[0], b[0])-BOUND_BIAS-1)//16),
                            min(width-1, (max(a[0], b[0])+BOUND_BIAS)//16)+1):
                clipped = clipped_segment(a, b, cx*16-BOUND_BIAS,
                                          cy*16-BOUND_BIAS, 16+2*BOUND_BIAS)
                if clipped is None:
                    continue
                (ax, ay), (bx, by) = clipped
                c = nx*(a[0]-cx*16)+ny*(a[1]-cy*16)
                assert all(-32768 <= v <= 32767 for v in (nx, ny, c))
                bounds = (math.floor(min(ax, bx)), math.ceil(max(ax, bx)),
                          math.floor(min(ay, by)), math.ceil(max(ay, by)))
                assert all(0 <= v <= 16+2*BOUND_BIAS for v in bounds)
                descriptor = surfaces['source_ids'][index] if surfaces else 0
                packed_bounds = [value | (((descriptor >> (3*i)) & 7) << 5)
                                 for i, value in enumerate(bounds)]
                record = struct.pack('<hhh4B', nx, ny, c, *packed_bounds)
                cells.setdefault((cx, cy), set()).add(record)
                source_lines.setdefault((cx, cy), set()).add(index)
                # An aligned wall interior fills its native solid footprint,
                # but its finite endpoint can border an open portal inside
                # that same cell. Closed bounds retain both cells adjacent
                # to an endpoint on a cell boundary.
                endpoint = any(cx*16-BOUND_BIAS <= p[0] <= cx*16+16+BOUND_BIAS and
                               cy*16-BOUND_BIAS <= p[1] <= cy*16+16+BOUND_BIAS
                               for p in (a, b))
                if dx and dy or (a[0] % 16 if not dx else a[1] % 16) or endpoint:
                    ambiguous.add((cx, cy))
    # A complete grid-aligned wall interior has no open fraction inside its
    # cell. Refine irregular/unaligned edges and finite aligned endpoints,
    # including their three-unit phase halo. Keep every segment intersecting
    # the expanded cell so one exact query covers the complete footprint.
    aligned_only = len(cells)-len(ambiguous)
    cells = {cell: records for cell, records in cells.items() if cell in ambiguous}
    blocks, overflow = [], []
    for by in range(height//8):
        for bx in range(width//8):
            selected = [cells.get((bx*8+x, by*8+y), ()) for y in range(8) for x in range(8)]
            present = [bool(edges) for edges in selected]
            payload, offsets, shared = bytearray(16+2*sum(present)), [], {}
            prefix = 0
            for y in range(8):
                payload[2*y] = sum(int(present[y*8+x]) << x for x in range(8))
                payload[2*y+1] = prefix
                for x in range(8):
                    cell = bx*8+x, by*8+y
                    edges = cells.get(cell, ())
                    if not edges:
                        continue
                    if len(edges) > MAX_EDGES:
                        overflow.append(dict(cell=list(cell), edges=len(edges),
                                             source_lines=sorted(source_lines[cell])))
                        # An open native cell can contain a wall too. Retain
                        # an explicit terminal marker rather than claiming
                        # its oversized finite list is absent or complete.
                        record = b'\xff'
                    else:
                        record = bytes([len(edges)])+b''.join(sorted(edges))
                    if record not in shared:
                        shared[record] = len(payload)
                        payload.extend(record)
                    offsets.append(shared[record])
                    prefix += 1
            if shared:
                struct.pack_into('<'+'H'*len(offsets), payload, 16, *offsets)
                blocks.append(bytes(payload))
            else:
                blocks.append(None)
    return dict(width=width//8, height=height//8, blocks=blocks,
                candidate_cells=len(cells), overflow=overflow,
                aligned_only_cells=aligned_only,
                descriptors=surfaces['records'] if surfaces else [],
                descriptor_lines=surfaces['lines'] if surfaces else [],
                open_candidate_cells=sum(int(grid[y, x] != 255) for x, y in cells),
                max_edges=max(map(len, cells.values()), default=0),
                max_normal=max((max(abs(v) for v in struct.unpack('<hhh4B', r)[:2])
                                for records in cells.values() for r in records), default=0))


def write_opaque_cells(levels, root):
    root = Path(root)
    pages, shared = [], {}
    def place(raw):
        if raw in shared:
            return shared[raw]
        assert len(raw) <= 16384
        for page, data in enumerate(pages):
            if len(data)+len(raw) <= 16384:
                break
        else:
            page = len(pages)
            pages.append(bytearray())
        assert page < len(DATA_BANKS), 'Opaque data exhausted reserved banks'
        offset = len(pages[page])
        pages[page].extend(raw)
        result = DATA_BANKS[page]-256, 0xc000+offset
        shared[raw] = result
        return result
    directories, descriptor_refs, descriptor_counts, metadata = [], [], [], []
    arithmetic = []
    for mission, level in enumerate(levels, 1):
        planes = set()
        for raw in level['blocks']:
            if not raw:
                continue
            for row in range(8):
                mask, prefix = raw[2*row:2*row+2]
                for x in range(8):
                    if not (mask >> x) & 1:
                        continue
                    rank = prefix+(mask & ((1 << x)-1)).bit_count()
                    offset = struct.unpack_from('<H', raw, 16+2*rank)[0]
                    count = raw[offset]
                    if count == 255:
                        continue
                    for index in range(count):
                        planes.add(struct.unpack_from('<hhh', raw, offset+1+10*index))
        arithmetic.append(dict(
            max_abs_nx=max((abs(x) for x, y, c in planes), default=0),
            max_abs_ny=max((abs(y) for x, y, c in planes), default=0),
            max_abs_c=max((abs(c) for x, y, c in planes), default=0),
            max_normal_l1=max((abs(x)+abs(y) for x, y, c in planes), default=0)))
        refs = [place(block) if block else (0, 0) for block in level['blocks']]
        directory = b''.join(struct.pack('<BH', *ref) for ref in refs)
        directories.append(place(directory))
        descriptors = b''.join(level.get('descriptors', []))
        if len(descriptors) % DESCRIPTOR_BYTES or len(descriptors) > 4096*DESCRIPTOR_BYTES:
            raise ValueError('Invalid opaque source descriptor table')
        descriptor_refs.append(place(descriptors) if descriptors else (0, 0))
        descriptor_counts.append(len(descriptors)//DESCRIPTOR_BYTES)
        metadata.append({k: v for k, v in level.items() if k not in ('blocks', 'descriptors', 'descriptor_lines')} | dict(
            mission=mission, populated_blocks=sum(b is not None for b in level['blocks']),
            directory=directories[-1], descriptor_count=descriptor_counts[-1],
            descriptor_table=descriptor_refs[-1], arithmetic=arithmetic[-1]))
    for index, data in enumerate(pages):
        rows = ',\n'.join(','.join(map(str, data[i:i+32])) for i in range(0, len(data), 32))
        (root/f'src/data/opaque_cell_data{index}.c').write_text(
            f'#pragma bank {DATA_BANKS[index]}\n#include <stdint.h>\n'
            f'const uint8_t opaque_cell_data{index}[]={{\n{rows}\n}};\n')
    for path in (root/'src/data').glob('opaque_cell_data*.c'):
        if int(path.stem.removeprefix('opaque_cell_data')) >= len(pages):
            path.unlink()
    rows = ',\n'.join(f'{{{bank},(const uint8_t *)0x{address:04x}}}' for bank, address in directories)
    descriptor_rows = ',\n'.join(f'{{{bank},(const uint8_t *)0x{address:04x}}}' for bank, address in descriptor_refs)
    maximums = {key: max(row[key] for row in arithmetic) for key in arithmetic[0]}
    (root/'include/opaque_cells.inc').write_text(
        '/* Original finite opaque edges; generated by tools/opaque_cells.py. */\n'
        f'#define OPAQUE_CELL_MAX_EDGES {MAX_EDGES}u\n'
        f'#define OPAQUE_CELL_DATA_PAGES {len(pages)}u\n'
        '#define OPAQUE_CELL_COMPACT_ROWS 1u\n'
        f'#define OPAQUE_CELL_BOUND_MASK {BOUND_MASK}u\n'
        f'#define OPAQUE_CELL_BOUND_BIAS {BOUND_BIAS}u\n'
        f'#define OPAQUE_DESCRIPTOR_BYTES {DESCRIPTOR_BYTES}u\n'
        f'#define OPAQUE_CELL_MAX_NORMAL_X {maximums["max_abs_nx"]}u\n'
        f'#define OPAQUE_CELL_MAX_NORMAL_Y {maximums["max_abs_ny"]}u\n'
        f'#define OPAQUE_CELL_MAX_PLANE_C {maximums["max_abs_c"]}u\n'
        f'#define OPAQUE_CELL_MAX_NORMAL_L1 {maximums["max_normal_l1"]}u\n'
        'static const Rom opaque_cell_maps[9]={\n'+rows+'\n};\n'
        'static const Rom opaque_cell_descriptors[9]={\n'+descriptor_rows+'\n};\n'
        'static const uint16_t opaque_descriptor_counts[9]={'+','.join(map(str, descriptor_counts))+'};\n')
    return dict(maps=metadata, arithmetic=maximums, bytes=sum(map(len, pages)),
                pages=[dict(bank=DATA_BANKS[i], bytes=len(p)) for i, p in enumerate(pages)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--engine', type=Path, default=Path(__file__).resolve().parents[1]/'plugins/phobos/engine')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    from import_episode import Banks, mapdata
    from wad import Wad
    levels = []
    with contextlib.redirect_stdout(io.StringIO()):
        wad, output = Wad(args.wad), Banks()
        for number in range(1, 10):
            mapdata(wad, number, output, opaque_cells=levels)
    report = write_opaque_cells(levels, args.engine)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(bytes=report['bytes'], pages=report['pages'],
                         cells=sum(l['candidate_cells'] for l in levels),
                         overflow=sum(len(l['overflow']) for l in levels))))
