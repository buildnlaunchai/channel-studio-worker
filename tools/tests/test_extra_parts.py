"""Hub batch 5, phase 6a: a parts sheet may have optional extra parts — a grip hand, the lower part of a long coat or
skirt, a prop the character carries (a lantern) — in an optional extra row (or a fifth hand in the hands row). The
cutter takes them instead of failing ("found N rows", "found X of Y parts") and the rig uses them: the hand that holds
things grips, the coat hangs from the waist over the thighs and swings a little, and the prop is the character's own."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402

RICO8 = os.path.join(HERE, "fixtures", "rico-sheet-v8.png")


def lantern(h):
    """A lantern drawn in code: a handle, a dark cap, a yellow glass, a dark base (uint8 RGB on white)."""
    w = int(h * 0.62)
    img = np.full((h, w, 3), 255, np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    ink = np.array([22, 18, 13], np.uint8)
    handle = (np.abs(np.hypot((xx - w / 2) / (w * 0.3), (yy - h * 0.16) / (h * 0.14)) - 1) < 0.18) & (yy < h * 0.16)
    img[handle] = ink
    cap = (yy > h * 0.15) & (yy < h * 0.27) & (np.abs(xx - w / 2) < w * 0.32)
    glass = (yy >= h * 0.27) & (yy < h * 0.8) & (np.abs(xx - w / 2) < w * 0.28)
    base = (yy >= h * 0.8) & (yy < h * 0.92) & (np.abs(xx - w / 2) < w * 0.32)
    img[cap | base] = [60, 58, 54]
    img[glass] = [255, 210, 122]
    edge = (cap | glass | base) & ~(np.roll(cap | glass | base, 3, 0) & np.roll(cap | glass | base, -3, 0) & np.roll(cap | glass | base, 3, 1) & np.roll(cap | glass | base, -3, 1))
    img[edge] = ink
    return img


def sheet_with_extras(path, fifth_hand=False):
    """The real v8 sheet with an extra row (a grip hand: its own fist; the lower part of its jacket, as a skirt; a
    lantern), or with the grip hand as a fifth part of the hands row."""
    img = ps.read_sheet(RICO8).copy()
    found, lab, _ = ps.assign(ps.whiten(img), ps.LAYOUT_V2)
    def crop(p):
        x0, y0, x1, y1 = found[p]["box"]
        c = img[y0:y1, x0:x1].copy()
        c[~np.isin(lab[y0:y1, x0:x1], found[p]["labels"])] = 255
        return c
    fist = crop("hand-fist")
    torso = crop("torso-front")
    coat = torso[int(torso.shape[0] * 0.45):]                       # the jacket's lower half: its colors, its width
    lamp = lantern(int(fist.shape[0] * 1.6))
    if fifth_hand:
        x0, y0, x1, y1 = found["hand-fist"]["box"]
        nx = x1 + 60
        wide = np.full((img.shape[0], max(img.shape[1], nx + fist.shape[1] + 40), 3), 255, np.uint8)
        wide[:, :img.shape[1]] = img
        wide[y0:y0 + fist.shape[0], nx:nx + fist.shape[1]] = fist
        out = wide
    else:
        parts = [fist, coat, lamp]
        rh = max(p.shape[0] for p in parts) + 80
        row = np.full((rh, img.shape[1], 3), 255, np.uint8)
        gap = (img.shape[1] - sum(p.shape[1] for p in parts)) // (len(parts) + 1)
        x = gap
        for p in parts:
            y = (rh - p.shape[0]) // 2
            row[y:y + p.shape[0], x:x + p.shape[1]] = p
            x += p.shape[1] + gap
        out = np.vstack([img, row])
    png_io.write_png(path, np.dstack([out, np.full(out.shape[:2], 255, np.uint8)]))
    return path


class ExtraParts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.sheet = sheet_with_extras(os.path.join(cls.tmp, "extras.png"))
        cls.sheet5 = sheet_with_extras(os.path.join(cls.tmp, "five-hands.png"), fifth_hand=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_a_plain_sheet_cuts_exactly_as_before(self):
        pieces, rep = ps.cut_sheet(ps.read_sheet(RICO8))
        self.assertEqual(rep["layout"], "v2")
        self.assertFalse(set(pieces) & {"hand-grip", "coat-lower", "prop"})
        self.assertNotIn("extras", rep)

    def test_an_extra_row_is_cut_and_each_extra_is_recognised(self):
        pieces, rep = ps.cut_sheet(ps.read_sheet(self.sheet))
        self.assertEqual(rep["extras"], ["coat-lower", "hand-grip", "prop"])
        for p in ps.LAYOUT_V2:
            for part in p[1]:
                self.assertIn(part, pieces)                      # every usual part still found
        lamp = pieces["prop"]
        self.assertGreater(lamp.shape[0], lamp.shape[1])         # the lantern, upright

    def test_a_fifth_hand_in_the_hands_row_is_the_grip_hand(self):
        pieces, rep = ps.cut_sheet(ps.read_sheet(self.sheet5))
        self.assertEqual(rep.get("extras"), ["hand-grip"])
        self.assertIn("hand-fist", pieces)

    def test_no_coat_unless_the_look_has_one(self):
        # 9 Dec 2026: a "coat" hung from every waist; it is kept only when the character's look names one
        out = os.path.join(self.tmp, "built-nocoat")
        folder = cb.from_sheet(self.sheet, out, "rico", "Rico", log=lambda *_: None, face_input={"look": "a hero in a blue suit"})
        with open(os.path.join(folder, "rico", "rig.json")) as fh:
            rig = json.load(fh)
        for v in ("front", "three-quarter"):
            self.assertNotIn("coat", [b["id"] for b in rig["views"][v]["bones"]])
        self.assertTrue(ps.wears_coat("a long red dress") and not ps.wears_coat("blue suit, boots"))

    def test_the_rig_uses_them(self):
        out = os.path.join(self.tmp, "built")
        folder = cb.from_sheet(self.sheet, out, "rico", "Rico", log=lambda *_: None,
                               face_input={"look": "a lamplighter in a long brown coat"})
        with open(os.path.join(folder, "rico", "rig.json")) as fh:
            rig = json.load(fh)
        self.assertIn("grip", rig["slots"]["hand"]["states"])
        for v in ("front", "three-quarter"):
            bones = {b["id"]: b for b in rig["views"][v]["bones"]}
            self.assertEqual(bones["coat"]["piece"], "coat-lower")
            self.assertEqual(bones["coat"]["parent"], "pelvis")
            d = rig["views"][v]["draw"]
            self.assertLess(d.index("thigh_r"), d.index("coat"))        # over the thighs
            self.assertLess(d.index("coat"), d.index("torso"))          # under the torso
        self.assertIn("coat", rig["gaits"]["walk"]["bones"])
        self.assertEqual(rig["props"]["prop"]["piece"], "prop")
        self.assertLess(rig["props"]["prop"]["grip"][1], 0.3)           # held by its handle, near the top
        self.assertTrue(os.path.exists(os.path.join(folder, "rico", "pieces", "prop.png")))

    def test_a_sheet_without_extras_builds_no_coat_grip_or_prop(self):
        parts = {p: {"size": [10, 10], "joints": {}} for p in ps.CORE_PARTS}
        self.assertEqual(autorig.prop_parts(parts), [])
        self.assertEqual(autorig.prop_parts({**parts, "prop": {}, "prop-2": {}, "propeller": {}}), ["prop", "prop-2"])


if __name__ == "__main__":
    unittest.main()
