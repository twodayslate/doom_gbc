"""Check original portal selection and the banked pair-directory format."""

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from plane_geometry import (build_plane_geometry, collect_edges,
                            compatible_rise_sectors, compatible_ceiling_sectors,
                            ceiling_finish_profiles, rise_finish_profiles, validate_plane_geometry)


BASE = (0, 128, b"FLOOR", b"CEIL", 160, 0, 0)
VERTICES = [(1, 1), (33, 17)]


def chunks(sectors, lines=None):
    return {
        "SECTORS": b"".join(struct.pack("<hh8s8shhh", *s) for s in sectors),
        "SIDEDEFS": b"".join(struct.pack("<hh8s8s8sH", 0, 0, b"-", b"-", b"-", i)
                             for i in range(len(sectors))),
        "LINEDEFS": b"".join(struct.pack("<7H", *line) for line in
                              (lines or [(0, 1, 0, 0, 0, 0, 1)])),
    }


def one_edge(other, canonical=None, special=0):
    source = chunks([BASE, other], [(0, 1, 0, special, 0, 0, 1)])
    return collect_edges(source, VERTICES, canonical)


def pack_level(level):
    empty = {"sectors": 2, "edges": [], "source_lines": []}
    return build_plane_geometry([level] + [empty] * 8)


