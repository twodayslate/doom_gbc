"""Check mixed floor color continuity and generated palette reproducibility."""

import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from cartridge_art import world_palette
from door_probes import billboard_shades, shade_table


class WorldPaletteTests(unittest.TestCase):
    def test_dry_half_of_mixed_floor_matches_every_lit_dry_deck(self):
        # A hardware palette is shared by blue and dry pixels in edge tiles.
        # Their dry ink must remain the adjoining pure floor's exact color
        # in all five room palettes, four light levels, and geometry mode.
        palettes = np.frombuffer(world_palette()[128:], '<u2').reshape(-1, 8, 4)
        self.assertEqual(len(palettes), 21)
        for index, palette in enumerate(palettes):
            with self.subTest(profile=index):
                self.assertEqual(palette[3, 0], palette[5, 2])
                self.assertNotEqual(palette[3, 1], palette[3, 0])

    def test_checked_in_palette_and_remap_tables_reproduce(self):
        engine = ROOT / 'plugins/phobos/engine'
        episode = (engine / 'include/episode.inc').read_text()
        match = re.search(r'art_world_palette=\{BANK\((\w+)\),\1\+(\d+)\};', episode)
        self.assertIsNotNone(match)
        pack, offset = match.group(1), int(match.group(2))
        data = bytes(int(v, 16) for v in re.findall(r'0x([0-9a-fA-F]{2})',
                     (engine / f'src/data/{pack}.c').read_text()))
        expected = bytes(world_palette())
        self.assertEqual(data[offset:offset+len(expected)], expected)
        for filename, generator in [('door_shades.inc', shade_table),
                                     ('billboard_shades.inc', billboard_shades)]:
            with self.subTest(table=filename):
                self.assertEqual((engine / 'include' / filename).read_text(),
                                 generator(expected))


if __name__ == '__main__':
    unittest.main()
