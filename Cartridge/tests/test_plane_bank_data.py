"""Check map-local plane allocation and independent auxiliary bank bounds."""

from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from plane_data import pack_map_payloads, AUXILIARY_BANK, SURFACE_AUXILIARY_BANK
from plane_geometry import build_plane_map, collect_edges
from doom_sounds import PCM_BANKS
from import_episode import COLLISION_BANKS, SURFACE_DIRECTORY_BANKS


class PlaneBankTests(unittest.TestCase):
    def test_collision_pages_have_unique_exclusive_upper_banks(self):
        banks = set(COLLISION_BANKS)
        self.assertEqual(len(banks), len(COLLISION_BANKS))
        self.assertTrue(all(256 <= bank < 512 for bank in banks))
        self.assertTrue(banks.isdisjoint(PCM_BANKS))
        self.assertTrue(banks.isdisjoint(SURFACE_DIRECTORY_BANKS.values()))
        self.assertTrue(banks.isdisjoint((AUXILIARY_BANK, SURFACE_AUXILIARY_BANK)))

    def test_largest_map_moves_as_a_whole_and_local_order_is_preserved(self):
        maps = [bytes([i])*n for i, n in enumerate((1000, 3000, 6000, 2000, 2000, 2000, 1000, 1000, 1000))]
        main, aux, refs = pack_map_payloads(maps, 511)
        self.assertEqual(len(main), 13000)
        self.assertEqual(aux, maps[2])
        for payload, (bank, address) in zip(maps, refs):
            data = aux if bank+256 == AUXILIARY_BANK else main
            self.assertEqual(data[address % 0x4000:address % 0x4000+len(payload)], payload)
        _main, _aux, surface_refs = pack_map_payloads(maps, 502)
        self.assertEqual(surface_refs[2], (SURFACE_AUXILIARY_BANK-256, 0xc000))

    def test_allocation_rejects_overflow_and_reserved_audio_aliases(self):
        self.assertNotIn(AUXILIARY_BANK, PCM_BANKS)
        self.assertNotIn(SURFACE_AUXILIARY_BANK, PCM_BANKS)
        self.assertNotEqual(AUXILIARY_BANK, SURFACE_AUXILIARY_BANK)
        for payloads in ([bytes(17000)]+[b'']*8, [bytes(11000)]*3+[b'']*6):
            with self.assertRaises(ValueError):
                pack_map_payloads(payloads, 511)

    def test_complete_map_partition_can_fit_when_largest_first_cannot(self):
        sizes = (2010, 4215, 4230, 3255, 3285, 5325, 3630, 2550, 3375)
        maps = [bytes([i])*size for i, size in enumerate(sizes)]
        primary, auxiliary, refs = pack_map_payloads(maps, 502)
        self.assertLessEqual(len(primary), 16384)
        self.assertLessEqual(len(auxiliary), 16384)
        self.assertEqual(len(primary)+len(auxiliary), sum(sizes))
        for payload, (bank, address) in zip(maps, refs):
            raw = auxiliary if bank+256 == SURFACE_AUXILIARY_BANK else primary
            offset = address-0xc000
            self.assertEqual(raw[offset:offset+len(payload)], payload)

    def test_map_local_directory_records_and_two_compatibility_bitmaps(self):
        level = {'sectors': 2, 'edges': [(1, 1, 33, 17, -1, 2, 0, 1)],
                 'source_lines': [7], 'compatible_rise_sectors': [1],
                 'compatible_ceiling_sectors': [0]}
        data, _metadata = build_plane_map(level)
        directory, refs, records, count, sectors = struct.unpack_from('<5H', data)
        self.assertEqual((directory, refs, records, count, sectors), (10, 15, 17, 1, 2))
        self.assertEqual(struct.unpack_from('<H', data, directory), (0,))
        self.assertEqual(data[directory+2:refs], bytes((0, 1, 2)))
        self.assertEqual(data[refs:records], bytes((1, 0)))
        self.assertEqual(data[records+12:records+44], bytes((2,))+bytes(31))
        self.assertEqual(data[records+44:records+76], bytes((1,))+bytes(31))

    def test_only_aligned_portals_blocked_by_native_solids_gain_ownership(self):
        import numpy as np
        sectors = [(0, 128, b'F', b'C', 160, 0, 0), (8, 128, b'F', b'C', 160, 0, 0)]
        source = {'SECTORS': b''.join(struct.pack('<hh8s8shhh', *s) for s in sectors),
                  'SIDEDEFS': b''.join(struct.pack('<hh8s8s8sH', 0, 0, b'-', b'-', b'-', i) for i in range(2)),
                  'LINEDEFS': b''.join(struct.pack('<7H', *line) for line in
                     ((0, 1, 0, 0, 0, 0, 1), (2, 3, 0, 0, 0, 0, 1)))}
        points = [(16, 16), (48, 16), (64, 0), (64, 32)]
        grid = np.zeros((8, 8), dtype=np.uint8)
        self.assertFalse(collect_edges(source, points, grid=grid)['edges'])
        grid[0, 1] = 255
        result = collect_edges(source, points, grid=grid)
        # One blocked segment causes complete finite ownership of its pair.
        self.assertEqual(result['source_lines'], [0, 1])
        source['SECTORS'] = struct.pack('<hh8s8shhh', *sectors[0])*2
        self.assertEqual(collect_edges(source, points, grid=grid)['source_lines'], [0, 1])
        self.assertFalse(collect_edges(source, points, canonical=[0, 0], grid=grid)['edges'])


if __name__ == '__main__':
    unittest.main()
