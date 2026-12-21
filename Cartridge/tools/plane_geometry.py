"""Retain original portal edges for the renderer's shared plane intersections.

The ordinary grid marcher already knows how to compare live sector heights.
This table supplies the original line when that boundary is diagonal or falls
between its sixteen-unit grid crossings. No texture names select geometry.
"""

import math
import struct
from pathlib import Path


PHYSICAL_BANK = 511
MAP_BYTES = 10
RECORD_BYTES = 12
REFERENCE_BYTES = 1
INDEX_CACHE_BYTES = 640
DIRECTORY_SHIFT = 5
FACE_COMPAT_BYTES = 32
MANUAL_DOORS = {1, 26, 27, 28, 31, 32, 33, 34, 117, 118}


def rise_finish_profiles(chunks, canonical=None):
    """Prove when another front may supply a raised sector's wall material.

    A raster ray can visit a low sliver which the original ray misses. Its
    cached wall descriptor can still describe the real front of the same
    raised sector, but only if every incoming rise uses the same textures,
    texture offsets and vertical anchors. Geometry alone cannot prove that.
    Moving, masked and special boundaries deliberately do not qualify.
    """
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
    from performance_art import surface_anchor_byte, square_piers
    vertices = list(struct.iter_unpack('<hh', chunks.get('VERTEXES', b'')))
    piers = square_piers(lines, vertices, sides) if vertices else set()
    pier_rooms = {sides[i][-1] for i in piers}
    switch_rooms = {s[-1] for s in sides if s[4].rstrip(b'\0') == b'SW1STRTN'}
    aliases = list(range(len(sectors))) if canonical is None else list(map(int, canonical))
    moving = {i for i, sector in enumerate(sectors) if sector[6]}
    for _a, _b, _flags, special, _tag, right, left in lines:
        if special and left != 65535:
            moving.update((sides[right][-1], sides[left][-1]))
    keys, fronts, shades, anchors, unsafe, dual_faces = {}, {}, {}, {}, set(), set()
    for a, b, flags, special, _tag, right, left in lines:
        if left == 65535:
            continue
        for front, back in ((right, left), (left, right)):
            side = sides[front]
            near, far = side[-1], sides[back][-1]
            if sectors[near][0] >= sectors[far][0] or aliases[near] == aliases[far]:
                continue
            owner = aliases[far]
            if sectors[near][1] > sectors[far][1]:
                dual_faces.add(owner)
            if (near in moving or far in moving or special or
                    side[4].rstrip(b"\0") != b"-" or side[3].rstrip(b"\0") == b"-"):
                unsafe.add(owner)
            # The lower unpegged anchor uses the front ceiling. Include it
            # conservatively for both upper and lower wall descriptors.
            material = side[3].rstrip(b'\0').decode('ascii')
            # The native atlas also distinguishes these authored finishes.
            # Sharing a WAD texture name alone does not prove the descriptor.
            family = (material == 'STARTAN1' and near in switch_rooms,
                      material == 'STARG3' and sectors[near][4] >= 160,
                      material == 'STARTAN3' and near in pier_rooms and sectors[near][4] >= 192,
                      material == 'STEP1' and sectors[near][2].rstrip(b'\0') == b'FLAT14'
                      and sectors[far][2].rstrip(b'\0') == b'FLAT14')
            key = (*side[:5], flags & 24, sectors[near][1], family)
            keys.setdefault(owner, set()).add(key)
            fronts.setdefault(owner, set()).add(aliases[near])
            def encode(v, axis):
                return surface_anchor_byte(material, sectors[near], v, axis,
                    pier=front in piers, lit_pier_room=near in pier_rooms)
            shades.setdefault(owner, set()).add(tuple(encode(0, axis) >> 7 for axis in (False, True)))
            anchor = None
            if vertices:
                axis = abs(vertices[b][1]-vertices[a][1]) > abs(vertices[b][0]-vertices[a][0])
                v = sectors[near][1] if flags & 16 else sectors[far][0]
                anchor = encode(v+side[1], axis)
            anchors.setdefault((aliases[near], owner), set()).add(anchor)
    eligible, overrides = set(), []
    for owner, finishes in keys.items():
        if len(finishes) != 1 or len(fronts[owner]) < 2 or owner in unsafe:
            continue
        if len(shades[owner]) > 1:
            # One working-hit annotation cannot override both wall halves.
            # Keep a mixed-shade upper+lower portal on its original path.
            if owner in dual_faces:
                continue
            pairs = [(near, values) for (near, far), values in anchors.items() if far == owner]
            if any(len(values) != 1 or None in values for _near, values in pairs):
                continue
            overrides.extend((near, owner, next(iter(values))) for near, values in pairs)
        eligible.add(owner)
    return eligible, sorted(overrides)