class PlaneGeometryTests(unittest.TestCase):
    def rise_junction(self):
        sectors = [BASE, (8,) + BASE[1:], (24,) + BASE[1:]]
        source = chunks(sectors, [(0, 1, 24, 0, 0, 0, 2),
                                  (1, 2, 24, 0, 0, 1, 2)])
        source["SIDEDEFS"] = b"".join(
            struct.pack("<hh8s8s8sH", 0, 0, b"UPPER", b"LOWER", b"-", i)
            for i in range(3))
        return source

    def test_wall_retarget_requires_matching_materials_and_anchors(self):
        source = self.rise_junction()
        self.assertEqual(compatible_rise_sectors(source), {2})
        for field, value in ((0, 8), (1, 8), (2, b"OTHER"),
                             (3, b"OTHER"), (4, b"MASKED")):
            changed = dict(source)
            sides = list(struct.iter_unpack("<hh8s8s8sH", source["SIDEDEFS"]))
            sides[1] = tuple(value if j == field else v for j, v in enumerate(sides[1]))
            changed["SIDEDEFS"] = b"".join(struct.pack("<hh8s8s8sH", *s) for s in sides)
            with self.subTest(field=field):
                self.assertFalse(compatible_rise_sectors(changed))
        sectors = list(struct.iter_unpack("<hh8s8shhh", source["SECTORS"]))
        sectors[1] = (8, 144) + sectors[1][2:]
        source["SECTORS"] = b"".join(struct.pack("<hh8s8shhh", *s) for s in sectors)
        self.assertFalse(compatible_rise_sectors(source))

    def test_wall_retarget_rejects_movers_and_ambiguous_render_flags(self):
        for flags, special, tagged in ((16, 0, False), (24, 1, False), (24, 0, True)):
            source = self.rise_junction()
            source["LINEDEFS"] = b"".join(struct.pack("<7H", *line) for line in
                [(0, 1, 24, 0, 0, 0, 2), (1, 2, flags, special, 0, 1, 2)])
            if tagged:
                sectors = list(struct.iter_unpack("<hh8s8shhh", source["SECTORS"]))
                sectors[1] = sectors[1][:-1] + (7,)
                source["SECTORS"] = b"".join(struct.pack("<hh8s8shhh", *s) for s in sectors)
            with self.subTest(flags=flags, special=special, tagged=tagged):
                self.assertFalse(compatible_rise_sectors(source))

    def test_wall_retarget_bitmap_uses_canonical_sector_and_is_bounded(self):
        source = self.rise_junction()
        level = collect_edges(source, [(1, 1), (33, 17), (65, 1)], [1, 0, 2])
        data, metadata = pack_level(level)
        self.assertEqual(level["compatible_rise_sectors"], [2])
        at = metadata[0]["face_compat_offset"]
        self.assertEqual(data[at:at+32], bytes([4])+bytes(31))
        self.assertEqual(len(data), at+18*32)
        validate_plane_geometry(data)
        broken = bytearray(data)
        broken[at+31] = 128
        with self.assertRaises(AssertionError):
            validate_plane_geometry(broken)

    def test_lower_retarget_preserves_source_shade_and_valid_zero_anchor(self):
        source = self.rise_junction()
        source['VERTEXES'] = b''.join(struct.pack('<hh', *v) for v in
                                    [(1, 1), (33, 17), (65, 1)])
        sides = list(struct.iter_unpack('<hh8s8s8sH', source['SIDEDEFS']))
        source['SIDEDEFS'] = b''.join(struct.pack('<hh8s8s8sH',
            *s[:3], b'STONE3', *s[4:]) for s in sides)
        sectors = list(struct.iter_unpack('<hh8s8shhh', source['SECTORS']))
        sectors[1] = sectors[1][:4]+(255,)+sectors[1][5:]
        source['SECTORS'] = b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors)
        owners, anchors = rise_finish_profiles(source)
        self.assertEqual(owners, {2})
        self.assertEqual(anchors, [(0, 2, 128), (1, 2, 0)])
        self.assertFalse(rise_finish_profiles(source, [0, 0, 2])[0])
        del source['VERTEXES']
        self.assertFalse(rise_finish_profiles(source)[0])

    def test_lower_retarget_rejects_different_native_atlas_finishes(self):
        source = self.rise_junction()
        sides = list(struct.iter_unpack('<hh8s8s8sH', source['SIDEDEFS']))
        source['SIDEDEFS'] = b''.join(struct.pack('<hh8s8s8sH',
            *s[:3], b'STARG3', *s[4:]) for s in sides)
        sectors = list(struct.iter_unpack('<hh8s8shhh', source['SECTORS']))
        sectors[0] = sectors[0][:4]+(144,)+sectors[0][5:]
        source['SECTORS'] = b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors)
        self.assertFalse(rise_finish_profiles(source)[0])

    def ceiling_junction(self):
        source = self.rise_junction()
        sectors = [BASE, BASE, (0, 104)+BASE[2:]]
        source['SECTORS'] = b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors)
        return source

    def test_upper_finish_ignores_lower_art_but_preserves_upper_anchor(self):
        source = self.ceiling_junction()
        self.assertEqual(compatible_ceiling_sectors(source), {2})
        sides = list(struct.iter_unpack('<hh8s8s8sH', source['SIDEDEFS']))
        sides[1] = sides[1][:3]+(b'OTHER',)+sides[1][4:]
        source['SIDEDEFS'] = b''.join(struct.pack('<hh8s8s8sH', *s) for s in sides)
        source['LINEDEFS'] = b''.join(struct.pack('<7H', *line) for line in
            [(0, 1, 8, 0, 0, 0, 2), (1, 2, 24, 0, 0, 1, 2)])
        self.assertEqual(compatible_ceiling_sectors(source), {2})
        source['LINEDEFS'] = b''.join(struct.pack('<7H', *line) for line in
            [(0, 1, 8, 0, 0, 0, 2), (1, 2, 16, 0, 0, 1, 2)])
        self.assertFalse(compatible_ceiling_sectors(source))

    def test_upper_finish_rejects_offsets_materials_masks_and_movers(self):
        for field, value in ((0, 8), (1, 8), (2, b'OTHER'), (4, b'MASKED')):
            source = self.ceiling_junction()
            sides = list(struct.iter_unpack('<hh8s8s8sH', source['SIDEDEFS']))
            sides[1] = tuple(value if i == field else v for i, v in enumerate(sides[1]))
            source['SIDEDEFS'] = b''.join(struct.pack('<hh8s8s8sH', *s) for s in sides)
            with self.subTest(field=field):
                self.assertFalse(compatible_ceiling_sectors(source))
        source = self.ceiling_junction()
        sectors = list(struct.iter_unpack('<hh8s8shhh', source['SECTORS']))
        sectors[2] = sectors[2][:-1]+(1,)
        source['SECTORS'] = b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors)
        self.assertFalse(compatible_ceiling_sectors(source))

    def test_upper_bitmap_follows_lower_bitmaps_without_overlap(self):
        source = self.ceiling_junction()
        level = collect_edges(source, [(1, 1), (33, 17), (65, 1)], [1, 0, 2])
        data, metadata = pack_level(level)
        at = metadata[0]['ceil_compat_offset']
        self.assertEqual(at, metadata[0]['face_compat_offset']+9*32)
        self.assertEqual(data[at:at+32], bytes([4])+bytes(31))
        broken = bytearray(data)
        broken[at+31] = 128
        with self.assertRaises(AssertionError):
            validate_plane_geometry(broken)

    def test_mixed_upper_pegging_retains_actual_source_anchor(self):
        source = self.ceiling_junction()
        source['LINEDEFS'] = b''.join(struct.pack('<7H', *line) for line in
            [(0, 1, 0, 0, 0, 0, 2), (1, 2, 8, 0, 0, 1, 2)])
        self.assertFalse(compatible_ceiling_sectors(source))
        owners, anchors = ceiling_finish_profiles(source, texture_heights={'UPPER': 128})
        self.assertEqual(owners, {2})
        self.assertEqual(anchors, [(0, 2, 104), (1, 2, 0)])
        # Merged canonical fronts with conflicting actual anchors are unsafe.
        owners, _anchors = ceiling_finish_profiles(source, [0, 0, 2], {'UPPER': 128})
        self.assertFalse(owners)

    def test_rendered_sector_aliases(self):
        raised = (8,) + BASE[1:]
        self.assertFalse(one_edge(raised, [0, 0])["edges"])
        self.assertEqual(one_edge(raised, [1, 0])["edges"][0][-2:], (1, 0))

    def test_rendered_properties_and_moving_planes(self):
        cases = [
            (8,) + BASE[1:],
            (0, 160) + BASE[2:],
            BASE[:2] + (b"OTHER",) + BASE[3:],
            BASE[:3] + (b"F_SKY1",) + BASE[4:],
            BASE[:4] + (128,) + BASE[5:],
            BASE[:6] + (1,),
        ]
        for sector in cases:
            with self.subTest(sector=sector):
                self.assertEqual(len(one_edge(sector)["edges"]), 1)
        self.assertEqual(len(one_edge(BASE, special=1)["edges"]), 1)
        self.assertFalse(one_edge(BASE)["edges"])

    def test_complete_pair_includes_aligned_segments(self):
        vertices = VERTICES + [(16, 0), (16, 32), (32, 0), (32, 32)]
        source = chunks([BASE, (8,) + BASE[1:], (16,) + BASE[1:]], [
            (0, 1, 0, 0, 0, 0, 1),  # Irregular part of pair 0/1.
            (2, 3, 0, 0, 0, 0, 1),  # Aligned part of that same pair.
            (4, 5, 0, 0, 0, 0, 2),  # An entirely aligned pair stays native.
        ])
        level = collect_edges(source, vertices)
        self.assertEqual(level["source_lines"], [0, 1])
        self.assertEqual(level["edges"][1], (16, 0, 16, 32, -1, 0, 0, 1))
        data, metadata = pack_level(level)
        self.assertEqual(metadata[0]["references_count"], 2)
        directory, refs, records, count, sectors = struct.unpack_from("<5H", data)
        self.assertEqual(struct.unpack_from("<H", data, directory), (0,))
        self.assertEqual(data[directory+2:refs], bytes((0, 1, 2, 2)))
        self.assertEqual(data[refs:records], bytes((1, 0)))

    def test_junction_includes_adjacent_aligned_pair_and_all_its_segments(self):
        vertices = [(0, 0), (32, 16), (32, 48), (64, 0), (64, 32),
                    (96, 0), (96, 32)]
        source = chunks([BASE, (8,) + BASE[1:], (16,) + BASE[1:]], [
            (0, 1, 0, 0, 0, 0, 1),  # Original irregular pair 0/1.
            (1, 2, 0, 0, 0, 1, 2),  # Aligned third-sector exit at its vertex.
            (3, 4, 0, 0, 0, 1, 2),  # Complete the newly owned pair 1/2.
            (5, 6, 0, 0, 0, 0, 2),  # Disconnected aligned pair stays native.
        ])
        level = collect_edges(source, vertices)
        self.assertEqual(level["source_lines"], [0, 1, 2])
        self.assertEqual(level["edges"][1][-2:], (1, 2))
        self.assertEqual(level["edges"][2][-2:], (1, 2))
        data, metadata = pack_level(level)
        self.assertEqual(metadata[0]["references_count"], 4)
        validate_plane_geometry(data)

    def test_preserves_finite_endpoints_and_normal(self):
        edge = one_edge((8,) + BASE[1:])["edges"][0]
        self.assertEqual(edge, (1, 1, 33, 17, -1, 2, 0, 1))

    def test_inert_aligned_one_sided_and_zero_length(self):
        source = chunks([BASE, (8,) + BASE[1:]])
        for vertices in ([(16, 0), (16, 32)], [(16, 0), (16, 0)]):
            self.assertFalse(collect_edges(source, vertices)["edges"])
        source = chunks([BASE, (8,) + BASE[1:]], [(0, 1, 0, 0, 0, 0, 65535)])
        self.assertFalse(collect_edges(source, VERTICES)["edges"])

    def test_pair_validation_rejects_unknown_reference(self):
        level = one_edge((8,) + BASE[1:])
        data, _ = pack_level(level)
        validate_plane_geometry(data)
        corrupt = bytearray(data)
        refs = struct.unpack_from("<H", data, 2)[0]
        corrupt[refs] = 0  # A near sector cannot reference itself.
        with self.assertRaises(AssertionError):
            validate_plane_geometry(corrupt)

    def test_records_are_streamed_beyond_old_128_record_cache(self):
        level = one_edge((8,) + BASE[1:])
        level["edges"] *= 164
        level["source_lines"] *= 164
        data, metadata = pack_level(level)
        self.assertEqual(metadata[0]["count"], 164)
        self.assertEqual(metadata[0]["references_count"], 2)
        self.assertEqual(metadata[0]["boundary_bytes"], 1968)
        self.assertLessEqual(metadata[0]["index_cache_bytes"], 960)
        validate_plane_geometry(data)


if __name__ == "__main__":
    unittest.main()
