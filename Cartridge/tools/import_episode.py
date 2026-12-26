"""Build banked cartridge data from a local Doom episode-one WAD."""

import argparse
from renderer_tables import make_tables
from deck import edge_tables
from performance_art import make_performance_art, surface_map, projection_addresses
from wall_geometry import level_chunks, stair_flights, thin_wall_cells
from collections import defaultdict
from pathlib import Path
import struct
import math
import numpy as np
from PIL import Image, ImageDraw
from wad import Wad, name
from flat_materials import RED_FLAT, RED_CEILING, red_flat
from cartridge_art import WEAPON_POSES, make_art, screen, caption, automap_arrows
from status_panel import generate as status_panel

ROOT = Path(__file__).resolve().parents[1] / "plugins/phobos/engine"
DATA = ROOT / "src/data"
HEAD = ROOT / "include"
# These directories are consumed only by the nine-bit fixed-ROM copy routine.
# Each reserved bank contains only its directory, linked at 0x4000 and flagged as 0xc000.
SURFACE_DIRECTORY_BANKS = {2: 461, 6: 499, 8: 496}
# Use only full collision pages. Banks 500 and 501 leave enough space in
# the low half of the cartridge for the banked Fast Play renderer.
COLLISION_BANKS = (416, 417, 508, 507, 510, 503, 463, 497, 500, 501)
# Physical bank439 is reserved by flat_face_contrast for shared palette LUTs;
# bank462 contains Hangar's original source BSP. Automatic art packing and
# future upper-bank relocations must not claim either bank.
TITLES = [
    "Hangar",
    "Nuclear Plant",
    "Toxin Refinery",
    "Command Control",
    "Phobos Lab",
    "Central Processing",
    "Computer Station",
    "Phobos Anomaly",
    "Military Base",
]
TYPES = {
    3004: 0,
    9: 1,
    3001: 2,
    3002: 3,
    58: 3,
    3003: 4,
    2007: 6,
    2048: 6,
    2008: 7,
    2049: 7,
    2012: 8,
    2018: 9,
    2019: 9,
    5: 10,
    6: 11,
    13: 12,
    2001: 13,
    2002: 14,
    2003: 15,
    2005: 16,
    2010: 17,
    2046: 17,
    2014: 18,
    2015: 19,
    2035: 20,
    2028: 21,
    2011: 22,
    15: 23,
    18: 23,
    19: 23,
    20: 23,
    21: 23,
    22: 23,
    2013: 24,
    2025: 25,
    24: 28,
    25: 28,
    14: 26,
    10: 33,  # PLAYW0 floor decoration.
    48: 27,  # Tall technological pillar (ELEC).
}
LOCKS = {
    26: 1,
    32: 1,
    99: 1,
    133: 1,
    27: 2,
    34: 2,
    136: 2,
    137: 2,
    28: 4,
    33: 4,
    134: 4,
    135: 4,
}


class Banks:
    def __init__(self):
        self.blobs = {}
        self.raw = {}
        self.pages = []
        self.upper = {}

    def add(self, key, raw):
        raw = bytes(raw)
        if len(raw) > 16384:
            raise ValueError((key, len(raw)))
        self.raw[key] = raw

    def read(self, key, length):
        return self.raw[key][:length]

    def ref(self, key):
        bank, offset = self.blobs[key]
        if bank in self.upper:
            return "{%d,(const uint8_t *)0x%04x}" % (self.upper[bank]-256,0xc000+offset)
        return "{BANK(pack%d),pack%d+%d}" % (bank, bank, offset)

    def finish(self):
        shared = {}
        for key, raw in sorted(self.raw.items(), key=lambda pair: -len(pair[1])):
            align = 256 if key.startswith(("perfTex","perfDeck")) or key.endswith("far") else 1
            # Identical poses and mip tables can point at the same ROM bytes.
            # Include alignment because the wall sampler indexes entire pages.
            if (align, raw) in shared:
                self.blobs[key] = shared[align, raw]
                continue
            for page, data in enumerate(self.pages):
                padding = -len(data) % align
                if len(data) + padding + len(raw) <= 16384:
                    break
            else:
                page, padding = len(self.pages), 0
                self.pages.append(bytearray())
            self.pages[page].extend(bytes(padding))
            self.blobs[key] = shared[align, raw] = page, len(self.pages[page])
            self.pages[page].extend(raw)
        # Entire pages of collision blocks can live in upper MBC5 banks.
        # Keep the hot direct-address renderer data in the lower half.
        keys_by_page = defaultdict(list)
        for key,(page,_) in self.blobs.items():
            keys_by_page[page].append(key)
        eligible = [n for n in sorted(keys_by_page) if all("blocks" in k and k.startswith("E1M") for k in keys_by_page[n])]
        self.upper = dict(zip(eligible, COLLISION_BANKS))
        for n, page in enumerate(self.pages):
            (DATA / f"pack{n}.c").write_text(
                "#pragma bank %d\n#include <gbdk/platform.h>\nBANKREF(pack%d)\nconst uint8_t pack%d[]={\n"
                % (self.upper.get(n,255),n,n)
                + "\n".join(
                    ",".join(f"0x{v:02x}" for v in page[i : i + 32]) + ","
                    for i in range(0, len(page), 32)
                )
                + "\n};\n"
            )
        for path in DATA.glob("pack[0-9]*.c"):
            index = path.stem[4:]
            if index.isdecimal() and int(index) >= len(self.pages):
                path.unlink()
        return "".join(
            f"BANKREF_EXTERN(pack{i}) extern const uint8_t pack{i}[];\n"
            for i in range(len(self.pages))
        )


