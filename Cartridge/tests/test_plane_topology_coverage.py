"""Finite portal ownership must survive render-only opaque candidates.

The episode contract uses original WAD topology and the actual candidate
footprint, independent of any camera or native screenshot metric.
"""
import contextlib
import io
import os
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import plane_geometry
from plane_geometry import collect_edges, build_plane_map, DIRECTORY_SHIFT
from opaque_cells import opaque_candidate_footprint

BASE = (0, 128, b'FLOOR', b'CEIL', 160, 0, 0)


def source(sectors, lines):
    return {'SECTORS': b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors),
            'SIDEDEFS': b''.join(struct.pack('<hh8s8s8sH', 0, 0, b'-', b'-', b'-', i)
                                  for i in range(len(sectors))),
            'LINEDEFS': b''.join(struct.pack('<7H', *line) for line in lines)}


class CandidatePortalTests(unittest.TestCase):
    def test_open_candidate_retains_entire_pair_without_new_junction_closure(self):
        points = [(16, 16), (48, 16), (64, 0), (64, 32), (96, 0), (96, 32)]
        chunks = source([BASE, (8,)+BASE[1:], (16,)+BASE[1:]], [
            (0, 1, 0, 0, 0, 0, 1), (2, 3, 0, 0, 0, 0, 1),
            (4, 5, 0, 0, 0, 0, 2)])
        grid = np.zeros((8, 8), dtype=np.uint8)
        self.assertFalse(collect_edges(chunks, points, grid=grid)['edges'])
        level = collect_edges(chunks, points, grid=grid, opaque_candidates={(1, 0)})
        self.assertEqual(level['source_lines'], [0, 1])
        self.assertFalse(collect_edges(chunks, points, [0, 0, 2], grid=grid,
                                      opaque_candidates={(1, 0)})['edges'])

    def test_candidate_keeps_coplanar_light_material_sky_and_mover_ownership(self):
        points = [(16, 0), (16, 32)]
        grid = np.zeros((8, 8), dtype=np.uint8)
        for other in (BASE, BASE[:4]+(176,)+BASE[5:],
                      BASE[:2]+(b'OTHER',)+BASE[3:],
                      BASE[:3]+(b'F_SKY1',)+BASE[4:], BASE[:6]+(1,)):
            with self.subTest(other=other):
                chunks = source([BASE, other], [(0, 1, 0, 0, 0, 0, 1)])
                self.assertEqual(collect_edges(chunks, points, [0, 1], grid=grid,
                    opaque_candidates={(0, 0)})['source_lines'], [0])

    def test_globally_native_silent_pair_is_finite_even_without_candidate(self):
        points = [(16, 0), (16, 32)]
        for tagged in (False, True):
            other = BASE[:4]+(176,)+BASE[5:] if not tagged else BASE[:6]+(1,)
            chunks = source([BASE, other], [(0, 1, 0, 0, 0, 0, 1)])
            a = (0, 16, 8, 0, 0, 5, 0, 1)
            # Different light is visible in flat modes but native textured
            # B600 only keeps paving. A mover may initially share all planes.
            b = a[:-1]+(2,) if not tagged else a[:6]+(1, a[7])
            raw = struct.pack('<bbbBBBBB', *a)+struct.pack('<bbbBBBBB', *b)
            self.assertEqual(collect_edges(chunks, points, [0, 1],
                native_sectors=raw)['source_lines'], [0])
            for field, value in ((0, 1), (1, 15), (3, 2), (5, 6)):
                changed = tuple(value if k == field else v for k, v in enumerate(b))
                native = struct.pack('<bbbBBBBB', *a)+struct.pack('<bbbBBBBB', *changed)
                changed_level = collect_edges(chunks, points, [0, 1], native_sectors=native)
                self.assertEqual(bool(changed_level['edges']), tagged)

    def test_authoritative_donut_ring_and_propagated_stair_remain_live(self):
        from interaction_data import donut_targets
        points = [(16, 0), (16, 32), (32, 0), (32, 32)]
        chunks = source([BASE[:6]+(7,), BASE, (8,)+BASE[1:]], [
            (0, 1, 0, 9, 7, 1, 0), (2, 3, 0, 0, 0, 1, 2)])
        self.assertEqual(donut_targets(chunks), [(0, 1, 2)])
        self.assertEqual(collect_edges(chunks, points, moving_sectors={0, 1})['source_lines'], [0, 1])
        chunks = source([BASE, (8,)+BASE[1:]], [(0, 1, 0, 0, 0, 0, 1)])
        self.assertFalse(collect_edges(chunks, points)['edges'])
        self.assertEqual(collect_edges(chunks, points, moving_sectors={1})['source_lines'], [0])

    def test_chunk_directory_crosses32_sector_boundaries_and_source255(self):
        level = {'sectors': 65, 'source_lines': list(range(355)), 'edges': []}
        pairs = [(0, 31), (31, 32), (32, 63), (63, 64)]
        level['edges'] = [(1, 1, 33, 17, -1, 2, *pairs[k % 4]) for k in range(355)]
        raw, metadata = build_plane_map(level)
        directory, refs, records, count, sectors = struct.unpack_from('<5H', raw)
        self.assertEqual(count, 355)
        chunks = (sectors >> DIRECTORY_SHIFT)+1
        bases = struct.unpack_from('<'+'H'*chunks, raw, directory)
        offsets = raw[directory+chunks*2:refs]
        for near in range(sectors):
            start = bases[near >> 5]+offsets[near]
            end = bases[(near+1) >> 5]+offsets[near+1]
            expected = sorted({b if a == near else a for a, b in pairs if near in (a, b)})
            self.assertEqual(list(raw[refs+start:refs+end]), expected)
        self.assertLessEqual(records-directory, 640)


