"""Independent two-row RGB oracle and generated-data ownership checks."""

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from cartridge_art import world_palette
from flat_face_contrast import (BANK_BYTES, DATA_BANK, MATRIX_BYTES,
                                all_tables, matrix, palette_profiles,
                                red_lease_palettes, tables,
                                write_flat_face_contrast)


class FlatFaceContrastDataTests(unittest.TestCase):
    def test_every_world_and_lease_palette_matches_runtime_colors(self):
        world = np.frombuffer(bytes(world_palette())[128:], "<u2").reshape(21, 8, 4)
        gray = world.astype(np.uint32)
        levels = (2*(gray & 31) + 5*((gray >> 5) & 31) + (gray >> 10) + 4) >> 3
        gray = levels * (1 + 32 + 1024)
        profiles = palette_profiles()
        self.assertEqual(len(profiles), 42)
        for number, profile in enumerate(np.concatenate((world, gray))):
            self.assertEqual(profiles[number][:8], tuple(map(tuple, profile)))
            self.assertEqual(profiles[number][8],
                             (profile[5, 0], profile[5, 1],
                              profile[6, 2], profile[5, 2]))

    def test_all96768_pair_decisions_against_rgb888_two_row_means(self):
        ids, payload = tables()
        for number, palette in enumerate(p for profile in palette_profiles() for p in profile):
            # This oracle averages actual RGB888 rows before comparing them;
            # it does not call the generator's RGB555 sum implementation.
            colors = np.array([[(int(value) >> shift) & 31 for shift in (0, 5, 10)]
                               for value in palette]) * 8
            means = np.array([(colors[pair & 3] + colors[pair >> 2]) / 2
                              for pair in range(16)])
            expected = np.max(np.abs(means[:, None] - means[None]), axis=2) >= 8
            packed = payload[ids[number]*MATRIX_BYTES:(ids[number]+1)*MATRIX_BYTES]
            actual = np.unpackbits(np.frombuffer(packed, np.uint8),
                                   bitorder="little").reshape(16, 16)
            np.testing.assert_array_equal(actual, expected,
                                          err_msg=f"palette profile entry{number}")

    def test_threshold_pair_order_and_duplicate_inks(self):
        packed = matrix((0, 1, 2, 2))
        def bit(above, below):
            return (packed[above*2 + (below >> 3)] >> (below & 7)) & 1
        self.assertEqual(bit(0, 1), 0)       # Mean differs by only four RGB888 units.
        self.assertEqual(bit(0, 2), 1)       # Exactly eight is accepted.
        self.assertEqual(bit(2, 3), 0)       # Different ink IDs with identical RGB.
        for a in range(16):
            for b in range(16):
                self.assertEqual(bit(a, b), bit(b, a))
                self.assertEqual(bit(a, b), bit(((a & 3) << 2) | (a >> 2), b))

    def test_all_red_lease_pairs_match_actual_rgb_and_keep_legacy_ids(self):
        ids, red_ids, payload = all_tables()
        self.assertEqual(ids, tables()[0])
        self.assertEqual(len(red_ids), 42)
        for number, (profile, palette) in enumerate(zip(palette_profiles(), red_lease_palettes())):
            self.assertEqual(palette, (profile[5][0], profile[5][2],
                                       profile[5][1],
                                       profile[5][2] if number >= 21 else profile[4][2]))
            colors = np.array([[(int(value) >> shift) & 31 for shift in (0, 5, 10)]
                               for value in palette]) * 8
            means = np.array([(colors[pair & 3] + colors[pair >> 2]) / 2
                              for pair in range(16)])
            expected = np.max(np.abs(means[:, None] - means[None]), axis=2) >= 8
            packed = payload[red_ids[number]*MATRIX_BYTES:(red_ids[number]+1)*MATRIX_BYTES]
            actual = np.unpackbits(np.frombuffer(packed, np.uint8),
                                   bitorder="little").reshape(16, 16)
            np.testing.assert_array_equal(actual, expected,
                                          err_msg=f"red lease profile{number}")

    def test_red_feature_mappings_use_the_same_published_lease(self):
        from plane_palette_codes import gray, header, palette_codes, profile_sources
        world = np.frombuffer(bytes(world_palette()), "<u2")
        backgrounds = world[64:].reshape(21, 8, 4)
        objects = world[32:64].reshape(8, 4)
        maps = palette_codes(True)
        for mono in (False, True):
            bg, obj = (gray(backgrounds), gray(objects)) if mono else (backgrounds, objects)
            for light, profile in enumerate(bg):
                number = light + (21 if mono else 0)
                actual, _, _ = profile_sources(profile, True, mono)
                expected = np.array([profile[5, 0], profile[5, 2], profile[5, 1],
                                     profile[5, 2] if mono else profile[4, 2]])
                np.testing.assert_array_equal(actual, expected)
                self.assertEqual(tuple(actual), red_lease_palettes()[number])
                rgb = lambda p: np.stack([(p >> shift) & 31 for shift in (0, 5, 10)], axis=-1).astype(int)
                for source, encoded in zip(obj, maps[number, 16:24]):
                    distance = (((rgb(source)[:, None] - rgb(expected)[None])**2)*[3, 4, 2]).sum(-1)
                    observed = [(int(encoded) >> (2*ink)) & 3 for ink in range(4)]
                    np.testing.assert_array_equal(observed, distance.argmin(axis=1))
        checked = ROOT / "plugins/phobos/engine/include/plane_palette_codes.inc"
        self.assertEqual(checked.read_text(), header())

    def test_checked_in_outputs_are_deterministic_and_one_bank(self):
        ids, red_ids, payload = all_tables()
        self.assertEqual(len(ids), 378)
        self.assertEqual(len(payload) % MATRIX_BYTES, 0)
        self.assertLessEqual(len(payload), BANK_BYTES)
        count = len(payload)//MATRIX_BYTES
        self.assertEqual(set(ids+red_ids), set(range(count)))
        self.assertLessEqual(count, 256)
        chunks = [payload[i:i+MATRIX_BYTES] for i in range(0, len(payload), MATRIX_BYTES)]
        self.assertEqual(len(set(chunks)), count)
        with tempfile.TemporaryDirectory() as temporary:
            engine = Path(temporary)
            (engine / "include").mkdir()
            (engine / "src/data").mkdir(parents=True)
            write_flat_face_contrast(engine)
            checked = ROOT / "plugins/phobos/engine"
            for relative in ("include/flat_face_contrast_data.inc",
                             "src/data/flat_face_contrast_data.c"):
                self.assertEqual((engine / relative).read_bytes(),
                                 (checked / relative).read_bytes())

    def test_bank439_is_exclusive_and_excluded_from_audio_and_other_generators(self):
        from close_poses import BANKS
        from doom_sounds import PCM_BANKS, PCM_RESERVED_BANKS
        from opaque_cells import DATA_BANKS
        import import_episode
        self.assertEqual(DATA_BANK, 439)
        self.assertIn(DATA_BANK, PCM_RESERVED_BANKS)
        self.assertNotIn(DATA_BANK, PCM_BANKS)
        self.assertNotIn(DATA_BANK, DATA_BANKS)
        self.assertNotIn(DATA_BANK, BANKS)
        self.assertNotIn(DATA_BANK, import_episode.SURFACE_DIRECTORY_BANKS.values())
        owner = ROOT / "plugins/phobos/engine/src/data/flat_face_contrast_data.c"
        owners = [p for p in (ROOT / "plugins/phobos/engine/src").rglob("*.c")
                  if f"#pragma bank {DATA_BANK}\n" in p.read_text()]
        self.assertEqual(owners, [owner])


if __name__ == "__main__":
    unittest.main()
