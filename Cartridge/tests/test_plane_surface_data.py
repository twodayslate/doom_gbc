"""Check selected-sidedef identity and live anchors independently of cameras."""

from pathlib import Path
import re
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from plane_surfaces import collect_surfaces, build_surfaces, PHYSICAL_BANK, RECORD_BYTES
from doom_sounds import PCM_BANKS


def fixture(flags=0, points=((1, 1), (33, 17)), missing=False):
    sectors = [(3, 131, b'FLOOR', b'CEIL', 160, 0, 0),
               (25, 99, b'FLOOR', b'CEIL', 224, 0, 0)]
    sides = [(-7, -3, b'UPPER', b'BROWN96', b'-', 0),
             (12, 5, b'OTHER', b'BROWN96', b'-', 1)]
    if missing:
        sides[0] = (-7, -3, b'-', b'-', b'-', 0)
    chunks = {
        'SECTORS': b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors),
        'SIDEDEFS': b''.join(struct.pack('<hh8s8s8sH', *s) for s in sides),
        'LINEDEFS': struct.pack('<7H', 0, 1, flags, 1, 0, 0, 1),
    }
    level = {'edges': [(*points[0], *points[1], -1, 2, 7, 9)], 'source_lines': [0]}
    return chunks, list(points), level, ['BROWN96', 'UPPER', 'OTHER'], {'BROWN96': 128, 'UPPER': 66, 'OTHER': 32}


def resolve(row, start, near, far):
    material, base, control = row[start:start+3]
    height = near[1] if control == 1 else far[0 if control == 0 else 1]
    return material, (base&128) | ((base+(height//8)*8)&127)


class PlaneSurfaceTests(unittest.TestCase):
    def record(self, flags=0, **options):
        chunks, points, level, names, heights = fixture(flags, **options)
        return collect_surfaces(chunks, points, level, names, heights, 20)[0]

    def test_complete_directed_source_and_axis_identity(self):
        row = self.record()
        self.assertEqual(len(row), RECORD_BYTES)
        self.assertEqual(row[:3], bytes((7, 9, 0)))
        self.assertEqual(tuple(row[i] for i in (3, 6, 9, 12)), (0, 1, 0, 2))
        self.assertEqual(self.record(points=((33, 17), (1, 1)))[2], 2)
        self.assertEqual(self.record(points=((1, 1), (17, 33)))[2], 1)

    def test_both_sides_pegging_and_authored_height_residues(self):
        for flags in (0, 8, 16, 24):
            row = self.record(flags)
            for start, near, far, voff, texture_height, shade in (
                (3, (3, 131), (25, 99), -3, None, 128),
                (6, (3, 131), (25, 99), -3, 66, 0),
                (9, (25, 99), (3, 131), 5, None, 0),
                (12, (25, 99), (3, 131), 5, 32, 0)):
                lower = texture_height is None
                pegged = flags & (16 if lower else 8)
                original = near[1] if pegged else far[0 if lower else 1]
                expected = (original+voff+(0 if lower or pegged else texture_height))&127
                self.assertEqual(resolve(row, start, near, far)[1], expected|shade)

    def test_live_mover_follows_only_selected_plane(self):
        for flags in (0, 8, 16, 24):
            row = self.record(flags)
            for start in (3, 6):
                initial = resolve(row, start, (3, 131), (25, 99))[1]
                control = row[start+2]
                near = (3, 139) if control == 1 else (3, 131)
                far = (33, 99) if control == 0 else (25, 107) if control == 2 else (25, 99)
                moved = resolve(row, start, near, far)[1]
                self.assertEqual(moved, (initial&128)|((initial+8)&127))

    def test_absent_face_never_borrows_opposite_material(self):
        row = self.record(missing=True)
        self.assertEqual(row[3:9], bytes((255, 0, 0))*2)
        self.assertEqual(tuple(row[i] for i in (9, 12)), (0, 2))

    def test_original_texture_names_are_case_insensitive(self):
        chunks, points, level, names, heights = fixture()
        expected = collect_surfaces(chunks, points, level, names, heights, 20)
        chunks['SIDEDEFS'] = chunks['SIDEDEFS'].replace(b'BROWN96', b'Brown96')
        self.assertEqual(collect_surfaces(chunks, points, level, names, heights, 20), expected)

    def test_packed_directory_has_exact_source_order_and_bounds(self):
        record = self.record()
        data, offsets, counts = build_surfaces([[record]*i for i in range(9)])
        self.assertEqual(counts, list(range(9)))
        self.assertEqual(offsets, [sum(range(i))*RECORD_BYTES for i in range(9)])
        self.assertEqual(data, record*sum(range(9)))
        high, _offsets, high_counts = build_surfaces([[record]*355]+[[]]*8)
        self.assertEqual(high_counts[0], 355)
        self.assertEqual(len(high), 355*RECORD_BYTES)
        for invalid in ([[record]*65535]+[[]]*8, [[record]*250]*9, [[record[:-1]]]+[[]]*8, [[]]*8):
            with self.assertRaises(ValueError):
                build_surfaces(invalid)

    def test_reserved_physical_bank_does_not_alias_pcm_or_other_art(self):
        root = Path(__file__).resolve().parents[1]
        owners = [p.name for p in (root/'plugins/phobos/engine/src').rglob('*.c')
                  if re.search(rf'^#pragma bank {PHYSICAL_BANK}\s*$', p.read_text(), re.M)]
        self.assertEqual(owners, ['plane_surfaces_art.c'])
        self.assertNotIn(PHYSICAL_BANK, PCM_BANKS)


if __name__ == '__main__':
    unittest.main()
