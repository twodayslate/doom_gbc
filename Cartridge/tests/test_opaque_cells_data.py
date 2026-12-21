"""Check complete finite-edge proofs and conservative cell fallbacks."""
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from opaque_cells import (clipped_segment, collect_opaque_cells,
                          collect_opaque_descriptors, DATA_BANKS, BOUND_BIAS)
from doom_sounds import PCM_BANKS


def source(lines):
    vertices = [point for a, b in lines for point in (a, b)]
    chunks = {'LINEDEFS': b''.join(struct.pack('<7H', 2*i, 2*i+1, 0, 0, 0, 0, 65535)
                                 for i in range(len(lines)))}
    return chunks, vertices


def cell_edges(level, x, y):
    block = level['blocks'][(y//8)*level['width']+x//8]
    if block is None:
        return []
    mask, prefix = block[2*(y&7):2*(y&7)+2]
    if not mask & (1 << (x&7)):
        return []
    rank = (mask & ((1 << (x&7))-1)).bit_count()
    offset = struct.unpack_from('<H', block, 16+2*(prefix+rank))[0]
    count = block[offset]
    if count == 255:
        return []  # Explicit conservative overflow terminal, never a subset.
    return [struct.unpack_from('<hhh4B', block, offset+1+10*i) for i in range(count)]


class OpaqueCellTests(unittest.TestCase):
    def test_exact_clipping_keeps_finite_endpoints_and_touches(self):
        self.assertEqual(clipped_segment((-8, 8), (8, 24), 0, 0), ((0, 16), (0, 16)))
        self.assertIsNone(clipped_segment((-8, 8), (-1, 24), 0, 0))
        self.assertEqual(clipped_segment((2, 3), (12, 13), 0, 0), ((2, 3), (12, 13)))

    def test_ambiguous_cell_retains_its_aligned_neighbor(self):
        chunks, vertices = source([((1, 1), (31, 31)), ((0, 0), (0, 32))])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        edges = cell_edges(level, 0, 0)
        self.assertEqual(len(edges), 2)
        self.assertIn((-1, 1, 0, 4, 22, 4, 22), edges)
        self.assertIn((-1, 0, 0, 3, 3, 3, 22), edges)
        self.assertEqual(len(cell_edges(level, 1, 0)), 1)  # Finite endpoint touch.

    def test_aligned_endpoints_refine_but_long_interiors_keep_native_path(self):
        chunks, vertices = source([((0, 0), (0, 64))])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        self.assertEqual(level['candidate_cells'], 3)
        self.assertEqual(len(cell_edges(level, 0, 0)), 1)
        self.assertEqual(cell_edges(level, 0, 1), [])
        self.assertEqual(cell_edges(level, 0, 2), [])
        self.assertEqual(len(cell_edges(level, 0, 3)), 1)
        self.assertEqual(len(cell_edges(level, 0, 4)), 1)

    def test_open_mixed_cells_keep_finite_walls_for_render_only_refinement(self):
        chunks, vertices = source([((1, 1), (31, 31))])
        level = collect_opaque_cells(chunks, vertices, np.zeros((8, 8), dtype=np.uint8))
        self.assertEqual(level['candidate_cells'], 7)
        self.assertEqual(level['open_candidate_cells'], 7)
        self.assertEqual(len(cell_edges(level, 0, 0)), 1)

    def test_aligned_junction_retains_all_touching_edges(self):
        chunks, vertices = source([((0, 16), (0, 128)), ((0, 0), (64, 0))])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        self.assertEqual(len(cell_edges(level, 0, 0)), 2)
        self.assertEqual(len(cell_edges(level, 0, 1)), 1)
        self.assertEqual(cell_edges(level, 0, 2), [])

    def test_reserved_data_banks_cannot_alias_future_pcm(self):
        self.assertEqual(len(DATA_BANKS), len(set(DATA_BANKS)))
        self.assertTrue(all(256 <= bank < 512 for bank in DATA_BANKS))
        self.assertTrue(set(range(485, 492)).issubset(DATA_BANKS))
        self.assertTrue({494, 495}.issubset(DATA_BANKS))
        self.assertFalse(set(DATA_BANKS)&set(PCM_BANKS))

    def test_actual_owner_finish_and_live_middle_pegging(self):
        chunks, vertices = source([((0, 0), (0, 64)), ((32, 0), (32, 64)),
                                   ((64, 0), (64, 64))])
        chunks['LINEDEFS'] = b''.join(struct.pack('<7H', 2*i, 2*i+1, 16 if i == 2 else 0,
                                                  0, 0, 0, 65535) for i in range(3))
        chunks['SIDEDEFS'] = struct.pack('<hh8s8s8sH', 0, 7, b'-', b'-', b'TEST', 0)
        chunks['SECTORS'] = struct.pack('<hh8s8shhh', 3, 131, b'FLOOR', b'CEIL', 160, 0, 0)
        surfaces = collect_opaque_descriptors(chunks, vertices, [9], ['TEST'], {'TEST': 32}, 1)
        self.assertEqual(surfaces['source_ids'], {0: 0, 1: 0, 2: 1})
        self.assertEqual(surfaces['records'], [bytes((9, 0, 10, 1)), bytes((9, 0, 42, 0))])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255), surfaces)
        edge, = cell_edges(level, 4, 0)
        descriptor = sum((value >> 5) << (3*i) for i, value in enumerate(edge[3:]))
        self.assertEqual(descriptor, 1)
        self.assertEqual(tuple((value & 31)-BOUND_BIAS for value in edge[3:]),
                         (0, 0, 0, 19))

    def test_three_unit_phase_halo_keeps_complete_finite_bounds(self):
        # The first segment lies exactly three world units outside cell0,1;
        # its finite halo must be queried there. Four units is outside.
        chunks, vertices = source([((19, 20), (19, 28)), ((20, 20), (20, 28))])
        level = collect_opaque_cells(chunks, vertices, np.zeros((8, 8), dtype=np.uint8))
        self.assertEqual(cell_edges(level, 0, 1), [(-1, 0, -19, 22, 22, 7, 15)])
        self.assertEqual(cell_edges(level, 0, 0), [])
        self.assertEqual(cell_edges(level, 0, 2), [])

    def test_sparse_row_directory_all_cells_round_trip(self):
        lines = [((x*16+1, y*16+2), (x*16+7, y*16+11))
                 for y in range(8) for x in range(8) if (x+3*y) % 5]
        chunks, vertices = source(lines)
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        for y in range(8):
            for x in range(8):
                expected = sum(clipped_segment(a, b, x*16-3, y*16-3, 22) is not None
                               for a, b in lines)
                self.assertEqual(len(cell_edges(level, x, y)), expected)
        block = level['blocks'][0]
        for row in range(8):
            self.assertEqual(block[2*row+1], sum(block[2*r].bit_count() for r in range(row)))

    def test_outward_bounds_never_discard_fractional_source(self):
        chunks, vertices = source([((-3, 1), (24, 14))])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        edge, = cell_edges(level, 0, 0)
        self.assertEqual(edge[:3], (-13, 27, 66))
        self.assertEqual(edge[3:], (0, 22, 4, 15))

    def test_overflow_retains_solid_fallback_without_partial_records(self):
        chunks, vertices = source([((0, y), (16, y+1)) for y in range(7)])
        level = collect_opaque_cells(chunks, vertices, np.full((8, 8), 255))
        self.assertEqual(cell_edges(level, 0, 0), [])
        self.assertEqual(level['overflow'][0]['edges'], 7)
        block = level['blocks'][0]
        self.assertTrue(block[0] & 1)
        self.assertEqual(block[struct.unpack_from('<H', block, 16)[0]], 255)


if __name__ == '__main__':
    unittest.main()