def compatible_rise_sectors(chunks, canonical=None):
    return rise_finish_profiles(chunks, canonical)[0]


def ceiling_finish_profiles(chunks, canonical=None, texture_heights=None):
    """Prove matching upper finishes without conflating lower-wall art.

    Upper V anchoring uses the front ceiling or back ceiling plus texture
    height. DONTPEGTOP matters; DONTPEGBOTTOM and the lower texture do not.
    Mixed upper pegging needs a unique source anchor per canonical pair.
    Texture heights are IWAD metadata, never a guessed texture-name rule.
    """
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
    aliases = list(range(len(sectors))) if canonical is None else list(map(int, canonical))
    from performance_art import surface_anchor_byte, square_piers
    vertices = list(struct.iter_unpack('<hh', chunks.get('VERTEXES', b'')))
    piers = square_piers(lines, vertices, sides) if vertices else set()
    pier_rooms = {sides[i][-1] for i in piers}
    moving = {i for i, sector in enumerate(sectors) if sector[6]}
    for _a, _b, _flags, special, _tag, _right, left in lines:
        if special in MANUAL_DOORS and left != 65535:
            moving.add(sides[left][-1])
    keys, fronts, pegging, anchors, unsafe = {}, {}, {}, {}, set()
    for a, b, flags, special, _tag, right, left in lines:
        if left == 65535:
            continue
        for front, back in ((right, left), (left, right)):
            side = sides[front]
            near, far = side[-1], sides[back][-1]
            if sectors[near][1] <= sectors[far][1] or aliases[near] == aliases[far]:
                continue
            owner = aliases[far]
            if (far in moving or (near in moving and flags & 8) or special or
                    side[4].rstrip(b"\0") != b"-" or side[2].rstrip(b"\0") == b"-"):
                unsafe.add(owner)
            # Floor movers do not change an upper texture anchored to the
            # static far ceiling. Runtime projection still reads live heights.
            key = (*side[:3], sectors[near][1])
            keys.setdefault(owner, set()).add(key)
            fronts.setdefault(owner, set()).add(aliases[near])
            material = side[2].rstrip(b"\0").decode("ascii")
            def encode(v, axis):
                return surface_anchor_byte(material, sectors[near], v, axis,
                    pier=front in piers, lit_pier_room=near in pier_rooms)
            shade_style = (encode(0, False) >> 7, encode(0, True) >> 7)
            pegging.setdefault(owner, set()).add((flags & 8, shade_style))
            height = None if texture_heights is None else texture_heights.get(material)
            anchor = None
            if flags & 8:
                anchor = (sectors[near][1]+side[1]) & 127
            elif height is not None:
                anchor = (sectors[far][1]+height+side[1]) & 127
            if anchor is not None:
                axis = abs(vertices[b][1]-vertices[a][1]) > abs(vertices[b][0]-vertices[a][0]) if vertices else False
                anchor = encode(anchor, axis)
            anchors.setdefault((aliases[near], owner), set()).add(anchor)
    eligible, overrides = set(), []
    for owner, finishes in keys.items():
        if len(finishes) != 1 or len(fronts[owner]) < 2 or owner in unsafe:
            continue
        pairs = [(near, values) for (near, far), values in anchors.items() if far == owner]
        if len(pegging[owner]) > 1:
            if any(len(values) != 1 or None in values for _near, values in pairs):
                continue
            # A family may share art but use different upper V anchors. Keep
            # each actual source anchor; borrowing the phantom pair is unsafe.
            overrides.extend((near, owner, next(iter(values))) for near, values in pairs)
        eligible.add(owner)
    return eligible, sorted(overrides)


