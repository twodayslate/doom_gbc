"""Check the packed wall directions without relying on a particular map."""

import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fast_materials as fm


class MaterialTest(unittest.TestCase):
    def test_opposite_normals_and_light(self):
        # Lines follow the four axes. The back sides see the opposite normal.
        points = [(0, 0), (0, -80), (0, 80), (-80, 0), (80, 0)]
        textures = [b"STARTAN", b"PIPE", b"LITE", b"WOOD"]
        chunks = {
            "VERTEXES": b"".join(struct.pack("<hh", *p) for p in points),
            "SECTORS": b"".join(
                struct.pack("<hh8s8shhh", 0, 96, b"F", b"C", light, 0, 0)
                for light in (160, 128, 112, 192)
            ),
            "LINEDEFS": b"".join(
                struct.pack("<7H", 0, i + 1, 0, 0, 0, 2 * i, 2 * i + 1)
                for i in range(4)
            ),
            "SIDEDEFS": b"".join(
                struct.pack("<hh8s8s8sH", 0, 0, b"METAL", b"-", t, side)
                for t in textures
                for side in (0, 1)
            ),
        }
        with patch.object(fm, "level_chunks", return_value=chunks):
            packed = fm.classify(None, 1)
        self.assertEqual(
            packed,
            [
                fm.ALLOY | fm.OLIVE << 4,
                fm.LIGHT | fm.BRONZE << 4,
                fm.OLIVE | fm.STEEL << 4,
                fm.BRONZE | fm.LIGHT << 4,
                fm.DARK * 17,
                fm.DARK * 17,
                fm.STEEL * 17,
                fm.STEEL * 17,
            ],
        )


if __name__ == "__main__":
    unittest.main()
