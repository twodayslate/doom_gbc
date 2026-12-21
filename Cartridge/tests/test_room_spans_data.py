"""Finite source certificates must not turn a nearby portal into a wall."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from room_spans import room_record, CLOSED_FROM, CLOSED_TO

SECTOR = (0, 128, b"FLOOR", b"CEIL", 160, 0, 0)
MATERIALS = ["STONE", "SW1STONE"]
TEXTURES = {name: (64, 128) for name in MATERIALS}


def line(a, b, texture="STONE", other=65535):
    return a, b, texture, 0, other


class SourceRoomCertificates(unittest.TestCase):
    def rectangle(self):
        return [line((0, 0), (0, 128)), line((128, 0), (128, 128)),
                line((0, 0), (128, 0)), line((0, 128), (128, 128))]

    def record(self, lines):
        return room_record(lines, SECTOR, MATERIALS, TEXTURES)

    def test_complete_opaque_sides_close_their_corners(self):
        record = self.record(self.rectangle())
        self.assertEqual(len(record), 24)
        self.assertEqual(struct.unpack_from("<4H", record), (0, 128, 0, 128))
        for side in range(4):
            self.assertEqual(record[11 + 4 * side] & 48, CLOSED_FROM | CLOSED_TO)

    def test_partial_opaque_run_never_extends_across_its_neighbor(self):
        lines = self.rectangle()[1:] + [line((0, 0), (0, 32)),
                                       line((0, 32), (0, 128), other=1)]
        record = self.record(lines)
        self.assertEqual(tuple(record[8:11]), (0, 8, 0))
        # The old shared-corner rule extended this short run and the north
        # support plane, falsely covering the portal farther down the west.
        self.assertFalse(record[11] & (CLOSED_FROM | CLOSED_TO))
        self.assertFalse(record[19] & CLOSED_FROM)

    def test_switch_or_door_action_cannot_gain_a_fast_span(self):
        lines = self.rectangle()
        lines[0] = line((0, 0), (0, 128), "SW1STONE")
        record = self.record(lines)
        self.assertEqual(record[10], 255)
        self.assertFalse(record[19] & CLOSED_FROM)
        lines[0] = ((0, 0), (0, 128), "STONE", 1, 65535)
        self.assertEqual(self.record(lines)[10], 255)

    def test_interior_or_incomplete_boundary_refuses_all_spans(self):
        for lines in (self.rectangle() + [line((32, 32), (32, 96))],
                      self.rectangle()[1:]):
            self.assertTrue(all(self.record(lines)[10 + 4 * i] == 255 for i in range(4)))

    def test_subquarter_extent_cannot_claim_a_complete_corner(self):
        lines = [line((0, 0), (0, 127)), line((128, 0), (128, 127)),
                 line((0, 0), (128, 0)), line((0, 127), (128, 127))]
        self.assertTrue(all(not (self.record(lines)[11 + 4 * i] & 48) for i in range(4)))


if __name__ == "__main__":
    unittest.main()
