"""4 Dec 2026 (Snowy Studio): four things that still looked wrong on a built character.

1. The neck: a neck drawn on the torso inside a hood or a high collar (the hood rises as high as the neck in
   three-quarter) was not found, so the rig fell back to a head with its own neck sunk behind the collar.
2. The legs: facing us they stood glued together; now each thigh splays out a little (the shin back upright).
3. The palms: every hand piece is the right hand; ChatGPT's open hand is a left hand (its thumb on the right of
   the picture), so a raised palm showed its thumb on the wrong side. Palm hands drawn that way are mirrored.

Needs numpy and scipy (Pillow for the stand-in sheet); no Remotion."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import rig_library as rl  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
RICO_V8 = os.path.join(FIX, "rico-sheet-v8.png")
TORSO = os.path.join(FIX, "rico-torso-neck.png")
SKIN = np.array([0.9, 0.7, 0.55])


def hooded_torso(hood_high=True):
    """A torso in three-quarter: a green coat, a skin neck at the top, and (hood_high) a hood rising beside the neck
    as high as the neck's top, so the top band is half hood, half neck."""
    h, w = 220, 200
    a = np.zeros((h, w, 4))
    green = [0.25, 0.35, 0.22, 1.0]
    a[40:210, 20:180] = green                                  # the coat
    a[8:60, 95:130] = [*SKIN, 1.0]                             # the neck, flat at the top
    if hood_high:
        a[6:70, 30:92] = green                                 # the hood standing behind, as high as the neck
    return a


class NeckInAHood(unittest.TestCase):
    def test_a_neck_beside_a_high_hood_is_found(self):
        n = autorig.torso_neck(hooded_torso(), SKIN)
        self.assertIsNotNone(n)
        self.assertAlmostEqual(n["top"][0], 112, delta=4)
        self.assertAlmostEqual(n["top"][1], 9, delta=3)
        self.assertAlmostEqual(n["width"], 35, delta=5)

    def test_a_plain_neck_still_found_the_old_way(self):
        n = autorig.torso_neck(hooded_torso(hood_high=False), SKIN)
        self.assertIsNotNone(n)
        self.assertAlmostEqual(n["width"], 35, delta=3)

    def test_no_neck_is_still_no_neck(self):
        a = hooded_torso()
        a[8:60, 95:130] = [0.25, 0.35, 0.22, 1.0]                  # the neck painted over in the coat's color
        self.assertIsNone(autorig.torso_neck(a, SKIN))


class PalmHands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pieces = ps.cut_sheet(ps.read_sheet(RICO_V8))[0]

    def test_chatgpt_s_open_hand_is_a_left_hand(self):
        hand = self.pieces["hand-open"]
        self.assertEqual(autorig.thumb_side(hand), "right")
        self.assertEqual(autorig.thumb_side(np.ascontiguousarray(np.asarray(hand)[:, ::-1])), "left")

    def test_palm_hands_become_the_right_hand_and_the_ok_and_peace_follow(self):
        pieces = dict(self.pieces)
        pieces["hand-ok"] = pieces["hand-open"]
        pieces["hand-peace"] = pieces["hand-point"]
        out, flipped = autorig.right_hands(pieces)
        self.assertEqual(flipped, ["hand-open", "hand-ok", "hand-peace"])
        self.assertEqual(autorig.thumb_side(out["hand-open"]), "left")
        for p in ("hand-relaxed", "hand-point", "hand-fist"):
            self.assertIs(out[p], pieces[p], p)                    # the back of the hand reads right either way
        again, more = autorig.right_hands(out)
        self.assertEqual(more, [])                                 # a right hand is left as it is

    def test_the_prompts_ask_for_the_right_hand(self):
        for p in (ps.prompt("Lena"), ps.extras_prompt("Lena")):
            self.assertIn("RIGHT hand", p)
            self.assertIn("THUMB on the LEFT", p)