def compatible_ceiling_sectors(chunks, canonical=None):
    return ceiling_finish_profiles(chunks, canonical)[0]


def collect_edges(chunks, vertices, canonical=None, texture_heights=None, grid=None,
                  opaque_candidates=(), native_sectors=None, moving_sectors=()):
    """Collect one map after its grid sector aliases have been calculated.

    Vertices must use the same positive-native coordinate frame as mapdata.
    Sector aliases come directly from mapdata, not a duplicate approximation
    of its merge rules. Independently moving sectors retain their own IDs.
    """
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    lines = list(struct.iter_unpack("<7H", chunks["LINEDEFS"]))
    aliases = list(range(len(sectors))) if canonical is None else list(map(int, canonical))
    assert len(aliases) >= len(sectors)

    # Tags include lifts, crushers, stair roots, boss-triggered floors and
    # lighting actions. The latter are intentionally conservative candidates.
    # Untagged manual doors are addressed through the original back sector.
    moving = {i for i, sector in enumerate(sectors) if sector[6]}
    moving.update(map(int, moving_sectors))
    for _a, _b, _flags, special, _tag, _right, left in lines:
        if special in MANUAL_DOORS and left != 65535:
            moving.add(sides[left][-1])

    # A native stream may cross an aligned and an irregular part of the same
    # sector pair. Once the exact projector owns that pair, retain every
    # original segment so replacing its grid crossings cannot lose a side.
    selected_pairs = set()
    for index, (a, b, _flags, special, _tag, right, left) in enumerate(lines):
        if left == 65535:
            continue
        source_front, source_back = sides[right][-1], sides[left][-1]
        if source_front == source_back:
            continue
        front, back = aliases[source_front], aliases[source_back]
        if front == back:
            # The base importer has proved the rendered planes equivalent.
            continue
        ax, ay = vertices[a]
        bx, by = vertices[b]
        dx, dy = bx-ax, by-ay
        if not dx and not dy:
            continue
        if not (dx and dy or (ax if not dx else ay) % 16):
            # Axis-aligned grid boundaries already have an exact intersection.
            continue
        near, far = sectors[source_front], sectors[source_back]
        if (near[:5] == far[:5] and source_front not in moving
                and source_back not in moving and not special):
            continue
        selected_pairs.add(tuple(sorted((front, back))))

    # At a junction the cell raster can temporarily visit a third sector.
    # Replacing only one side of that junction would remove its grid exit
    # without supplying the aligned source edge the ray actually crosses.
    # Include every eligible pair incident to the selected segments' vertices,
    # then retain complete pairs below. This is a one-hop topology closure,
    # independent of the camera, floor material or map/object identity.
    vertices_at_junctions = {
        vertex
        for a, b, _flags, _special, _tag, right, left in lines
        if left != 65535 and tuple(sorted((aliases[sides[right][-1]],
                                          aliases[sides[left][-1]]))) in selected_pairs
        for vertex in (a, b)
    }
    junction_pairs = set()
    for a, b, _flags, special, _tag, right, left in lines:
        if left == 65535 or not ({a, b} & vertices_at_junctions):
            continue
        source_front, source_back = sides[right][-1], sides[left][-1]
        front, back = aliases[source_front], aliases[source_back]
        if front == back:
            continue
        near, far = sectors[source_front], sectors[source_back]
        if (near[:5] == far[:5] and source_front not in moving
                and source_back not in moving and not special):
            continue
        junction_pairs.add(tuple(sorted((front, back))))
    selected_pairs.update(junction_pairs)

    # A live door, propagated stair or donut ring can eventually share its
    # neighbour's floor/ceiling/paving, disappearing from both native streams.
    # Mapdata supplies the actual independently operated sectors; destination
    # neighbours alone do not become movers. Keep complete incident pairs.
    for _a, _b, _flags, _special, _tag, right, left in lines:
        if left == 65535:
            continue
        source_front, source_back = sides[right][-1], sides[left][-1]
        front, back = aliases[source_front], aliases[source_back]
        if front != back and (source_front in moving or source_back in moving):
            selected_pairs.add(tuple(sorted((front, back))))

    # A finite, aligned portal may enter a refined candidate before the grid
    # emits its ownership change. Candidates include open raster cells, and
    # equal-height/light/material/sky transitions still carry connectivity.
    # Keep complete pairs without broadening the one-hop closure above.
    opaque_candidates = set(opaque_candidates)
    if grid is not None:
        for a, b, _flags, _special, _tag, right, left in lines:
            if left == 65535:
                continue
            source_front, source_back = sides[right][-1], sides[left][-1]
            front, back = aliases[source_front], aliases[source_back]
            if front == back:
                continue
            ax, ay = vertices[a]
            bx, by = vertices[b]
            if ax == bx and ay == by:
                continue
            if (ax != bx and ay != by) or (ax if ax == bx else ay) % 16:
                continue
            horizontal = ay == by
            fixed = (ay if horizontal else ax)//16
            low, high = sorted((ax if horizontal else ay, bx if horizontal else by))
            extent = grid.shape[1 if horizontal else 0]
            # Closed cells also retain an endpoint lying exactly on a jamb.
            for along in range(max(0, (low-1)//16), min(extent-1, high//16)+1):
                adjacent = [(along, side) if horizontal else (side, along)
                            for side in (fixed-1, fixed)]
                adjacent = [(x, y) for x, y in adjacent
                            if 0 <= x < grid.shape[1] and 0 <= y < grid.shape[0]]
                if any((x, y) in opaque_candidates or grid[y, x] == 255
                       for x, y in adjacent):
                    selected_pairs.add(tuple(sorted((front, back))))
                    break

    # The native height stream omits identical planes; the floor stream also
    # omits equal paving in textured mode. Original light, mover and semantic
    # differences can nevertheless retain distinct canonical owners. Such a
    # portal needs a finite connectivity event even away from candidate cells.
    if native_sectors is not None:
        rows = list(struct.iter_unpack('<bbbBBBBB', native_sectors))
        assert len(rows) == len(sectors)
        def native_plane_key(owner):
            row = rows[owner]
            return row[0], row[1], row[3] & 2, (row[5] << 4) & 0x70
        for _a, _b, _flags, _special, _tag, right, left in lines:
            if left == 65535:
                continue
            front, back = aliases[sides[right][-1]], aliases[sides[left][-1]]
            if front != back and native_plane_key(front) == native_plane_key(back):
                selected_pairs.add(tuple(sorted((front, back))))

    edges, source_lines = [], []
    for index, (a, b, _flags, _special, _tag, right, left) in enumerate(lines):
        if left == 65535:
            continue
        front, back = aliases[sides[right][-1]], aliases[sides[left][-1]]
        if tuple(sorted((front, back))) not in selected_pairs:
            continue
        ax, ay = vertices[a]
        bx, by = vertices[b]
        dx, dy = bx-ax, by-ay
        if not dx and not dy:
            continue
        divisor = math.gcd(dx, dy)
        nx, ny = -dy//divisor, dx//divisor
        assert -128 <= nx <= 127 and -128 <= ny <= 127, (index, nx, ny)
        assert all(0 <= c <= 32767 for c in (ax, ay, bx, by))
        assert 0 <= front < len(sectors) and 0 <= back < len(sectors)
        edges.append((ax, ay, bx, by, nx, ny, front, back))
        source_lines.append(index)
    lower_owners, lower_anchors = rise_finish_profiles(chunks, aliases)
    upper_owners, upper_anchors = ceiling_finish_profiles(chunks, aliases, texture_heights)
    return {"sectors": len(sectors), "edges": edges, "source_lines": source_lines,
            "compatible_rise_sectors": sorted(lower_owners), "lower_anchors": lower_anchors,
            "compatible_ceiling_sectors": sorted(upper_owners),
            "upper_anchors": upper_anchors}


def build_plane_geometry(levels):
    """Pack one MBC5 data bank and return its bytes and reviewable metadata.

    Each map has a ten-byte header followed by independent tables. Sector
    directory entries are byte offsets relative to that map's reference table.
    Each near sector has a sorted, deduplicated list of far-sector bytes.
    The directory and pair lists fit in a 640-byte SRAM cache. They only
    answer pair ownership; the projector reads source segments in order.
    """
    assert len(levels) == 9
    data = bytearray(MAP_BYTES*len(levels))
    metadata = []
    for mission, level in enumerate(levels):
        count, sectors = len(level["edges"]), level["sectors"]
        assert sectors <= 255 and count < 65535
        refs = [set() for _ in range(sectors)]
        for edge in level["edges"]:
            front, back = edge[-2:]
            refs[front].add(back)
            refs[back].add(front)
        sector_index = len(data)
        offsets, size = [], 0
        for row in refs:
            offsets.append(size)
            size += len(row)*REFERENCE_BYTES
        offsets.append(size)
        # O(1) pair lookup without expanding the fixed 640-byte cache.
        # Every32 sectors share a u16 base; per-sector offsets are u8.
        # The sentinel belongs to the next chunk when sectors is a multiple
        # of32, so both start/end use exactly the same lookup formula.
        bases = offsets[::1 << DIRECTORY_SHIFT]
        relative = [value-bases[index >> DIRECTORY_SHIFT]
                    for index, value in enumerate(offsets)]
        if any(value > 255 for value in relative):
            raise ValueError('Plane directory chunk exceeds one-byte offsets')
        data.extend(struct.pack("<"+"H"*len(bases), *bases))
        data.extend(bytes(relative))
        reference_offset = len(data)
        boundary_offset = reference_offset + size
        assert boundary_offset-sector_index <= INDEX_CACHE_BYTES
        for row in refs:
            data.extend(bytes(sorted(row)))
        assert len(data) == boundary_offset
        for edge in level["edges"]:
            data.extend(struct.pack("<4h2b2B", *edge))
        entry = (sector_index, reference_offset, boundary_offset, count, sectors)
        struct.pack_into("<5H", data, mission*MAP_BYTES, *entry)
        metadata.append({
            "mission": mission+1, "sector_index": sector_index,
            "references": reference_offset, "boundaries": boundary_offset,
            "count": count, "sectors": sectors,
            "references_count": sum(map(len, refs)),
            "directory_chunk_count": len(bases),
            "maximum_chunk_references": max(relative, default=0),
            "index_cache_bytes": boundary_offset-sector_index,
            "boundary_bytes": count*RECORD_BYTES,
            "maximum_sector_degree": max(map(len, refs), default=0),
            "source_lines": list(level["source_lines"]),
        })
    # Keep all map/segment offsets stable. Small conservative material guards
    # follow the geometry and are loaded once per prepared view.
    compat_start = len(data)
    for field, offset_field in (("compatible_rise_sectors", "face_compat_offset"),
                                ("compatible_ceiling_sectors", "ceil_compat_offset")):
        for level, record in zip(levels, metadata):
            bitmap = bytearray(FACE_COMPAT_BYTES)
            owners = level.get(field, ())
            for owner in owners:
                assert 0 <= owner < level["sectors"]
                bitmap[owner >> 3] |= 1 << (owner & 7)
            record[offset_field] = len(data)
            record[field] = list(owners)
            data.extend(bitmap)
    assert len(data) == compat_start + 18*FACE_COMPAT_BYTES
    if len(data) > 16384:
        raise ValueError(("plane geometry exceeds bank", len(data), 16384))
    validate_plane_geometry(data)
    return bytes(data), metadata


def validate_plane_geometry(data):
    """Check offsets and exact, sorted, bidirectional pair ownership."""
    geometry_end = MAP_BYTES*9
    for mission in range(9):
        directory, refs, records, count, sectors = struct.unpack_from("<5H", data, mission*MAP_BYTES)
        assert MAP_BYTES*9 <= directory < refs <= records <= len(data)
        chunks = (sectors >> DIRECTORY_SHIFT)+1
        assert directory+chunks*2+sectors+1 == refs
        assert records+count*RECORD_BYTES <= len(data)
        geometry_end = max(geometry_end, records+count*RECORD_BYTES)
        assert count < 65535
        assert records-directory <= INDEX_CACHE_BYTES
        record_pairs = set()
        for index in range(count):
            front, back = struct.unpack_from("<BB", data, records+index*RECORD_BYTES+10)
            assert front < sectors and back < sectors and front != back
            record_pairs.update(((front, back), (back, front)))
        owners = set()
        bases = struct.unpack_from("<"+"H"*chunks, data, directory)
        relative = data[directory+chunks*2:refs]
        offsets = [bases[index >> DIRECTORY_SHIFT]+value
                   for index, value in enumerate(relative)]
        assert all(relative[index] == 0 for index in range(0, sectors+1, 1 << DIRECTORY_SHIFT))
        assert offsets[0] == 0 and refs+offsets[-1] == records
        for near, (start, end) in enumerate(zip(offsets, offsets[1:])):
            assert 0 <= start <= end and (end-start) % REFERENCE_BYTES == 0
            previous = -1
            for offset in range(refs+start, refs+end, REFERENCE_BYTES):
                far = data[offset]
                assert 0 <= far < sectors and far != near
                assert far > previous
                previous = far
                assert (near, far) in record_pairs
                owners.add((near, far))
        assert owners == record_pairs
    assert len(data) == geometry_end + 18*FACE_COMPAT_BYTES
    for group in range(2):
        for mission in range(9):
            sectors = struct.unpack_from("<H", data, mission*MAP_BYTES+8)[0]
            start = geometry_end + (group*9+mission)*FACE_COMPAT_BYTES
            for sector in range(sectors, 256):
                assert not data[start+(sector >> 3)] & (1 << (sector & 7))


def plane_geometry(levels):
    from plane_data import pack_map_payloads
    maps = [build_plane_map(level)[0] for level in levels]
    data, _auxiliary, refs = pack_map_payloads(maps, PHYSICAL_BANK)
    rows = [",".join(map(str, data[i:i+32])) for i in range(0, len(data), 32)]
    return ("/* Generated original portal edges, indexed by canonical near sector. */\n"
            "#ifdef PLANE_GEOMETRY_FAR\n"
            "const uint8_t plane_geometry_data[]={\n"+",\n".join(rows)+"\n};\n"
            "#else\n"
            "#ifndef PLANE_GEOMETRY_H\n#define PLANE_GEOMETRY_H\n"
            f"#define PLANE_GEOMETRY_PHYSICAL_BANK {PHYSICAL_BANK}u\n"
            f"#define PLANE_GEOMETRY_DATA_SIZE {len(data)}u\n"
            f"#define PLANE_GEOMETRY_MAP_BYTES {MAP_BYTES}u\n"
            f"#define PLANE_GEOMETRY_RECORD_BYTES {RECORD_BYTES}u\n"
            f"#define PLANE_GEOMETRY_REFERENCE_BYTES {REFERENCE_BYTES}u\n"
            f"#define PLANE_GEOMETRY_INDEX_CACHE_BYTES {INDEX_CACHE_BYTES}u\n"
            f"#define PLANE_GEOMETRY_DIRECTORY_SHIFT {DIRECTORY_SHIFT}u\n"
            f"#define PLANE_GEOMETRY_FACE_COMPAT_BYTES {FACE_COMPAT_BYTES}u\n"
            f"#define PLANE_GEOMETRY_CEIL_COMPAT_BYTES {FACE_COMPAT_BYTES}u\n"
            "typedef struct { uint16_t sector_index, references, boundaries, count, sectors; } PlaneMap;\n"
            "typedef struct { int16_t ax,ay,bx,by; int8_t nx,ny; uint8_t front,back; } PlaneBoundary;\n"
            "typedef char PlaneMapSize[(sizeof(PlaneMap)==10) ? 1 : -1];\n"
            "typedef char PlaneBoundarySize[(sizeof(PlaneBoundary)==12) ? 1 : -1];\n"
            "static const Rom plane_geometry_maps[9]={\n"+
            ',\n'.join(f'{{{bank},(const uint8_t *)0x{address:04x}}}' for bank, address in refs)+
            "\n};\n"
            "#endif\n#endif\n")


def build_plane_map(level):
    """Reuse the checked pair codec, then rebase one self-contained map."""
    empty = {'sectors': 0, 'edges': [], 'source_lines': []}
    data, metadata = build_plane_geometry([level]+[empty]*8)
    row = metadata[0]
    start = row['sector_index']
    end = row['boundaries']+row['boundary_bytes']
    shift = start-MAP_BYTES
    entry = (MAP_BYTES, row['references']-shift, row['boundaries']-shift,
             row['count'], row['sectors'])
    payload = (struct.pack('<5H', *entry)+data[start:end]+
               data[row['face_compat_offset']:row['face_compat_offset']+FACE_COMPAT_BYTES]+
               data[row['ceil_compat_offset']:row['ceil_compat_offset']+FACE_COMPAT_BYTES])
    assert len(payload) == entry[2]+entry[3]*RECORD_BYTES+2*FACE_COMPAT_BYTES
    return payload, dict(sector_index=entry[0], references=entry[1], boundaries=entry[2],
                         count=entry[3], sectors=entry[4], bytes=len(payload))


def plane_inverse():
    """Invert Q13 reciprocal depth without runtime integer division."""
    values = [0] + [min(255, 8192 // q) for q in range(1, 8193)]
    return ("/* Q13 reciprocal: generated by plane_geometry.plane_inverse(). */\n"
            "const uint8_t plane_inverse[]={\n" + ",\n".join(
                ",".join(map(str, values[i:i+32]))
                for i in range(0, len(values), 32)) + "\n};\n")


def write_plane_geometry(levels, root):
    from plane_data import pack_map_payloads, write_auxiliary_bank
    root = Path(root)
    maps = [build_plane_map(level)[0] for level in levels]
    _data, auxiliary, _refs = pack_map_payloads(maps, PHYSICAL_BANK)
    write_auxiliary_bank(root, 'geometry', auxiliary)
    (root / "include/plane_geometry.inc").write_text(plane_geometry(levels))
    anchors = [(mission, *row) for mission, level in enumerate(levels)
               for row in level.get('upper_anchors', ())]
    rows = ',\n'.join('{' + ','.join(map(str, row)) + '}' for row in anchors) or '{0,0,0,0}'
    (root / 'include/plane_upper_anchors.inc').write_text(
        '/* Generated source upper anchors for otherwise identical finishes. */\n'
        f'#define PLANE_UPPER_ANCHOR_COUNT {len(anchors)}u\n'
        'static const uint8_t plane_upper_anchors[][4]={\n'+rows+'\n};\n')
    anchors = [(mission, *row) for mission, level in enumerate(levels)
               for row in level.get('lower_anchors', ())]
    rows = ',\n'.join('{' + ','.join(map(str, row)) + '}' for row in anchors) or '{0,0,0,0}'
    (root / 'include/plane_lower_anchors.inc').write_text(
        '/* Generated source lower anchors and authored face shade. */\n'
        f'#define PLANE_LOWER_ANCHOR_COUNT {len(anchors)}u\n'
        'static const uint8_t plane_lower_anchors[][4]={\n'+rows+'\n};\n')
    (root / "src/data/plane_art.c").write_text(
        "#pragma bank 511\n#include <stdint.h>\n"
        "#define PLANE_GEOMETRY_FAR\n#include \"plane_geometry.inc\"\n")
    (root / "include/plane_inverse.inc").write_text(plane_inverse())
    (root / "src/data/plane_inverse.c").write_text(
        "#pragma bank 506\n#include <stdint.h>\n#include \"plane_inverse.inc\"\n")
