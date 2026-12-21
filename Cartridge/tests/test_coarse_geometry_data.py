"""Keep distant closed-sector geometry independent of texture names."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from performance_art import coarse_wall_faces


def side(sector, upper='-', lower='-', middle='-'):
    return (0, 0, upper.encode(), lower.encode(), middle.encode(), sector)


class CoarseGeometryDataTests(unittest.TestCase):
    def test_raised_closed_block_uses_lower_face(self):
        lines = [(0, 1, 4, 0, 0, 0, 1)]
        sides = [side(0, 'BROWN1', 'BROWN96'), side(1, 'BROWN1', 'BROWN1')]
        sectors = [(-136, 208), (208, 208)]
        faces = list(coarse_wall_faces(lines, sides, sectors, {'BROWN1', 'BROWN96'}))
        self.assertEqual(faces, [(0, 1, 4, 0, 1, 3, 2)])

    def test_lowered_closed_ceiling_uses_arbitrary_upper_material(self):
        lines = [(0, 1, 4, 0, 0, 0, 1)]
        sides = [side(0, 'METAL1'), side(1, 'METAL1')]
        sectors = [(0, 128), (0, 0)]
        self.assertEqual(list(coarse_wall_faces(lines, sides, sectors, {'METAL1'})),
                         [(0, 1, 4, 0, 1, 2, 2)])

    def test_closed_front_sector_keeps_reverse_winding(self):
        lines = [(0, 1, 4, 0, 0, 0, 1)]
        sides = [side(0, 'STONE'), side(1, 'STONE')]
        sectors = [(0, 0), (0, 128)]
        self.assertEqual(list(coarse_wall_faces(lines, sides, sectors, {'STONE'})),
                         [(1, 0, 4, 1, 0, 2, 1)])

    def test_open_portals_do_not_become_opaque(self):
        lines = [(0, 1, 4, 0, 0, 0, 1)]
        sides = [side(0, 'DOOR1'), side(1, 'DOOR1')]
        self.assertEqual(list(coarse_wall_faces(lines, sides, [(0, 128), (0, 64)], {'DOOR1'})), [])

    def test_one_sided_wall_keeps_original_material_and_winding(self):
        lines = [(0, 1, 1, 0, 0, 0, 65535)]
        self.assertEqual(list(coarse_wall_faces(lines, [side(0, middle='STONE')],
                                               [(0, 128)], {'STONE'})),
                         [(0, 1, 1, 0, 65535, 4, 0)])


if __name__ == '__main__':
    unittest.main()