def mapdata(w, level, out, ceiling_openings=None, plane_boundaries=None, opaque_cells=None, canonical_maps=None, combat_grids=None):
    key = "E1M" + str(level)
    i = next(i for i, l in enumerate(w.lumps) if l[0] == key)
    chunks = dict(w.lumps[i + 1 : i + 11])
    verts = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
    lines = list(struct.iter_unpack("<HHHHHHH", chunks["LINEDEFS"]))
    sides = list(struct.iter_unpack("<hh8s8s8sH", chunks["SIDEDEFS"]))
    sectors = list(struct.iter_unpack("<hh8s8shhh", chunks["SECTORS"]))
    things = list(struct.iter_unpack("<hhhhh", chunks["THINGS"]))
    # Split vertices added by the BSP builder stay in the same coordinate frame.
    ox = (min(x for x, y in verts) // 16 - 2) * 16
    oy = (max(y for x, y in verts) // 16 + 3) * 16
    verts = [(x - ox, oy - y) for x, y in verts]
    W = max(x for x, y in verts) // 16 + 3
    H = max(y for x, y in verts) // 16 + 3
    W = (W + 7) // 8 * 8
    H = (H + 7) // 8 * 8
    grid = np.full((H, W), 255, np.uint8)
    edges = defaultdict(list)
    neighbors = defaultdict(set)
    locks = {}
    actions = []
    walls = []
    special_extents = []
    directed = defaultdict(list)
    for a, b, flags, special, tag, right, left in lines:
        ax, ay = verts[a]
        bx, by = verts[b]
        s = sides[right]
        front = s[-1]
        back = sides[left][-1] if left != 65535 else None
        if front != back:
            edges[front].append((ax, ay, bx, by))
            if back is not None:
                edges[back].append((ax, ay, bx, by))
                directed[front].append(back)
                neighbors[front].add(back)
                neighbors[back].add(front)
        if special in LOCKS and back is not None:
            locks[back] = LOCKS[special]
        if special:
            special_extents.append(struct.pack("<hh", (bx - ax) // 2, (by - ay) // 2))
            actions.append(
                (
                    (ax + bx) // 2,
                    (ay + by) // 2,
                    special,
                    tag,
                    front,
                    255 if back is None else back,
                )
            )
        if flags & 1 and back is not None:
            if any(name(v) != "-" for side in (s, sides[left]) for v in side[2:5]):
                walls.append((ax, ay, bx, by))
    for sec, segments in edges.items():
        cuts = defaultdict(list)
        for ax, ay, bx, by in segments:
            if ay == by:
                continue
            for row in range(
                max(0, math.ceil((min(ay, by) - 8) / 16)),
                min(H, math.ceil((max(ay, by) - 8) / 16)),
            ):
                cuts[row].append(ax + (row * 16 + 8 - ay) * (bx - ax) / (by - ay))
        for row, xs in cuts.items():
            xs.sort()
            for lo, hi in zip(xs[::2], xs[1::2]):
                grid[
                    row,
                    max(0, math.ceil((lo - 8) / 16)) : max(0, math.ceil((hi - 8) / 16)),
                ] = sec
    for ax, ay, bx, by in walls:
        span = np.arange(
            0, 1.00001, 1 / max(1, math.ceil(math.hypot(bx - ax, by - ay) / 5))
        )
        xx = ax + span * (bx - ax)
        yy = ay + span * (by - ay)
        if math.hypot(bx - ax, by - ay) > 10:
            grid[(yy // 16).astype(int), (xx // 16).astype(int)] = 255
    manual_doors = {back for _,_,kind,_,_,back in actions
                    if kind in (1,26,27,28,31,32,33,34) and back!=255}
    # Some shutters are only eight map units thick. A point-sampled grid can
    # miss their whole sector, leaving an operable line in an empty opening.
    # Preserve one continuous row of cells for every such face. Evaluate all
    # samples before painting so adjacent samples cannot mask each other.
    doors = manual_doors | {j for j,s in enumerate(sectors) if s[1]<=s[0] and s[6]}
    door_cells = {}
    for a,b,_,_,_,right,left in lines:
        if left == 65535:
            continue
        ax,ay = verts[a]
        bx,by = verts[b]
        dx,dy = bx-ax,by-ay
        length = math.hypot(dx,dy)
        if not length or sides[right][-1] == sides[left][-1]:
            continue
        for side,direction in ((right,1),(left,-1)):
            zone = sides[side][-1]
            if zone not in doors:
                continue
            samples = math.ceil(length/8)
            for j in range(samples):
                t = (j+.5)/samples
                x = math.floor((ax+t*dx-direction*dy/length)/16)
                y = math.floor((ay+t*dy+direction*dx/length)/16)
                if grid[y,x]!=255 and not (grid[y-1:y+2,x-1:x+2]==zone).any():
                    door_cells[y,x] = zone
    for (y,x),zone in door_cells.items():
        grid[y,x] = zone
    for row,col in thin_wall_cells(verts,lines,grid):
        grid[row,col] = 255
    from performance_art import square_piers
    pier_sectors = {sides[side][-1] for side in square_piers(lines, verts, sides)}
    # Use one light ramp across the entire connected waste/walkway so
    # crossing its lip preserves the colors on either side.
    waste_sectors = {i for i,s in enumerate(sectors) if name(s[2]).startswith(("NUK","SLIME"))}
    waste_sectors |= {j for j,s in enumerate(sectors)
                      if name(s[2]) == "FLOOR5_2" and neighbors[j] & waste_sectors}
    cabinets = {side[-1] for side in sides if name(side[4]) == "COMPTILE"}
    cabinet_rooms = cabinets | {j for j in range(len(sectors)) if neighbors[j] & cabinets}
    # A continuous floor can cross several sectors with different ceiling
    # heights, including the recesses on either side of the computer aisle.
    def continuous_floor(rooms):
        pending = list(rooms)
        while pending:
            j = pending.pop()
            for k in neighbors[j] - rooms:
                if (sectors[k][0] == sectors[j][0] and sectors[k][2] == sectors[j][2]
                        and sectors[k][1] > sectors[k][0]):
                    rooms.add(k)
                    pending.append(k)
    continuous_floor(cabinet_rooms)
    continuous_floor(waste_sectors)
    stair_rooms, treads = stair_flights(lines, sides, sectors)
    # Carry the lighting onto the landing at the top of the last riser.
    stair_rooms.update({k for j in stair_rooms for k in neighbors[j]
                        if sectors[k][0] - sectors[j][0] == 16})
    secraw = bytearray()
    for j, (f, c, flat, ceil, light, special, tag) in enumerate(sectors):
        flat = name(flat)
        ceil = name(ceil)
        liquid = flat.startswith(("NUK", "SLIME","FWATER","SWATER"))
        carpet = flat == "FLAT14"
        floorpal = (6 if flat.startswith(("NUK","SLIME")) else 3 if liquid or carpet
                    else 1 if flat == "FLOOR5_2" else RED_FLAT if red_flat(w, flat) else 5)
        # The raised FLAT14 border meets a second, lower blue sector.
        # Give it its own plane ID so the ray records this visible step.
        if carpet and any(sectors[k][0] < f and name(sectors[k][2]) == flat for k in neighbors[j]):
            floorpal = 0
        # Two plane IDs preserve the boundary between successive metal
        # treads. Both draw with the same neutral top-surface palette.
        if j in treads and floorpal == 5:
            floorpal = 4 if (f // 16) % 2 == 0 else 7
        flags = ((1 if c <= f else 0)
                 | (2 if ceil == "F_SKY1" else 0)
                 | (4 if special in (4,5,7,16) else 0)
                 | (16 if liquid else 0)
                 | (32 if carpet else 0)
                 | (64 if j in pier_sectors else 128 if j in waste_sectors else 192 if j in cabinet_rooms else 0))
        brightness = min(255, light) >> 5
        profile = (flags >> 4) & 12
        if not profile and j in stair_rooms:
            profile = 16
        ramp = profile + (0 if brightness < 3 else 1 if brightness < 5 else 2 if brightness < 6 else 3)
        if red_flat(w, ceil):
            ramp |= RED_CEILING
        lift = max([sectors[k][1] for k in neighbors[j]] + [f + 64])
        secraw.extend(
            struct.pack(
                "<bbbBBBBB",
                max(-127, min(127, f // 8)),
                max(-127, min(127, c // 8)),
                max(-127, min(127, lift // 8)),
                flags,
                locks.get(j, 0),
                floorpal,
                tag & 255,
                ramp,
            )
        )
    out.add(key + "segments", b"".join(special_extents))
    stages = {}
    for _, _, special, tag, _, _ in actions:
        if special not in (7, 8):
            continue
        for root, sector in enumerate(sectors):
            if sector[6] != tag or root in stages:
                continue
            j = root
            height = sector[0] // 8
            while j is not None and j not in stages:
                height += 1
                stages[j] = (tag, height)
                j = next(
                    (
                        k
                        for k in directed[j]
                        if k not in stages and sectors[k][2] == sector[2]
                    ),
                    None,
                )
    movers = bytearray()
    for j, sector in enumerate(sectors):
        f = sector[0] // 8
        floors = [sectors[k][0] // 8 for k in neighbors[j]]
        low = min([f] + floors)
        near = min((n for n in floors if n > f), default=f)
        upper = min([sector[1] // 8] + [sectors[k][1] // 8 for k in neighbors[j]])
        tag, stair = stages.get(j, (0, f))
        heights = [max(-127, min(127, h)) for h in (low, near, upper, stair, f)]
        movers.extend(struct.pack("<bbbbbBBB", *heights, tag, 0, 0))
    out.add(key + "movers", movers)
    out.add(key + "sectors", secraw)
    # Static areas with identical planes can share a grid ID. The DDA can
    # cross their original sidedefs without dispatching a portal handler.
    # Keep independently operable doors, lifts, tags and stair runs distinct.
    from plane_canonical import canonical_sector_ids
    from interaction_data import donut_targets
    donut_movers = {sector for pillar, ring, _outer in donut_targets(chunks)
                    for sector in (pillar, ring)}
    independent_movers = set(stages) | manual_doors | donut_movers
    canonical_bytes = canonical_sector_ids(sectors, secraw, stages,
                                            manual_doors | donut_movers)
    canonical = np.frombuffer(canonical_bytes, dtype=np.uint8)
    if canonical_maps is not None:
        canonical_maps.append(canonical_bytes)
    if ceiling_openings is not None:
        faces = defaultdict(set)
        for *_, right, left in lines:
            if left == 65535:
                continue
            for front, back in ((right, left), (left, right)):
                a, b = sides[front][-1], sides[back][-1]
                if sectors[a][1] > sectors[b][1] > sectors[b][0]:
                    faces[int(canonical[a]), int(canonical[b])].add(name(sides[front][2]))
        ceiling_openings.append(sorted((a, b) for (a, b), finishes in faces.items()
                                       if finishes <= {"-", "AASTINKY"}))
    finite_cells = None
    if plane_boundaries is not None or opaque_cells is not None:
        from opaque_cells import collect_opaque_cells
        surfaces = None
        if opaque_cells is not None:
            from opaque_cells import collect_opaque_descriptors
            from wall_geometry import used_textures
            names = used_textures(w)
            pier_id = len(names) + sum(w.textures[material][0] >= 256 for material in names)
            surfaces = collect_opaque_descriptors(chunks, verts, canonical, names,
                {material: texture[1] for material, texture in w.textures.items()}, pier_id)
        finite_cells = collect_opaque_cells(chunks, verts, canonical[grid], surfaces)
    if plane_boundaries is not None:
        from plane_geometry import collect_edges
        from opaque_cells import opaque_candidate_footprint
        plane_boundaries.append(collect_edges(chunks, verts, canonical,
            {material: texture[1] for material, texture in w.textures.items()}, grid,
            opaque_candidate_footprint(finite_cells), secraw, independent_movers))
    grid = canonical[grid]
    if combat_grids is not None:
        combat_grids.append(grid)
    if opaque_cells is not None:
        opaque_cells.append(finite_cells)
    blocks = {}
    ids = []
    for y in range(0, H, 8):
        for x in range(0, W, 8):
            block = grid[y : y + 8, x : x + 8].tobytes()
            if block not in blocks:
                blocks[block] = len(blocks)
            ids.append(blocks[block])
    unique = list(blocks)
    pages = []
    for i in range(0, len(unique), 128):
        k = key + "blocks" + str(i // 128)
        out.add(k, b"".join(unique[i : i + 128]))
        pages.append(k)
    out.add(key + "index", struct.pack("<" + "H" * len(ids), *ids))
    entities = []
    pillars = []
    remains = []
    for x, y, angle, t, flags in things:
        xx, yy = x - ox, oy - y
        if t == 1:
            start = (xx, yy, round(-angle * 256 / 360) % 256)
        if t in TYPES and flags & 2 and not (flags & 16):
            sec = int(grid[yy // 16, xx // 16])
            tag = (sectors[sec][6] & 255) if t == 14 and sec != 255 else int(t in (2019,2046,2048,2049))
            record = struct.pack("<HHBB", xx, yy, TYPES[t], tag)
            (pillars if t == 48 else remains if t == 10 else entities).append(record)
    # Monster IDs determine their simulation phase. Keep their original order.
    entities.extend(pillars)
    entities.extend(remains)
    out.add(key + "objects", b"".join(entities))
    out.add(key + "actions", b"".join(struct.pack("<HHBBBB", *a) for a in actions))
    # Portable automap rendered from original line endpoints, with exact map transform.
    m = Image.new("RGB", (160, 144), "#131619")
    d = ImageDraw.Draw(m)
    scale = min(150 / (W * 16), 109 / (H * 16))
    mx = (160 - W * 16 * scale) / 2
    my = 15 + (109 - H * 16 * scale) / 2
    for a, b, flags, sp, tag, rt, lt in lines:
        if lt != 65535:
            front, back = sectors[sides[rt][-1]], sectors[sides[lt][-1]]
            # A light change on a continuous floor creates no wall on
            # Doom's automap. Keep blocking lines and interactive landmarks.
            if front[:2] == back[:2] and not flags & (1|32) and not sp:
                continue
        col = "#a13c33" if lt == 65535 else "#65513b"
        if sp in (11, 51, 52, 124):
            col = "#e6e094"
        if sp in LOCKS:
            col = {1: "#529bec", 2: "#e6b455", 4: "#dd5050"}[LOCKS[sp]]
        d.line(
            [(mx + verts[v][0] * scale, my + verts[v][1] * scale) for v in (a, b)],
            fill=col,
        )
    caption(m, 80, 2, key + "   " + TITLES[level - 1].upper(), fill="#efce93")
    caption(m, 80, 132, "START   RETURN", fill="#c8c4ae")
    image = screen(m)
    # Preserve every automap pixel while storing repeated tile patterns once.
    patterns = {}
    pattern_ids = []
    for offset in range(424, len(image), 16):
        tile = image[offset:offset+16]
        pattern_ids.append(patterns.setdefault(tile, len(patterns)))
    assert len(pattern_ids) == 360
    out.add(key + "map", image[:424] + struct.pack("<360H", *pattern_ids) + b"".join(patterns))
    print(
        key,
        W,
        H,
        len(unique),
        "blocks,",
        len(entities),
        "things,",
        len(actions),
        "special lines",
    )
    return (
        key,
        W // 8,
        H // 8,
        len(entities),
        len(actions),
        len(sectors),
        *start,
        round(mx),
        round(my),
        round(scale * 65536),
        pages,
    )


def write_step_materials(textures):
    ids = [textures.index(f"STEP{i}") for i in range(1, 7)]
    assert ids == list(range(ids[0], ids[0]+6))
    (HEAD / "step_materials.inc").write_text(
        f"#define WAD_STEP1 {ids[0]}\n#define WAD_STEP6 {ids[-1]}\n")


def write_ceiling_openings(openings):
    starts = [0]
    pairs = []
    for mission in openings:
        pairs.extend((a << 8) | b for a, b in mission)
        starts.append(len(pairs))
    assert len(pairs) < 256
    (HEAD / "ceiling_openings.inc").write_text(
        "static const uint8_t opening_starts[] = {" + ",".join(map(str, starts)) + "};\n"
        "static const uint16_t open_upper_faces[] = {\n"
        + "".join("    " + ",".join(str(p) for p in pairs[i:i+12]) + ",\n"
                  for i in range(0, len(pairs), 12)) + "};\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wad")
    args = parser.parse_args()
    w = Wad(args.wad)
    from doom_sounds import write_sounds
    from episode_pickups import write_pickups
    from fast_materials import write_materials
    write_materials(w, HEAD / "fast_materials.inc")
    write_sounds(w, ROOT)
    write_pickups(w, ROOT)
    from interaction_data import write_interactions
    write_interactions(w, ROOT)
    from monster_geometry import write_monster_geometry
    from monster_senses import write_monster_senses
    out = Banks()
    (HEAD / "map_arrows.inc").write_text(automap_arrows())
    (HEAD / "status_panel.inc").write_text(status_panel())
    from switch_panels import geometry, panel_art
    families, switch_tiles, panel_images, layout = panel_art(w, out)
    (HEAD / "switch_layout.inc").write_text(layout)
    from actor_visibility import visibility_table
    (HEAD / "actor_visibility.inc").write_text(visibility_table())
    (HEAD / "switch_geometry.inc").write_text(geometry(w, families))
    from door_probes import probe_table, angle_table, shade_table, billboard_shades
    (HEAD / "probe_angles.inc").write_text(angle_table())
    (HEAD / "door_probes.inc").write_text(probe_table(w))
    from recess import riser_patterns
    risers, coverage = riser_patterns()
    (HEAD / "riser_coverage.inc").write_text(coverage)
    from renderer_tables import flat_step_tables
    (HEAD / "flat_steps.inc").write_text(flat_step_tables())
    from sight_portals import write_sight_portals
    from ledge_windows import write_windows
    from masked_walls import write_masks
    write_masks(w, ROOT)
    from flat_projection import write_projection
    write_projection(w, ROOT)
    from room_spans import write_room_spans
    write_room_spans(w, ROOT.parents[2])
    from source_bsp_optimized import write_source_bsp
    write_source_bsp(w, ROOT)
    tex = make_art(w, out)
    write_step_materials(tex)
    (HEAD / "door_shades.inc").write_text(shade_table(out.raw["world_palette"]))
    (HEAD / "billboard_shades.inc").write_text(billboard_shades(out.raw["world_palette"]))
    from plane_palette_codes import header as plane_palette_header
    (HEAD / "plane_palette_codes.inc").write_text(plane_palette_header())
    from flat_face_contrast import write_flat_face_contrast
    write_flat_face_contrast(ROOT)
    from plane_height_tables import write_height_tables
    write_height_tables(ROOT)
    ceiling_openings, plane_boundaries, opaque_cells, canonical_maps = [], [], [], []
    combat_grids = []
    levels = [mapdata(w, i, out, ceiling_openings, plane_boundaries, opaque_cells, canonical_maps, combat_grids) for i in range(1, 10)]
    masks = write_monster_geometry(w, ROOT, combat_grids)
    write_monster_senses(w, ROOT, TYPES, masks)
    write_ceiling_openings(ceiling_openings)
    from plane_geometry import write_plane_geometry
    write_plane_geometry(plane_boundaries, ROOT)
    from plane_surfaces import write_plane_surfaces
    write_plane_surfaces(w, plane_boundaries, ROOT)
    from opaque_cells import write_opaque_cells
    write_opaque_cells(opaque_cells, ROOT)
    from plane_canonical import write_plane_canonical
    write_plane_canonical(canonical_maps, ROOT)
    write_sight_portals(w, ROOT, canonical_maps)
    write_windows(w, ROOT, combat_grids, TYPES)
    # Reduce MUS events to the bass and lead voices available on the two APU squares.
    for i in range(1, 10):
        out.add("song" + str(i), mus(w.data["D_E1M" + str(i)]))
    pier_id = len(tex) + sum(w.textures[mat][0] >= 256 for mat in tex)
    surface_pages = []
    shared_blocks = {}
    for mission in range(1, 10):
        chunks = level_chunks(w, 1, mission)
        points = list(struct.iter_unpack("<hh", chunks["VERTEXES"]))
        ox = (min(x for x, _ in points) // 16 - 2) * 16
        oy = (max(y for _, y in points) // 16 + 3) * 16
        verts = [(x - ox, oy - y) for x, y in points]
        key = f"E1M{mission}"
        surface_pages.append(surface_map(chunks, verts, tex, levels[mission-1][1],
                                         levels[mission-1][2], key, out, pier_id, shared_blocks))
    surface_pages, correction_pages = zip(*surface_pages)
    # Each map holds direct ROM pointers. Share byte-identical surface blocks
    # across missions without adding a lookup during ray traversal.
    blocks = list(shared_blocks)
    surface_blobs = []
    for start in range(0, len(blocks), 32):
        key = f"surfaces{start//32}"
        out.add(key, b"".join(blocks[start:start+32]))
        surface_blobs.append(key)
    (HEAD / "projection_addresses.inc").write_text(projection_addresses())
    (HEAD / "edge_tables.inc").write_text(edge_tables())
    make_tables(w, out, switch_tiles, risers)
    performance_materials = make_performance_art(w, out, tex, HEAD / "performance_tables.inc")
    # Bank 256 is outside GBDK's eight-bit far-pointer ABI. All weapon poses
    # share this explicit MBC5 bank and use the fixed-ROM copy routine.
    weapon_art = bytearray()
    weapon_refs = []
    heights = []
    for i, poses in enumerate(WEAPON_POSES):
        # OAM Y carries a 16-pixel bias. Offsets are relative to the HUD.
        idle = out.raw[f"gun_{i}_0"]
        layout = idle[3 + 33 * idle[0]:]
        if not idle[0] or len(layout) != 4 * idle[0]:
            raise ValueError(f"Invalid ready pose for weapon {i}")
        heights.append(16 - min(y for _, y, _, _ in struct.iter_unpack("<bbBB", layout)))
        first = len(weapon_refs)
        for pose in range(len(poses)):
            weapon_refs.append("{0,weapon_art+%d}" % len(weapon_art))
            weapon_art.extend(out.raw.pop(f"gun_{i}_{pose}"))
        weapon_refs.extend([weapon_refs[first]] * (8-len(poses)))
    travel = ["/* Offsets in LCD pixels for the sixteen switch steps, plus rest. */",
              "static const uint8_t travel_y[6][17]={"]
    for height in heights:
        offsets = [(height * i + 8) // 16 for i in range(17)]
        travel.append("    {" + ",".join(map(str, offsets)) + "},")
    (HEAD / "weapon_travel.inc").write_text("\n".join(travel + ["};", ""]))
    if len(weapon_art) > 16384:
        raise ValueError("Weapon poses exceed bank 256")
    rows = [",".join(map(str, weapon_art[i:i+32])) for i in range(0,len(weapon_art),32)]
    (DATA/"weapon_art.c").write_text("#pragma bank 256\n#include <stdint.h>\n"
                                     "const uint8_t weapon_art[]={\n" + ",\n".join(rows) + "\n};\n")
    banks = out.finish()
    chunks = banks + "\n"

    from world_sprites import write_directory
    write_directory(out, HEAD / "world_sprites.inc")

    def refs(name, keys):
        nonlocal chunks
        chunks += f"const Rom {name}[]={{" + ",".join(out.ref(k) for k in keys) + "};\n"

    refs("perf_rays", [f"perfRay{i}" for i in range(80)])
    refs("perf_textures", performance_materials)
    chunks += "const Rom perf_plane_atlas=" + out.ref("perfPlaneAtlas") + ";\n"
    chunks += "const Rom perf_sky=" + out.ref("perfSky") + ";\n"
    refs("perf_corners", [m[0]+"corners" for m in levels])
    refs("perf_split_faces", [m[0]+"splitfaces" for m in levels])
    refs("perf_far", [m[0]+"far" for m in levels])
    # Link the bank and address for each local block ahead of time. Rebuilding
    # the player's surface window on the SM83 then takes one copy per row.
    map_refs = []
    for mission, indices in enumerate(surface_pages, 1):
        symbol = f"surface_map{mission}"
        records = []
        packs = set()
        for index in indices:
            page, off = out.blobs[surface_blobs[index >> 5]]
            packs.add(page)
            records.append("{{BANK(pack%d),pack%d+%d},0}" %
                           (page, page, off + (index & 31)*256))
        externs = "".join(f"BANKREF_EXTERN(pack{i}) extern const uint8_t pack{i}[];\n"
                          for i in sorted(packs))
        directory_bank = SURFACE_DIRECTORY_BANKS.get(mission, 255)
        (DATA / f"{symbol}.c").write_text(f'#pragma bank {directory_bank}\n#include "doom.h"\n' + externs
            + f"BANKREF({symbol})\nconst SurfaceBlock {symbol}[]={{\n"
            + ",\n".join(",".join(records[i:i+8]) for i in range(0,len(records),8)) + "};\n")
        chunks += f"BANKREF_EXTERN({symbol}) extern const SurfaceBlock {symbol}[];\n"
        map_refs.append(f"{{{directory_bank-256},(const uint8_t *)0xc000}}"
                        if directory_bank > 255 else
                        f"{{BANK({symbol}),(const uint8_t *){symbol}}}")
    chunks += "const Rom perf_maps[]={" + ",".join(map_refs) + "};\n"
    chunks += "const Rom perf_corrections[9][4]={" + ",".join(
        "{" + ",".join(out.ref(p) for p in pages) + "}" for pages in correction_pages) + "};\n"
    chunks += "const Rom perf_translations=" + out.ref("perfTranslations") + ";\n"
    refs("perf_decks", [f"perfDeck{i}" for i in range(32)])
    refs("perf_deck_extra", [f"perfSwitchTiles{i}" for i in range(9)])
    chunks += "const Rom panel_images[][10]={"+",".join(
        "{"+",".join(out.ref(k) if k else "{0,0}" for k in row)+"}" for row in panel_images)+"};\n"
    assert len(families)==5
    refs("perf_finishes", [f"perfFinish{i}" for i in range(9)])
    chunks += "const Rom perf_wall_edges=" + out.ref("perfWallEdges") + ";\n"
    refs("perf_atlases", [f"perfAtlas{i}" for i in range(9)])
    chunks += "const Rom perf_palette=" + out.ref("perfPal") + ";\n"
    refs("faces", [f"face_band{h}" for h in range(5)])
    refs("movers", [m[0] + "movers" for m in levels])
    refs("segments", [m[0] + "segments" for m in levels])
    chunks += "extern const uint8_t weapon_art[];\nconst Rom guns[]={" + ",".join(weapon_refs) + "};\n"
    keys = []
    for t in range(34):
        for p in range(6 if t < 6 else 1):
            keys.extend(f"obj_{t}_{p}_{s}" for s in range(4))
    refs("sprites", keys)
    shapes = [out.raw[k][0]*16 + out.raw[k][1] for k in keys]
    assert len(shapes) == 256
    chunks += "const uint8_t sprite_shapes[]={" + ",".join(map(str, shapes)) + "};\n"
    for k in ("title", "hud", "intermission", "world_palette"):
        chunks += f"const Rom art_{k}=" + out.ref(k) + ";\n"
    chunks += "const Level levels[]={\n"
    for k, cw, ch, ents, acts, sc, sx, sy, ang, mx, my, scale, pages in levels:
        count = int(k[-1])
        refs_ = [
            out.ref(k + n) for n in ("index", "sectors", "objects", "actions", "map")
        ] + [out.ref("song" + str(count))]
        chunks += (
            "{"
            + ",".join(map(str, (cw, ch, ents, acts, sc, sx, sy, ang, mx, my, scale)))
            + ","
            + ",".join(refs_)
            + ",{"
            + ",".join(out.ref(n) for n in pages)
            + "}},\n"
        )
    chunks += "};\n"
    (HEAD / "episode.inc").write_text(chunks)
    print(len(out.pages), "ROM asset banks")
    steps = [str(round(9 * math.sin(i * math.tau / 256))) for i in range(256)]
    (HEAD / "walk_step.inc").write_text("static const int8_t walk_step[]={" + ",".join(steps) + "};\n")
    sine = [str(round(64 * math.sin(i * math.tau / 256))) for i in range(256)]
    (HEAD / "sin128.inc").write_text("static const int8_t sin128[]={" + ",".join(sine) + "};\n")


def mus(data):
    size, start = struct.unpack_from("<HH", data, 4)
    p = start
    end = p + size
    tick = 0
    notes = {}
    samples = []
    next_tick = 0
    while p < end:
        ev = data[p]
        p += 1
        k = (ev >> 4) & 7
        c = ev & 15
        if k == 6:
            break
        if k in (0, 1):
            n = data[p]
            p += 1
            if k == 1:
                if n & 128:
                    p += 1
                notes[c] = n & 127
            elif notes.get(c) == n:
                notes.pop(c, None)
        elif k in (2, 3):
            p += 1
        elif k == 4:
            p += 2
        if ev & 128:
            delay = 0
            while p < end:
                v = data[p]
                p += 1
                delay = delay * 128 + (v & 127)
                if v < 128:
                    break
            tick += delay
            while next_tick < tick:
                sound = [n for ch, n in notes.items() if ch != 15]
                samples.append((min(sound) if sound else 0, max(sound) if sound else 0))
                next_tick += 14
    # One pair per 100 ms. Cap only at a full event boundary.
    return struct.pack("<H", len(samples)) + bytes(n for pair in samples for n in pair)


if __name__ == "__main__":
    main()
