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


if __name__ == "__main__":
    unittest.main()
