"""Real depth and the animation map of a painted place (tools/place_depth.py, tools/place_anim.py, place_plates find)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import depth_planes  # noqa: E402
import place_anim  # noqa: E402
import place_depth  # noqa: E402
import place_plates as pp  # noqa: E402
import png_io  # noqa: E402


def picture(path):
    h, w = 512, 768
    y = np.linspace(0, 1, h)[:, None, None]
    img = np.zeros((h, w, 4))
    img[..., 3] = 1
    img[..., :3] = np.where(y < 0.5, np.array([0.3, 0.45, 0.8]) * (1 - y * 0.5), np.array([0.5, 0.4, 0.3]) * (0.6 + 0.4 * y))
    img[200:350, 300:400, :3] = [0.7, 0.2, 0.2]           # a box on the floor
    img[120:135, 100:115, :3] = [1.0, 0.85, 0.45]         # a warm lamp
    png_io.write_png(path, img)


class PlaceDepth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        pic = os.path.join(cls.d, "pic.png")
        picture(pic)
        cls.folder, _ = depth_planes.split(pic, cls.d, "yard", name="Yard", log=lambda *_: None)
        shutil.copy(pic, os.path.join(cls.folder, "still.png"))
        cls.loc = place_depth.make(cls.folder, n=8, use_model=False, log=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d)

    def test_layers_and_grid(self):
        d = self.loc["depth"]
        self.assertEqual(d["source"], "ground")
        self.assertGreaterEqual(len(d["layers"]), 3)
        self.assertEqual(d["layers"][0]["box"], [0, 0, 1920, 1080])                 # the back layer covers the frame
        zs = [L["z"] for L in d["layers"]]
        self.assertEqual(zs, sorted(zs, reverse=True))                              # back to front
        self.assertEqual(len(d["grid"]["z"]), 48 * 27)
        self.assertEqual(place_depth.check(self.folder), [])

    def test_the_stack_at_rest_is_the_picture(self):
        acc = None
        for L in self.loc["depth"]["layers"]:
            im = png_io.read_rgba(os.path.join(self.folder, L["file"])).astype(float) / 255
            x, y, w, h = L["box"]
            full = np.zeros((1080, 1920, 4))
            full[y:y + h, x:x + w] = im
            acc = full[..., :3] if acc is None else acc * (1 - full[..., 3:4]) + full[..., :3] * full[..., 3:4]
        base = png_io.read_rgba(os.path.join(self.folder, "base.png")).astype(float) / 255
        self.assertLess(float(np.abs(acc - base[..., :3]).mean()), 0.002)

    def test_the_feet_row_is_the_subject_plane(self):
        z = place_depth.where(self.loc, 0.5, self.loc["depth"]["feet_row"])
        self.assertLess(abs(z), 260)
        self.assertGreater(place_depth.where(self.loc, 0.5, 0.05), 2500)           # the sky is far

    def test_animation_map(self):
        auto = place_anim.auto(self.folder)
        self.assertTrue(any(s["kind"] == "glow" for s in auto["spots"]))
        bad = {"spots": [{"kind": "lava", "box": [0.9, 0.9, 0.3, 0.3]}]}
        self.assertEqual(len(place_anim.problems(bad)), 2)
        good = {"spots": [{"kind": "flame", "box": [0.4, 0.3, 0.1, 0.1], "strength": 0.8, "note": "the forge"},
                          {"kind": "snow", "box": [0, 0, 1, 1]}]}
        self.assertEqual(place_anim.problems(good), [])
        loc = place_anim.apply(self.folder, good)
        self.assertEqual(loc["life"]["schema"], "place-life/1")
        out = os.path.join(self.d, "sheet.png")
        place_anim.sheet(self.folder, out)
        self.assertTrue(os.path.isfile(out))


class FindSaysWhatIsMissing(unittest.TestCase):
    def test_an_old_painted_place_needs_depth_and_life(self):
        locs = [{"key": "forge", "name": "Forge", "words": "anvil fire", "made_for": "episode:e1", "location": {"synthetic": "split", "layers": []}},
                {"key": "lab", "name": "Lab", "words": "", "made_for": "episode:e1", "location": {"synthetic": "split", "layers": [],
                 "depth": {"layers": [{"file": "d00.png"}]}, "life": {"spots": [{"kind": "glow"}]}}}]

        def hub(tool, args):
            return {"locations": locs} if tool == "channel_locations" else {"openai_use": "on", "places_maker": "openai"}
        r = pp.find("c", "Forge", "anvil fire", hub_fn=hub, episode="e1")
        self.assertTrue(r["needs_depth"] and r["needs_life"])
        self.assertIn("upgrade", r["do"])
        r = pp.find("c", "Lab", hub_fn=hub, episode="e1")
        self.assertNotIn("needs_depth", r)


if __name__ == "__main__":
    unittest.main()
