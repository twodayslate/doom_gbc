import unittest
import numpy as np
from benchmark_fidelity import pixel_scores
from score import scores, pair, difference, surfaces


class TestComparison(unittest.TestCase):
    def test_two_levels_in_every_channel(self):
        base = np.zeros((1, 4, 3), np.uint8)
        frame = np.array([[[7, 7, 7], [16, 20, 23], [0, 24, 0], [0, 0, 255]]], np.uint8)
        for a, b in [(base, frame), (frame, base)]:
            self.assertEqual(difference(a, b).tolist(), [[0, 2, 3, 31]])
            result = scores(a, b)
            self.assertEqual(result["pass50"], 1)
            self.assertEqual(result["exact555_pct"], 25)
            self.assertEqual(result["exact888_pct"], 0)

    def test_legacy_compatibility(self):
        rng = np.random.default_rng(516)
        pc = rng.integers(0, 256, (200, 320, 3), dtype="u1")
        gb = rng.integers(0, 256, (144, 160, 3), dtype="u1")
        for grid in ("native", "pc-4x4", "pc-8x8"):
            old = pixel_scores(gb, pc, grid)
            result = scores(*pair(pc[:168], gb[:112], grid))
            for new, prev in (
                ("match_pct", "match_pct"),
                ("exact555_pct", "exact_rgb555_pct"),
                ("mirror_pct", "mirrored_pct"),
                ("exact888_pct", "exact_rgb888_pct"),
            ):
                self.assertAlmostEqual(result[new], old[prev])

    def test_both_reduced_and_mirrored_control(self):
        pc = np.zeros((168, 320, 3), np.uint8)
        pc[:, :160] = 255
        gb = np.zeros((112, 160, 3), np.uint8)
        gb[:, :80] = 255
        a, b = pair(pc, gb, "both-4x4")
        self.assertEqual(a.shape, (28, 40, 3))
        self.assertEqual(scores(a, b)["matches"], 1120)
        self.assertEqual(scores(a, b)["mirror_pct"], 0)

    def test_masks_partition_image(self):
        labels = np.full((168, 320), 1, np.uint8)
        labels[:, 160:] = 4
        labels[:, 240:] = 5
        masks = dict(surfaces(labels))
        self.assertTrue(np.all(np.sum(list(masks.values()), axis=0) == 1))
        self.assertEqual(masks["boundary"].sum(), 224)
        self.assertEqual(masks["wall"].sum(), 79 * 112)


if __name__ == "__main__":
    unittest.main()
