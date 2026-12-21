"""Check static alias identity and the exclusions needed by live sectors."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from plane_canonical import canonical_sector_ids, canonical_header


def sector(light=160, tag=0):
    return (0, 128, b'FLOOR', b'CEILING', light, 0, tag)


class CanonicalTests(unittest.TestCase):
    def test_identical_static_finishes_share_and_remain_idempotent(self):
        row = bytes((0, 16, 24, 0, 0, 5, 0, 2))
        actual = canonical_sector_ids([sector(), sector()], row * 2)
        self.assertEqual(actual[:2], bytes((0, 0)))
        self.assertTrue(all(actual[actual[i]] == actual[i] for i in range(256)))
        self.assertEqual(actual[254:], bytes((254, 255)))

    def test_different_authored_light_or_paving_stays_separate(self):
        row = bytearray((0, 16, 24, 0, 0, 5, 0, 2))
        self.assertEqual(canonical_sector_ids([sector(), sector(161)], row * 2)[:2], bytes((0, 1)))
        other = row.copy()
        other[5] = 6
        self.assertEqual(canonical_sector_ids([sector(), sector()], row + other)[:2], bytes((0, 1)))

    def test_independent_movers_locks_and_closed_sectors_do_not_merge(self):
        row = bytearray((0, 16, 24, 0, 0, 5, 0, 2))
        for options in ({'stages': {1}}, {'manual_doors': {1}}):
            self.assertEqual(canonical_sector_ids([sector(), sector()], row * 2, **options)[:2], bytes((0, 1)))
        self.assertEqual(canonical_sector_ids([sector(), sector(tag=1)], row * 2)[:2], bytes((0, 1)))
        for index in (3, 4):
            other = row.copy()
            other[index] = 1
            self.assertEqual(canonical_sector_ids([sector(), sector()], row + other)[:2], bytes((0, 1)))

    def test_same_height_ceiling_material_and_light_boundaries_remain_separate(self):
        row = bytearray((0, 16, 24, 0, 0, 5, 0, 2))
        red = row.copy()
        red[7] |= 32
        self.assertEqual(canonical_sector_ids([sector(), sector()], row + red)[:2], bytes((0, 1)))
        # Two red ceilings can share height and material while retaining a
        # visible source light boundary, such as a bright inset in a dim ring.
        self.assertEqual(canonical_sector_ids([sector(112), sector(255)], red * 2)[:2], bytes((0, 1)))

    def test_header_rejects_incomplete_or_noncanonical_maps(self):
        with self.assertRaises(ValueError):
            canonical_header([bytes(range(256))])
        row = bytearray(range(256))
        row[2], row[1] = 1, 0
        with self.assertRaises(ValueError):
            canonical_header([bytes(row)] * 9)

    def test_render_candidate_marker_is_not_a_real_sector(self):
        row = bytes((0, 16, 24, 0, 0, 5, 0, 2))
        result = canonical_sector_ids([sector()]*253, row*253)
        self.assertEqual(result[253], 253)
        with self.assertRaisesRegex(ValueError, 'renderer marker253'):
            canonical_sector_ids([sector()]*254, row*254)


if __name__ == '__main__':
    unittest.main()
