"""A frame drawn as a repeated 3x3 or 2x2 grid is found; a normal picture is not (tools/tile_check.py)."""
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
            self.assertEqual(tc.tiled(np.tile(small, (k, k))), k)

    def test_a_flat_frame_is_not_tiled(self):
        self.assertEqual(tc.tiled(np.zeros((360, 640))), 0)


if __name__ == "__main__":
    unittest.main()