WAD = Path(os.environ.get('DOOM_WAD', '/tmp/doom-sprite-splicing/doom1.wad'))


@unittest.skipUnless(WAD.is_file(), 'Set DOOM_WAD to run the original nine-map topology contract')
class EpisodePortalCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from import_episode import Banks, mapdata
        from wad import Wad
        cls.maps = []
        original = plane_geometry.collect_edges
        def capture(chunks, vertices, canonical=None, texture_heights=None, grid=None,
                    opaque_candidates=(), native_sectors=None, moving_sectors=()):
            level = original(chunks, vertices, canonical, texture_heights, grid,
                             opaque_candidates, native_sectors, moving_sectors)
            cls.maps.append((chunks, vertices, list(map(int, canonical)), grid.copy(),
                             set(opaque_candidates), bytes(native_sectors), set(moving_sectors), level))
            return level
        with contextlib.redirect_stdout(io.StringIO()), patch.object(plane_geometry, 'collect_edges', capture):
            wad, banks = Wad(str(WAD)), Banks()
            for mission in range(1, 10):
                mapdata(wad, mission, banks, plane_boundaries=[])

    def test_all_candidate_adjacent_and_globally_silent_pairs_are_complete(self):
        for mission, (chunks, vertices, aliases, grid, candidates, native, movers, level) in enumerate(self.maps, 1):
            sides = list(struct.iter_unpack('<hh8s8s8sH', chunks['SIDEDEFS']))
            lines = list(struct.iter_unpack('<7H', chunks['LINEDEFS']))
            rows = list(struct.iter_unpack('<bbbBBBBB', native))
            original_sectors = list(struct.iter_unpack('<hh8s8shhh', chunks['SECTORS']))
            movers |= {i for i, row in enumerate(original_sectors) if row[6]}
            required, actual = set(), set(level['source_lines'])
            by_pair = {}
            for ident, (a, b, _flags, _special, _tag, right, left) in enumerate(lines):
                if left == 65535 or vertices[a] == vertices[b]:
                    continue
                front, back = aliases[sides[right][-1]], aliases[sides[left][-1]]
                if front == back:
                    continue
                pair = tuple(sorted((front, back)))
                by_pair.setdefault(pair, set()).add(ident)
                na, nb = rows[front], rows[back]
                # Literal native HEIGHT and textured FLOOR omission keys.
                silent = (na[0:2] == nb[0:2] and (na[3] & 2) == (nb[3] & 2)
                          and ((na[5] << 4) & 112) == ((nb[5] << 4) & 112))
                ax, ay = vertices[a]; bx, by = vertices[b]
                aligned = (ax == bx or ay == by) and (ax if ax == bx else ay) % 16 == 0
                touching = False
                if aligned:
                    # Oracle intersects each actual candidate's CLOSED box,
                    # rather than reproducing the importer's adjacent scan.
                    for cx, cy in candidates:
                        if (max(min(ax, bx), 16*cx) <= min(max(ax, bx), 16*cx+16)
                                and max(min(ay, by), 16*cy) <= min(max(ay, by), 16*cy+16)):
                            touching = True
                            break
                if silent or touching or sides[right][-1] in movers or sides[left][-1] in movers:
                    required.add(pair)
            for pair in required:
                self.assertTrue(by_pair[pair] <= actual, (mission, pair, sorted(by_pair[pair]-actual)))
            for pair, ids in by_pair.items():
                if actual & ids:
                    self.assertTrue(ids <= actual, (mission, 'incomplete pair', pair))
            raw, _metadata = build_plane_map(level)
            directory, _refs, records, count, _sectors = struct.unpack_from('<5H', raw)
            self.assertLess(count, 65535)
            self.assertLessEqual(records-directory, 640)

    def test_reported_military_base_and_computer_station_topology_regressions(self):
        for mission, pair, expected in ((9, (28, 56), {21, 63, 102}),
                                        (7, (13, 48), {50, 113, 131})):
            level = self.maps[mission-1][-1]
            actual = {ident for ident, edge in zip(level['source_lines'], level['edges'])
                      if tuple(sorted(edge[-2:])) == pair}
            self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