class BuiltRico(unittest.TestCase):
    """Rico from his ChatGPT sheet and his torso-with-neck picture."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder = cb.from_sheet(RICO_V8, cls.tmp, "rico", "Rico", "upload", "dec4-rico", torso_path=TORSO, log=lambda *_: None)
        cls.build = json.load(open(os.path.join(cls.folder, "build.json")))
        cls.cdir = os.path.join(cls.folder, cls.build["character"])
        cls.rig = json.load(open(os.path.join(cls.cdir, "rig.json")))
        cls.sizes = rl.piece_sizes(os.path.join(cls.cdir, "pieces"))

    def bone(self, view, bid):
        return next(b for b in self.rig["views"][view]["bones"] if b["id"] == bid)

    def test_the_palm_was_mirrored(self):
        self.assertIn("hand-open", self.build["cut"]["hands_mirrored"])

    def test_facing_us_the_legs_stand_apart_with_the_feet_flat(self):
        lean = autorig._axis(self.build["parts"]["thigh"]["joints"]["top"], self.build["parts"]["thigh"]["joints"]["bottom"])
        self.assertAlmostEqual(self.bone("front", "thigh_r").get("rot", 0) - lean, autorig.LEG_SPLAY, delta=0.02)
        self.assertAlmostEqual(self.bone("front", "thigh_l").get("rot", 0) + lean, -autorig.LEG_SPLAY, delta=0.02)
        self.assertEqual(self.bone("front", "shin_r")["rot"], -autorig.LEG_SPLAY)
        self.assertEqual(self.bone("front", "shin_l")["rot"], autorig.LEG_SPLAY)
        self.assertNotIn("rot", self.bone("three-quarter", "shin_r"))   # side-on the legs are as they were
        P = rl.rig_pose(self.rig, "front", self.sizes)
        pin = lambda b, piece, j: rl.apply_affine(P[b]["image"], *self.build["parts"][piece]["joints"][j])  # noqa: E731
        knees = pin("shin_l", "shin-front", "top")[0] - pin("shin_r", "shin-front", "top")[0]
        hips = pin("thigh_l", "thigh", "top")[0] - pin("thigh_r", "thigh", "top")[0]
        self.assertGreater(knees, hips + 10)                       # the knees further apart than the hips

    def test_the_head_sits_on_the_drawn_neck(self):
        for v in ("front", "three-quarter"):
            d = self.rig["views"][v]["draw"]
            self.assertLess(d.index("torso"), d.index("head"), v)
        self.assertTrue(all(r["ok"] for r in self.build["neck"].values()), self.build["neck"])


class Rebuild(unittest.TestCase):
    """A character built before these rules, built again from its own pieces (no sheet)."""

    def test_rebuild_keeps_the_face_and_applies_the_new_rules(self):
        tmp = tempfile.mkdtemp()
        old = cb.from_sheet(RICO_V8, tmp, "rico", "Rico", "upload", "dec4-old", torso_path=TORSO, log=lambda *_: None)
        new = cb.rebuild(old, os.path.join(tmp, "new"), log=lambda *_: None)
        b0 = json.load(open(os.path.join(old, "build.json")))
        b1 = json.load(open(os.path.join(new, "build.json")))
        r0 = json.load(open(os.path.join(old, b0["character"], "rig.json")))
        r1 = json.load(open(os.path.join(new, b1["character"], "rig.json")))
        for v in ("front", "three-quarter"):
            f0 = {b["id"]: b for b in r0["views"][v]["bones"]}
            f1 = {b["id"]: b for b in r1["views"][v]["bones"]}
            for k in ("eye_r", "eye_l", "brow_r", "brow_l", "mouth"):
                self.assertEqual(f0[k]["at"], f1[k]["at"], (v, k))
        self.assertEqual(r0["pieces"]["eye-open"]["scale"], r1["pieces"]["eye-open"]["scale"])
        self.assertEqual(b1["hands_mirrored"], [])                 # already the right hand
        self.assertTrue(b1["neck"])                                # the drawn neck found again
        self.assertEqual(sorted(r0["views"]), sorted(r1["views"]))


if __name__ == "__main__":
    unittest.main()


class LongHairSeat(unittest.TestCase):
    """9 Dec 2026: a head with long hair hanging below the chin sits on the neck by its jaw, not by the hair's ends."""

    def test_long_hair_chin_and_cut(self):
        import numpy as np
        import autorig as ar
        h, w = 200, 140
        a = np.zeros((h, w, 4))
        a[10:190, 10:130] = [0.35, 0.2, 0.1, 1.0]                 # hair, down to the shoulders
        yy, xx = np.mgrid[0:h, 0:w]
        face = ((yy - 75) / 55.0) ** 2 + ((xx - 70) / 40.0) ** 2 <= 1
        a[face] = [0.95, 0.75, 0.6, 1.0]                            # the face ends at y 130
        m = a[..., 3] > 0.5
        chin = ar.long_hair_chin(a, m, [0.95, 0.75, 0.6])
        self.assertIsNotNone(chin)
        self.assertLess(chin, 140)
        cut = ar.chin_cut(m, chin)
        self.assertFalse(cut[170:].any())
        short = a.copy()
        short[135:, :, 3] = 0                                       # short hair: nothing hangs below the chin
        self.assertIsNone(ar.long_hair_chin(short, short[..., 3] > 0.5, [0.95, 0.75, 0.6]))
