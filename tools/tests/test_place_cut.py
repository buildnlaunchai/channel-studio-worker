"""A painted set is cut into whole objects with the picture painted in behind them (tools/place_cut.py)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import place_cut as pc  # noqa: E402
import png_io  # noqa: E402


class PlaceCutTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        im = np.zeros((1080, 1920, 4))
        im[..., 3] = 1
        im[..., 0], im[..., 1], im[..., 2] = 0.55, 0.5, 0.45            # a wall
        im[600:, :, :3] = 0.7                                             # a floor
        im[100:900, 300:460, :3] = (0.3, 0.3, 0.32)                       # a pillar standing on it
        png_io.write_png(os.path.join(self.d, "still.png"), im)
        with open(os.path.join(self.d, "location.json"), "w") as fh:
            json.dump({"key": "hall", "horizon": 0.55}, fh)

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_objects_check(self):
        self.assertTrue(pc.check_objects([{"key": "a", "box": [0.5, 0.2, 0.4, 0.9]}]))
        self.assertEqual(pc.check_objects([{"key": "a", "box": [0.1, 0.1, 0.3, 0.9]}]), [])

    def test_cut(self):
        loc = pc.cut(self.d, [{"key": "pillar", "box": [0.15, 0.08, 0.25, 0.85]}], n=4, use_model=False, log=lambda m: None)
        d = loc["depth"]
        self.assertEqual(d["objects"], ["pillar"])
        obj = [e for e in d["layers"] if e.get("object") == "pillar"][0]
        x, y, w, h = obj["box"]
        self.assertTrue(280 <= x <= 320 and 140 <= w <= 200, obj["box"])     # the whole pillar, along its edges
        zs = [e["z"] for e in d["layers"]]
        self.assertEqual(zs, sorted(zs, reverse=True))                       # back to front
        back = png_io.read_rgba(os.path.join(self.d, d["layers"][0]["file"]))
        self.assertGreater(abs(float(back[400, 380, 0]) / 255 - 0.3), 0.08)  # the pillar is painted out behind it


if __name__ == "__main__":
    unittest.main()
