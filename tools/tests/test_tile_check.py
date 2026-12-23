"""A frame drawn as a repeated grid of any period is found; a normal picture is not (tools/tile_check.py)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tile_check as tc  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TileTest(unittest.TestCase):
    def picture(self):
        import cv2
        p = os.path.join(ROOT, "kits", "libraries", "caparison-rigs", "mira-hale", "thumbs", "three-quarter.png")
        im = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        rng = np.random.default_rng(3)
        base = cv2.resize(im, (640, 360)).astype(np.float32) if im is not None else rng.random((360, 640)) * 255
        yy, xx = np.mgrid[0:360, 0:640]
        return base * 0.6 + (xx * 0.2 + yy * 0.1) + rng.random((360, 640)) * 10

    def test_a_normal_frame(self):
        self.assertEqual(tc.tiled(self.picture()), 0)

    def test_tiled_frames(self):
        import cv2
        p = self.picture()
        for k in (3, 2):
            small = cv2.resize(p, (640 // k, 360 // k))
            dx, dy = tc.tiled(np.tile(small, (k, k)))
            self.assertAlmostEqual(dx, 640 // k, delta=8)
            self.assertAlmostEqual(dy, 360 // k, delta=8)

    def test_a_piece_repeated_at_any_period(self):
        # 4 Dec 2026: the Bezos video repeated a 780 x 380 piece of a 1920 x 1080 frame
        big = self.picture()
        frame = np.zeros((1080, 1920), np.float32)
        import cv2
        piece = cv2.resize(big, (1920, 1080))[:380, :780]
        for y in range(0, 1080, 380):
            for x in range(0, 1920, 780):
                frame[y:y + 380, x:x + 780] = piece[:min(380, 1080 - y), :min(780, 1920 - x)]
        dx, dy = tc.tiled(frame)
        self.assertAlmostEqual(dx, 780, delta=15)
        self.assertAlmostEqual(dy, 380, delta=15)

    def test_a_row_of_icons_is_not_tiled(self):
        p = self.picture()
        p[150:190, 60:580:40] = 255          # a row of bright marks across the picture: a design, not a grid
        self.assertEqual(tc.tiled(p), 0)

    def test_a_flat_frame_is_not_tiled(self):
        self.assertEqual(tc.tiled(np.zeros((360, 640))), 0)

    def snow_slope(self, shade, seed=0):
        # 21 Dec 2026, shot L085a: a clean snow slope, one soft shade line across it, a regular dashed orange trail
        import cv2
        yy = np.mgrid[0:360, 0:640][0].astype(np.float32)
        f = 240 - shade / (1 + np.exp(-(yy - 180) / 6))
        for x0 in range(-30, 640, 72):
            cv2.line(f, (x0, 250), (x0 + 40, 252), 200, 3)
        return f + np.random.default_rng(seed).normal(0, 1.0, f.shape)

    def test_a_snow_slope_with_a_dashed_trail_is_not_tiled(self):
        for shade in (10, 20, 30):
            self.assertEqual(tc.tiled(self.snow_slope(shade)), 0, f"shade {shade}")

    def test_smooth_ramps_are_not_tiled(self):
        yy, xx = np.mgrid[0:270, 0:480].astype(np.float32)
        for a, b in ((5, 40), (40, 5), (20, 20)):
            self.assertEqual(tc.tiled(200 + a * xx / 480 + b * yy / 270), 0, f"ramp {a}/{b}")

    def test_a_tiled_snow_slope_is_still_found(self):
        # the same low-contrast picture really drawn as a repeated grid is still caught
        import cv2
        small = cv2.resize(self.snow_slope(20).astype(np.float32), (320, 180))
        dx, dy = tc.tiled(np.tile(small, (2, 2)))
        self.assertAlmostEqual(dx, 320, delta=8)
        self.assertAlmostEqual(dy, 180, delta=8)


if __name__ == "__main__":
    unittest.main()
