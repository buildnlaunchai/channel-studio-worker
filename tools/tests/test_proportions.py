"""Proportions of an uploaded rig (autorig.normalise): ChatGPT draws each row of a parts sheet at its
own scale, so on the real Rico sheet the arms and hands came out ~30 % too big (wrists at the knees,
a hand nearly head-sized). The limbs are brought to the body's scale; a sheet drawn in proportion
(Desmond) is left exactly as it is. Also: the Hand on hip target, the run's arms, the resampler.
Needs numpy and scipy only (no Pillow, no Remotion).
"""
import json
import math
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
import rig_cutout as rc  # noqa: E402
import rig_library as rl  # noqa: E402

RICO = os.path.join(HERE, "fixtures", "rico-parts-sheet.png")
DESMOND = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "samples", "desmond-parts-sheet.png")
BUILD = "11111111-2222-4333-8444-555555555555"
_CUT = {}


def cut(path):
    if path not in _CUT:
        _CUT[path] = ps.cut_sheet(ps.read_sheet(path))[0]
    return dict(_CUT[path])


def ratios(pieces):
    pr = autorig.proportions(pieces)
    return {"arm": pr["arm"] / pr["shoulder_hip"], "hand": pr["hand"] / pr["head"], "cuff": pr["wrist"] / pr["cuff"],
            "leg": pr["leg"] / pr["torso"], "hand_face": pr["hand"] / pr["face"]}


def grow(pieces, parts, k):
    out = dict(pieces)
    for p in parts:
        out[p] = autorig.resize_rgba(pieces[p], k)
    return out


HANDS = [f"hand-{s}" for s in autorig.HAND_STATES]


class NormaliseTest(unittest.TestCase):
    def test_a_sheet_drawn_in_proportion_is_left_as_it_is(self):
        pieces = cut(DESMOND)
        out, rep = autorig.normalise(pieces)
        self.assertEqual(rep["scales"], {"arm": 1.0, "hand": 1.0, "leg": 1.0})
        self.assertTrue(all(out[p] is pieces[p] for p in pieces))         # the very same pictures

    def test_rico_arms_and_hands_come_to_the_body_scale(self):
        pieces = cut(RICO)
        before = ratios(pieces)
        self.assertGreater(before["arm"], 1.25)                            # the wrist hung at the knees
        out, rep = autorig.normalise(pieces)
        self.assertAlmostEqual(rep["scales"]["arm"], 0.66, delta=0.03)      # from the jacket's own shoulder line
        self.assertEqual(rep["scales"]["leg"], 1.0)
        after = ratios(out)
        lo, hi = autorig.ARM_BAND
        self.assertTrue(lo <= after["arm"] <= hi, after)                  # at rest the wrist is near the hip line
        # 4 Dec 2026: Rico's hands kept the arm's scale (0.66 of his face); they now come down to the body's size
        self.assertLess(rep["scales"]["hand"], rep["scales"]["arm"])
        lo, hi = autorig.HAND_FACE_BAND
        self.assertTrue(lo - 0.01 <= after["hand_face"] <= hi, after)     # a hand well under the face
        self.assertLessEqual(rep["ratios"]["hand/shoulder-hip"], autorig.HAND_BODY_MAX + 0.01, rep["ratios"])
        self.assertLessEqual(after["cuff"], autorig.CUFF_MAX, after)
        for p in ("head-front", "torso-front", "hips", "thigh", "shin-front", "eye-open", "mouth-a"):
            self.assertIs(out[p], pieces[p], p)                           # the body and the face never change
        w0, h0 = pieces["upper-arm"].shape[1], pieces["upper-arm"].shape[0]
        w1, h1 = out["upper-arm"].shape[1], out["upper-arm"].shape[0]
        self.assertAlmostEqual(w1 / w0, h1 / h0, delta=0.02)               # scaled as a picture, width with length

    def test_limbs_drawn_too_big_or_too_small_are_brought_back(self):
        base = cut(DESMOND)
        cases = {
            "arms and hands 1.45x": (grow(base, ("upper-arm", "forearm", *HANDS), 1.45), "arm"),
            "arms 0.65x": (grow(base, ("upper-arm", "forearm"), 0.65), "arm"),
            "hands 1.9x": (grow(base, HANDS, 1.9), "hand"),
            "legs 1.6x": (grow(base, ("thigh", "shin-front", "shin-side"), 1.6), "leg"),
        }
        for name, (pieces, what) in cases.items():
            with self.subTest(name):
                out, rep = autorig.normalise(pieces)
                r = ratios(out)
                self.assertNotEqual(rep["scales"][what], 1.0)
                self.assertTrue(autorig.ARM_BAND[0] <= r["arm"] <= autorig.ARM_BAND[1], r)
                self.assertTrue(autorig.HAND_FACE_BAND[0] - 0.01 <= r["hand_face"] <= autorig.HAND_FACE_BAND[1] + 0.01, r)
                self.assertLessEqual(r["cuff"], autorig.CUFF_MAX / autorig.CUFF_SQUEEZE_MIN + 0.01, r)
                self.assertTrue(autorig.LEG_BAND[0] <= r["leg"] <= autorig.LEG_BAND[1], r)

    def test_small_cartoon_hands_stay_small(self):
        # Desmond's hands are half his head: a style, never made bigger by the head rule
        r = ratios(cut(DESMOND))
        self.assertLess(r["hand"], 0.6)
        _, rep = autorig.normalise(cut(DESMOND))
        self.assertEqual(rep["scales"]["hand"], 1.0)

    def test_resize_keeps_the_outline_clean(self):
        a = np.zeros((40, 60, 4))
        a[10:30, 10:50] = [0.8, 0.2, 0.2, 1.0]
        self.assertIs(autorig.resize_rgba(a, 1.0), a)
        b = autorig.resize_rgba(a, 0.5)
        self.assertEqual(b.shape[:2], (20, 30))
        edge = b[(b[..., 3] > 0.05) & (b[..., 3] < 0.95)]
        self.assertTrue(edge.size)
        self.assertLess(float(np.abs(edge[:, :3] - [0.8, 0.2, 0.2]).max()), 0.02)   # soft edge, same color: no fringe
        self.assertEqual(float(b[0, 0, 3]), 0.0)


