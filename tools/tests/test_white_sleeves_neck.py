"""12 Dec 2026 (Vince, a Gemini sheet): white sleeves drawn with their outline left off on one side were cut away as
paper (hollow arms, grey bands painted on their ends), and a head drawn with a long stub of neck stood on the
torso's own neck (the neck showed twice as long as on the model sheet)."""
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import autorig  # noqa: E402
import character_build  # noqa: E402
import parts_sheet as ps  # noqa: E402

SHEET = os.path.join(os.path.dirname(__file__), "fixtures", "vince-gemini-sheet-a.png")


class WhiteSleeves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pieces, cls.report = ps.cut_sheet(ps.read_sheet(SHEET))

    def test_clean_paper_lifts_the_threshold(self):
        self.assertGreater(ps.paper_bg_min(ps.whiten(ps.read_sheet(SHEET))), 245)

    def test_every_row_is_found_whole(self):
        limbs = next(r for r in self.report["rows"] if r["row"] == "limbs")
        self.assertEqual(limbs["dropped"], [])

    def test_the_sleeves_are_solid(self):
        for part in ("upper-arm", "forearm"):
            a = self.pieces[part][..., 3]
            m = a > 0.5
            ys = np.where(m.any(1))[0]
            mid = m[ys[0] + len(ys) // 3: ys[0] + 2 * len(ys) // 3]
            # each row of the sleeve's middle is filled from its left edge to its right edge
            fill = [r[np.argmax(r): len(r) - np.argmax(r[::-1])].mean() for r in mid if r.any()]
            self.assertGreater(float(np.median(fill)), 0.95, part)

    def test_a_white_limb_gets_no_painted_bands(self):
        _, done = autorig.plain_joints(self.pieces)
        self.assertNotIn("upper-arm", done)
        self.assertNotIn("forearm", done)


class LongNeckStub(unittest.TestCase):
    def test_the_head_sits_by_its_chin_and_no_neck_warning(self):
        with tempfile.TemporaryDirectory() as d:
            character_build.from_sheet(SHEET, d, "vince", "Vince", log=lambda *_: None)
            import glob
            import json
            b = json.load(open(glob.glob(os.path.join(d, "built-*", "build.json"))[0]))
            hf = b["parts"]["head-front"]["joints"]
            # the seat is near the chin, not at the stub's end
            self.assertLess(hf["seat"][1] - hf["chin"][1], 0.12 * b["parts"]["head-front"]["size"][1])
            self.assertEqual([w for w in b["warnings"] if "neck" in w], [])


if __name__ == "__main__":
    unittest.main()


SHEET_A2 = os.path.join(os.path.dirname(__file__), "fixtures", "vince-gemini-sheet-a2.png")
SHEET_B2 = os.path.join(os.path.dirname(__file__), "fixtures", "vince-gemini-sheet-b2.png")


class GeminiPairsAndBack(unittest.TestCase):
    """Gemini draws an angry brow as a pair, and sheet B's back view was refused over a shirt's grey shading."""

    @classmethod
    def setUpClass(cls):
        cls.a, _ = ps.cut_sheet(ps.read_sheet(SHEET_A2))
        cls.b, _ = ps.cut_extras(ps.read_sheet(SHEET_B2))

    def test_a_pair_of_brows_becomes_one(self):
        from scipy import ndimage as ndi
        m = np.asarray(self.a["brow-angry"])[..., 3] > 0.5
        lab, n = ndi.label(ndi.binary_dilation(m, iterations=3))
        sizes = sorted(ndi.sum(m, lab, range(1, n + 1)), reverse=True)
        self.assertTrue(len(sizes) == 1 or sizes[1] < 0.45 * sizes[0])

    def test_the_back_view_colors_match(self):
        colors = [b for b, why in ps.pack_problems(self.a, self.b) if "colors" in why]
        self.assertEqual(colors, [])


class ShortLegsAndNeckSkin(unittest.TestCase):
    def test_a_short_leg_is_made_longer_not_wider(self):
        a, _ = ps.cut_sheet(ps.read_sheet(SHEET_A2))
        out, rep = autorig.normalise(a)
        self.assertGreater(rep["scales"]["leg"], 1.2)
        for p in ("thigh", "shin-front"):
            self.assertEqual(out[p].shape[1], a[p].shape[1])
            self.assertGreater(out[p].shape[0], 1.2 * a[p].shape[0])

    def test_a_darker_drawn_neck_takes_the_face_skin(self):
        a, _ = ps.cut_sheet(ps.read_sheet(SHEET_A2))
        _, done = autorig.match_neck_skin(a)
        self.assertIn("torso-side", done)


class WaistUnderALooseShirt(unittest.TestCase):
    def test_three_quarter_legs_spread_under_a_wide_torso(self):
        import glob
        import json
        with tempfile.TemporaryDirectory() as d:
            character_build.from_sheet(SHEET_A2, d, "vince", "Vince", log=lambda *_: None)
            m = json.load(open(glob.glob(os.path.join(d, "built-*", "parts.json"))[0]))
            rig = list(m["parts"]["character"].values())[0]["rig"]
            b = {x["id"]: x for x in rig["views"]["three-quarter"]["bones"]}
            hips = json.load(open(glob.glob(os.path.join(d, "built-*", "build.json"))[0]))["parts"]["hips"]["joints"]
            front = abs(hips["hip_l"][0] - hips["hip_r"][0])
            side = abs(b["thigh_l"]["at"][0] - b["thigh_r"]["at"][0])
            self.assertGreater(side / front, 0.6)
