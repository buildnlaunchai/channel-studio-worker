import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import frame_check as fc  # noqa: E402
import shot_check  # noqa: E402

W, H = 640, 360


def dark():
    y, x = np.mgrid[0:H, 0:W]
    glow = np.clip(0.12 - 0.15 * np.sqrt(((x - W * 0.6) / W) ** 2 + ((y - H * 0.5) / H) ** 2), 0, 1)
    a = np.zeros((H, W, 3)) + np.array([14, 17, 22]) / 255 + glow[..., None] * np.array([0.2, 0.3, 0.25])
    return (np.clip(a, 0, 1) * 255).astype(np.uint8)


class EmptyFrames(unittest.TestCase):
    def test_a_background_alone_is_empty(self):
        self.assertTrue(fc.is_empty(dark()))
        self.assertTrue(fc.is_empty(np.full((H, W, 3), 240, np.uint8)))

    def test_one_thin_line_is_still_empty(self):
        a = dark()
        a[60:66, 380:560] = 230          # a short line of text, more or less
        self.assertTrue(fc.is_empty(a))

    def test_a_chart_or_a_figure_is_not(self):
        a = dark()
        a[120:330, 100:210] = (245, 176, 65)
        a[120:330, 280:390] = (46, 204, 113)
        self.assertFalse(fc.is_empty(a))
        b = np.full((H, W, 3), (239, 230, 210), np.uint8)     # a paper collage
        b[50:250, 50:300] = (255, 255, 250)
        for i in range(8):
            b[90 + i * 18:92 + i * 18, 70:280] = (140, 140, 140)
        self.assertFalse(fc.is_empty(b))


class TextChecks(unittest.TestCase):
    def shots(self, texts):
        return {"duration_s": 8, "shots": [{"id": "S1", "at_s": 0, "end_s": 8, "size": "wide", "kind": "title", "texts": texts}]}

    def test_overlapping_tiny_and_cut_text(self):
        r = shot_check.check(self.shots([
            {"text": "If you own the rocket", "box": [0.6, 0.2, 0.3, 0.1], "px": 40},
            {"text": "Project Suncatcher", "box": [0.62, 0.24, 0.3, 0.1], "px": 40},
            {"text": "source: Aviation Week", "box": [0.02, 0.92, 0.2, 0.03], "px": 14},
            {"text": "who profits", "box": [0.85, 0.5, 0.25, 0.1], "px": 60},
        ]))
        joined = " ".join(r["problems"])
        self.assertIn("overlap", joined)
        self.assertIn("14 px tall", joined)
        self.assertIn("cut by the edge", joined)

    def test_good_text_passes(self):
        r = shot_check.check(self.shots([{"text": "Who profits?", "box": [0.3, 0.4, 0.4, 0.12], "px": 72}]))
        self.assertTrue(r["ok"], r)


if __name__ == "__main__":
    unittest.main()
