"""Analytic room/step fixtures validate the independent linedef oracle."""
import struct
import unittest

from test_source_bsp_render import LinedefOracle


def two_rooms(far_floor=0,near_ceil=80,far_ceil=80,missing_upper=False,double_sky=False):
    vertices=((0,0),(0,200),(100,200),(200,200),(200,0),(100,0))
    # Clockwise outer walls keep each room on the directed right side.
    lines=((0,1,0,65535),(1,2,0,65535),(2,3,1,65535),
           (3,4,1,65535),(4,5,1,65535),(5,0,0,65535),(5,2,1,0))
    sides=b"".join(struct.pack("<hh8s8s8sH",0,0,b"-" if missing_upper else b"UPPER",b"-",b"-",sector) for sector in (0,1))
    sectors=b"".join(struct.pack("<hh8s8s3h",floor,ceiling,b"FLOOR",b"F_SKY1" if double_sky else b"CEIL",160,0,0)
                     for floor,ceiling in ((0,near_ceil),(far_floor,far_ceil)))
    return LinedefOracle(dict(VERTEXES=b"".join(struct.pack("<2h",*point) for point in vertices),
                             LINEDEFS=b"".join(struct.pack("<7H",a,b,4 if left!=65535 else 0,0,0,right,left)
                                              for a,b,right,left in lines),
                             SIDEDEFS=sides,SECTORS=sectors))


class AnalyticReference(unittest.TestCase):
    def test_horizontal_planes_and_far_wall(self):
        oracle=two_rooms()
        self.assertEqual(oracle.sector_at(50,100),0)
        self.assertEqual(oracle.sector_at(150,100),1)
        ray=oracle.ray(50,100,0,9)
        for pixel,kind in ((2,"ceiling"),(56,"wall"),(110,"floor")):
            with self.subTest(pixel=pixel):
                self.assertEqual(oracle.surface(ray,41,pixel)["kind"],kind)
        self.assertAlmostEqual(oracle.terminal(ray,41)["depth"],150)

    def test_raised_floor_has_riser_and_visible_top(self):
        oracle=two_rooms(far_floor=32,near_ceil=128,far_ceil=128)
        ray=oracle.ray(50,100,0,9)
        self.assertEqual(oracle.surface(ray,41,100)["kind"],"riser")
        sample=oracle.surface(ray,41,70)
        self.assertEqual((sample["kind"],sample["sector"]),("floor",1))
        self.assertEqual(oracle.surface(ray,41,56)["kind"],"wall")

    def test_lower_ceiling_has_soffit_and_visible_bottom(self):
        oracle=two_rooms(near_ceil=128,far_ceil=64)
        ray=oracle.ray(50,100,0,9)
        self.assertEqual(oracle.surface(ray,41,2)["kind"],"soffit")
        sample=oracle.surface(ray,41,10)
        self.assertEqual((sample["kind"],sample["sector"]),("ceiling",1))

    def test_missing_directed_upper_keeps_original_ceiling(self):
        oracle=two_rooms(near_ceil=128,far_ceil=64,missing_upper=True)
        sample=oracle.surface(oracle.ray(50,100,0,9),41,2)
        self.assertEqual((sample["kind"],sample["sector"],sample["ink"]),("ceiling",1,0))
        self.assertEqual(sample["source_rule"],"missing_directed_upper")

    def test_shared_sky_does_not_create_a_soffit(self):
        oracle=two_rooms(near_ceil=128,far_ceil=64,double_sky=True)
        self.assertEqual(oracle.surface(oracle.ray(50,100,0,9),41,2)["kind"],"ceiling")

    def test_shared_sky_reveals_higher_far_wall(self):
        oracle=two_rooms(near_ceil=64,far_ceil=128,double_sky=True)
        self.assertEqual(oracle.surface(oracle.ray(50,100,0,9),41,0)["kind"],"wall")

    def test_closed_far_sector_blocks_at_its_front(self):
        oracle=two_rooms(far_floor=0,far_ceil=0)
        ray=oracle.ray(50,100,0,9)
        self.assertEqual(oracle.surface(ray,41,56)["kind"],"wall")
        self.assertAlmostEqual(oracle.terminal(ray,41)["depth"],50)


if __name__=="__main__":
    unittest.main()