class PoseTest(unittest.TestCase):
    def test_hand_on_hip_target(self):
        for path, lowered in ((DESMOND, False), (RICO, True)):
            with self.subTest(os.path.basename(path)):
                pieces, _ = autorig.normalise(cut(path))
                parts = autorig.measure(pieces)
                J = {p: v["joints"] for p, v in parts.items()}
                size = {p: v["size"] for p, v in parts.items()}
                tj = J["torso-front"]
                tw, th = size["torso-front"]
                old = [round(tj["shoulder_r"][0] - 0.02 * tw, 1), round(tj["waist"][1] - 0.04 * th, 1)]
                new = autorig.hand_on_hip_target(J, size)
                if not lowered:
                    self.assertEqual(new, old)                               # Desmond: as before
                    continue
                self.assertGreater(new[1], old[1])                          # lower, down the body's side
                self.assertEqual(new[0], old[0])
                hip_line = tj["waist"][1] + (J["hips"]["hip_r"][1] - J["hips"]["waist"][1])
                self.assertLessEqual(new[1], hip_line + 0.1)

    def test_rico_rig_hand_on_hip_elbow_out_and_run_pumps(self):
        d = tempfile.mkdtemp()
        try:
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", BUILD, log=lambda *_: None)
            with open(os.path.join(folder, "build.json")) as fh:
                b = json.load(fh)
            self.assertAlmostEqual(b["proportions"]["scales"]["arm"], 0.66, delta=0.03)
            cdir = os.path.join(folder, "rico")
            with open(os.path.join(cdir, "rig.json")) as fh:
                rig = json.load(fh)
            sizes = rc.piece_sizes(cdir)
            pt = lambda P, bone: (P[bone]["frame"][4], P[bone]["frame"][5])         # noqa: E731

            # at rest the wrist hangs near the hip line, not at the knee
            rest = rl.rig_pose(rig, "front", sizes)
            wrist, hip, knee = pt(rest, "hand_r")[1], pt(rest, "thigh_r")[1], pt(rest, "shin_r")[1]
            self.assertLess(abs(wrist - hip), 0.25 * (knee - hip))

            # Hand on hip: the elbow out to the side and below the shoulder (not level with it, across the chest)
            pose = rig["poses"]["hand_on_hip"]["views"]["front"]
            ang, miss = rl.solve_reach(rig, "front", sizes, dict(pose["angles"]), pose["reach"], states=pose.get("slots"))
            self.assertLess(miss, 3.0)
            P = rl.rig_pose(rig, "front", sizes, ang, pose.get("slots"))
            sh, el, wr = pt(P, "upper_arm_r"), pt(P, "forearm_r"), pt(P, "hand_r")
            self.assertLess(el[0], sh[0])                                   # out to the side (screen left for the right arm)
            self.assertLess(el[0], wr[0])
            off_vertical = abs(math.degrees(math.atan2(el[0] - sh[0], el[1] - sh[1])))
            self.assertTrue(30 <= off_vertical <= 60, off_vertical)

            # Run: opposite arm and leg; the back arm's hand behind the body, the front one up at the chest
            g = rig["gaits"]["run"]
            P = rl.rig_pose(rig, g["view"], sizes, angles=rl.gait_angles(g, 0.0))
            torso = pt(P, "torso")
            self.assertGreater(pt(P, "shin_r")[0], torso[0])                # right leg forward…
            self.assertLess(pt(P, "hand_r")[0], torso[0])                   # …right hand behind the body
            self.assertGreater(pt(P, "hand_l")[0], pt(P, "forearm_l")[0])   # left forearm forward
            self.assertLess(pt(P, "hand_l")[1], pt(P, "forearm_l")[1])      # and up (the elbow bent)
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
