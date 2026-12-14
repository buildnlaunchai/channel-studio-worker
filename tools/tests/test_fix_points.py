"""14 Dec 2026: a resized head or hips sent its crotch and neckless as empty points; the build skips them."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import autorig


class FixPoints(unittest.TestCase):
    def parts(self):
        return {"hips": {"size": [100, 60], "joints": {"hip_r": [30, 10], "crotch": 48.0}},
                "head-front": {"size": [80, 90], "joints": {"neck": [40, 85], "neckless": False}}}

    def test_empty_and_non_points_skipped_real_ones_kept(self):
        p, _ = autorig.apply_fixes(self.parts(), {}, {
            "hips": {"crotch": [None, None], "hip_r": [32, 12]},
            "head-front": {"neckless": [None, None], "neck": [41, 84]}})
        self.assertEqual(p["hips"]["joints"], {"hip_r": [32.0, 12.0], "crotch": 48.0})
        self.assertEqual(p["head-front"]["joints"], {"neck": [41.0, 84.0], "neckless": False})

    def test_a_point_outside_the_part_still_refused(self):
        with self.assertRaises(autorig.RigBuildError):
            autorig.apply_fixes(self.parts(), {}, {"hips": {"hip_r": [900, 12]}})

    def test_fix_point(self):
        self.assertEqual(autorig.fix_point([1, 2]), [1.0, 2.0])
        for bad in ([None, None], None, 3.5, True, [1], ["a", 2], [float("nan"), 1]):
            self.assertIsNone(autorig.fix_point(bad))


if __name__ == "__main__":
    unittest.main()
