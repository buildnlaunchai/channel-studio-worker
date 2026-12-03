"""Hands and brows of an uploaded rig (fix/rig-hands-brows, 2026-11-22). Live, on the DIT channel, Dr. Ilya Fenwick
and Gus Pellerin got hands as big as their heads in every pose, and Gus (bald, grey side hair) got his brows up on
the scalp in the expressions. Rico's hands were right only because his arms were drawn too long: the hands were
scaled with the arms, and a sheet whose arms were in proportion kept ChatGPT's head-sized hands.

Now a hand's size comes from the face (twice the eyes -> chin distance), never from the sheet, the arm or the crown
(curly hair, a bald dome), and every brow state sits just above its eye. The two sheets in fixtures/ were drawn in
code like the real ones (make_human_sheets.py): curly hair + glasses + a lab coat; bald with side hair, a
moustache and gloves. Needs numpy and scipy only (no Pillow, no Remotion)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import custom_action as ca  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402
import rig_library as rl  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
FENWICK = os.path.join(FIX, "fenwick-parts-sheet.png")
GUS = os.path.join(FIX, "gus-parts-sheet.png")
RICO_V8 = os.path.join(FIX, "rico-sheet-v8.png")
RICO_V1 = os.path.join(FIX, "rico-parts-sheet.png")
DESMOND = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "samples", "desmond-parts-sheet.png")
_CUT = {}


def cut(path):
    if path not in _CUT:
        _CUT[path] = ps.cut_sheet(ps.read_sheet(path))[0]
    return dict(_CUT[path])


def box(rgba):
    """The drawn box of a piece (x0, y0, x1, y1) in its pixels."""
    m = np.asarray(rgba)[..., 3] > (127 if np.asarray(rgba).dtype == np.uint8 else 0.5)
    ys, xs = np.where(m)
    return float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)


def world_box(placed, bone, pbox):
    pts = [rl.apply_affine(placed[bone]["image"], x, y) for x in (pbox[0], pbox[2]) for y in (pbox[1], pbox[3])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


class Built:
    """A character built from its sheet once (no preview), and how to measure it posed."""
    _done = {}

    def __init__(self, path, key):
        if path not in Built._done:
            d = tempfile.mkdtemp()
            folder = cb.from_sheet(path, d, key, key.title(), "upload", "hands-brows-" + key, log=lambda *_: None)
            Built._done[path] = (d, folder)
        self.tmp, self.folder = Built._done[path]
        with open(os.path.join(self.folder, "build.json")) as fh:
            self.build = json.load(fh)
        self.cid = self.build["character"]
        self.cdir = os.path.join(self.folder, self.cid)
        with open(os.path.join(self.cdir, "rig.json")) as fh:
            self.rig = json.load(fh)
        self.sizes = rl.piece_sizes(os.path.join(self.cdir, "pieces")) if os.path.isdir(os.path.join(self.cdir, "pieces")) \
            else rl.piece_sizes(self.cdir)
        self._boxes = {}

    def piece_box(self, piece):
        if piece not in self._boxes:
            for d in (os.path.join(self.cdir, "pieces"), self.cdir):
                f = os.path.join(d, f"{piece}.png")
                if os.path.isfile(f):
                    self._boxes[piece] = box(png_io.read_rgba(f))
                    break
        return self._boxes[piece]

    def face(self, view="front"):
        """The face's height in rig units: twice the open eyes -> chin, on the posed head."""
        P = rl.rig_pose(self.rig, view, self.sizes)
        head = next(b for b in self.rig["views"][view]["bones"] if b["id"] == "head")
        f = os.path.join(self.cdir, "pieces", f"{head['piece']}.png")
        chin = autorig.head_joints(autorig._mask(png_io.read_rgba(f)))["chin"]
        cy = rl.apply_affine(P["head"]["image"], *chin)[1]
        eyes = [world_box(P, b, self.piece_box("eye-open")) for b in ("eye_r", "eye_l")]
        ey = sum((e[1] + e[3]) / 2 for e in eyes) / 2
        return 2.0 * (cy - ey), P


class HandsFromTheFace(unittest.TestCase):
    """normalise(): a hand's length is set from the face, never the sheet."""

    def test_desmond_keeps_his_hands_and_rico_s_come_to_the_body(self):
        # Desmond's small hands stay exactly as drawn. 4 Dec 2026 (Snowy Studio: "the hands always come out too big"):
        # Rico's were kept at his arm's scale (0.66 of his face, 0.42 of his shoulder -> hip line); now brought down
        _, rep = autorig.normalise(cut(DESMOND))
        self.assertEqual(rep["scales"], {"arm": 1.0, "hand": 1.0, "leg": 1.0})
        for path, arm in ((RICO_V8, 0.5453), (RICO_V1, 0.6483)):
            with self.subTest(os.path.basename(path)):
                _, rep = autorig.normalise(cut(path))
                self.assertAlmostEqual(rep["scales"]["arm"], arm, delta=0.002)
                self.assertLess(rep["scales"]["hand"], 0.9 * rep["scales"]["arm"])
                r = rep["ratios"]
                self.assertTrue(autorig.HAND_FACE_BAND[0] - 0.01 <= r["hand/face"] <= autorig.HAND_FACE_TARGET + 0.01, r)
                self.assertLessEqual(r["hand/shoulder-hip"], autorig.HAND_BODY_MAX + 0.01, r)
                self.assertNotIn("hand_across", rep["scales"])

    def test_fenwick_and_gus_hands_come_to_the_face(self):
        for path in (FENWICK, GUS):
            with self.subTest(os.path.basename(path)):
                pieces = cut(path)
                pr = autorig.proportions(pieces)
                self.assertGreater(pr["hand"] / pr["face"], 1.0)                 # drawn bigger than the face (as live)
                self.assertLess(pr["hand"] / pr["head"], autorig.ARM_BAND[1])      # the old crown rule let it through
                out, rep = autorig.normalise(pieces)
                # at most the face's target, less when the body says so (the smaller wins)
                r = rep["ratios"]
                self.assertTrue(autorig.HAND_FACE_BAND[0] - 0.01 <= r["hand/face"] <= autorig.HAND_FACE_TARGET + 0.01, r)
                self.assertLessEqual(r["hand/shoulder-hip"], autorig.HAND_BODY_MAX + 0.01, r)
                face = rep["after"]["face"]
                for p in (f"hand-{s}" for s in autorig.HAND_STATES):
                    self.assertLessEqual(autorig._hand_box(out[p]) / face, autorig.HAND_POSE_MAX + 0.02, p)

    def test_hand_size_never_depends_on_how_big_it_was_drawn(self):
        base = cut(FENWICK)
        lo, hi = autorig.HAND_FACE_BAND
        for k in (0.35, 0.5, 0.6, 0.8, 1.0, 1.4, 2.0):
            with self.subTest(k):
                pieces = dict(base)
                for s in autorig.HAND_STATES:
                    pieces[f"hand-{s}"] = autorig.resize_rgba(base[f"hand-{s}"], k)
                _, rep = autorig.normalise(pieces)
                self.assertTrue(lo - 0.01 <= rep["ratios"]["hand/face"] <= hi + 0.01, rep["ratios"])

    def test_the_face_is_measured_without_hair_or_a_bald_dome(self):
        # Fenwick's curls add a third to crown -> chin, Gus's bald dome less: the faces are about the same
        f, g = autorig.face_height(cut(FENWICK)), autorig.face_height(cut(GUS))
        self.assertAlmostEqual(f / g, 1.0, delta=0.08)
        pf, pg = autorig.proportions(cut(FENWICK)), autorig.proportions(cut(GUS))
        self.assertGreater(pf["head"] / pg["head"], 1.15)

    def test_a_glove_flared_wider_than_its_sleeve_is_narrowed_across_only(self):
        out, rep = autorig.normalise(cut(GUS))
        self.assertTrue(autorig.CUFF_SQUEEZE_MIN <= rep["scales"]["hand_across"] < 1.0, rep["scales"])
        self.assertLessEqual(rep["ratios"]["wrist/cuff"], autorig.CUFF_MAX + 0.02, rep["ratios"])
        # its length is the hand's scale only (narrowed across, never shortened)
        self.assertAlmostEqual(rep["after"]["hand"], rep["measured"]["hand"] * rep["scales"]["hand"], delta=1.5)


class BuiltHands(unittest.TestCase):
    """The built rig: every hand pose is well under the head (as the preview stills show it)."""

    def check(self, path, key, target=None):
        b = Built(path, key)
        face, P = b.face()
        head = world_box(P, "head", b.piece_box("head-front"))
        head_h = head[3] - head[1]
        hand = world_box(P, "hand_r", b.piece_box("hand-relaxed"))
        wrist = rl.apply_affine(P["hand_r"]["image"], *b.rig["pieces"]["hand-relaxed"]["pivot"])
        length = hand[3] - wrist[1]                                  # wrist -> fingertips, hanging at rest
        lo, hi = autorig.HAND_FACE_BAND
        self.assertTrue(lo - 0.03 <= length / face <= hi + 0.03, (key, length / face))
        if target:
            self.assertAlmostEqual(length / face, target, delta=0.04)
        for s in autorig.HAND_STATES:                                # every pose: never near the head's size
            Q = rl.rig_pose(b.rig, "front", b.sizes, states={"hand_r": s})
            hb = world_box(Q, "hand_r", b.piece_box(f"hand-{s}"))
            big = max(hb[2] - hb[0], hb[3] - hb[1])
            self.assertLessEqual(big / face, autorig.HAND_POSE_MAX + 0.05, (key, s))
            self.assertLess(big / head_h, 0.7, (key, s))                # a glove's cuff and a pointing finger included
        return b

    def test_fenwick(self):
        self.check(FENWICK, "fenwick")

    def test_gus(self):
        self.check(GUS, "gus")

    def test_rico_and_desmond(self):
        self.check(RICO_V8, "rico")
        self.check(DESMOND, "desmond")


class BrowsAboveTheEyes(unittest.TestCase):
    """Every expression: each brow sits just above its eye on the forehead (never on the scalp, in the hair, on a
    glasses rim or a moustache), in front and three-quarter."""

    def check(self, path, key):
        b = Built(path, key)
        exprs = b.rig["face"]["expressions"]
        eye_open = b.piece_box("eye-open")
        for view in ("front", "three-quarter"):
            ref = rl.rig_pose(b.rig, view, b.sizes)
            for eid, ex in exprs.items():
                states = {}
                for k, st in ex.items():
                    if k.startswith("brow"):
                        for side in ("r", "l"):
                            if k in ("brow", f"brow_{side}"):
                                states[f"brow_{side}"] = st
                P = rl.rig_pose(b.rig, view, b.sizes, states=states)
                for side in ("r", "l"):
                    eb = world_box(ref, f"eye_{side}", eye_open)
                    eh, ew = eb[3] - eb[1], eb[2] - eb[0]
                    st = states[f"brow_{side}"]
                    bb = world_box(P, f"brow_{side}", b.piece_box(f"brow-{st}"))
                    gap = (eb[1] - bb[3]) / eh                 # brow bottom above the eye's top, in eye heights
                    what = f"{key} {view} {eid} brow_{side} ({st})"
                    self.assertGreaterEqual(gap, -0.35, what)        # never down over the eye
                    self.assertLessEqual(gap, 1.25, what)            # never up on the scalp or in the hair
                    self.assertLessEqual((eb[1] - bb[1]) / eh, 2.4, what)   # its top on the forehead too
                    self.assertLessEqual(abs((bb[0] + bb[2]) / 2 - (eb[0] + eb[2]) / 2) / ew, 0.6, what)
        return b

    def test_gus_bald_with_side_hair_moustache(self):
        self.check(GUS, "gus")

    def test_fenwick_curly_hair_and_glasses(self):
        self.check(FENWICK, "fenwick")

    def test_rico_and_desmond(self):
        self.check(RICO_V8, "rico")
        self.check(DESMOND, "desmond")

    def test_raised_brows_go_up_and_angry_ones_down(self):
        b = Built(GUS, "gus")
        P = {st: rl.rig_pose(b.rig, "front", b.sizes, states={"brow_r": st}) for st in autorig.BROW_STATES}
        bottom = {st: world_box(P[st], "brow_r", b.piece_box(f"brow-{st}"))[3] for st in P}
        self.assertLess(bottom["surprised"], bottom["raised"])
        self.assertLess(bottom["raised"], bottom["neutral"])
        self.assertGreater(bottom["angry"], bottom["neutral"])

    def test_a_wrong_brow_match_is_moved_back_to_the_eye(self):
        # a face search that found the brows on the scalp (a wrinkle, the shine) or on a moustache: the build seats them
        real = autorig.find_face

        def wrong(face_ref, head, eye, brow, mouth, view="front", **kw):
            f = real(face_ref, head, eye, brow, mouth, view, **kw)
            if f.get("found"):
                f = dict(f, brows=[[f["eyes"][0][0], f["eyes"][0][1] - 120], [f["eyes"][1][0] + 30, f["eyes"][1][1] + 40]])
            return f

        d = tempfile.mkdtemp()
        try:
            with mock.patch.object(autorig, "find_face", wrong):
                folder = cb.from_sheet(GUS, d, "gus", "Gus", "upload", "hands-brows-wrong", log=lambda *_: None)
            with open(os.path.join(folder, "build.json")) as fh:
                moved = json.load(fh)["brows_moved"]
            self.assertEqual(moved, {"front": ["r", "l"], "side": ["r", "l"]})
            with open(os.path.join(folder, "gus", "rig.json")) as fh:
                rig = json.load(fh)
            bones = {x["id"]: x for x in rig["views"]["front"]["bones"]}
            for side in ("r", "l"):
                self.assertAlmostEqual(bones[f"brow_{side}"]["at"][0], bones[f"eye_{side}"]["at"][0], delta=0.5)
                self.assertLess(bones[f"brow_{side}"]["at"][1], bones[f"eye_{side}"]["at"][1])
                self.assertGreater(bones[f"brow_{side}"]["at"][1], bones[f"eye_{side}"]["at"][1] - 40)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_a_persons_fix_still_wins(self):
        d = tempfile.mkdtemp()
        try:
            fixes = {"face-front": {"brows": [[60, 40], [150, 40]]}}
            folder = cb.from_sheet(GUS, d, "gus", "Gus", "upload", "hands-brows-fix", fixes=fixes, log=lambda *_: None)
            with open(os.path.join(folder, "gus", "rig.json")) as fh:
                rig = json.load(fh)
            bones = {x["id"]: x for x in rig["views"]["front"]["bones"]}
            self.assertEqual(bones["brow_r"]["at"], [60, 40])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class SeatBrows(unittest.TestCase):
    SIZE = {"eye-open": [40, 20], "brow-neutral": [40, 8]}
    EYES = [[100.0, 200.0], [160.0, 200.0]]

    def face(self, brows):
        return {"eyes": [list(e) for e in self.EYES], "brows": brows, "scale": 1.0, "found": True}

    def test_a_good_brow_is_kept(self):
        f = self.face([[100.0, 180.0], [160.0, 180.0]])           # bottom 184, the eye's top 190: 0.3 eye heights
        out, moved = autorig.seat_brows(f, self.SIZE)
        self.assertEqual(moved, [])
        self.assertEqual(out["brows"], f["brows"])

    def test_on_the_scalp_on_glasses_or_a_moustache_it_goes_over_its_eye(self):
        for name, brows in (("scalp", [[100.0, 120.0], [160.0, 118.0]]), ("moustache", [[100.0, 236.0], [160.0, 236.0]]),
                            ("across", [[140.0, 180.0], [120.0, 180.0]])):
            with self.subTest(name):
                out, moved = autorig.seat_brows(self.face(brows), self.SIZE)
                self.assertEqual(moved, ["r", "l"])
                for (ex, ey), (bx, by) in zip(self.EYES, out["brows"]):
                    self.assertAlmostEqual(bx, ex, delta=0.01 if name == "across" else 21)
                    gap = (ey - 10) - (by + 4)
                    self.assertTrue(-0.15 * 20 <= gap <= 0.9 * 20, (name, gap))

    def test_no_face_found_is_left_alone(self):
        self.assertEqual(autorig.seat_brows({"eyes": None, "brows": None}, self.SIZE), ({"eyes": None, "brows": None}, []))


class BrowLift(unittest.TestCase):
    def test_lift_is_in_eye_heights_not_the_brow_piece(self):
        size = {"eye-open": [50, 20], "brow-neutral": [50, 8]}
        # a thin and a bushy surprised brow lift their BOTTOM by the same amount, in eye heights
        thin, bushy = autorig.brow_offset("surprised", 8, size), autorig.brow_offset("surprised", 16, size)
        self.assertAlmostEqual(thin + 8 / 2.0, bushy + 16 / 2.0, places=6)
        self.assertAlmostEqual(thin, autorig.BROW_LIFT["surprised"] * 20)
        self.assertGreater(autorig.brow_offset("angry", 8, size), 0)

    def test_a_very_tall_arch_never_reaches_the_scalp(self):
        size = {"eye-open": [50, 20], "brow-neutral": [50, 8]}
        h = 40                                            # an arch two eye heights tall (a neutral brow is 0.4)
        d = autorig.brow_offset("surprised", h, size)
        bottom_line = 8 / 2.0                             # the neutral brow's bottom, from the bone
        top = d - h / 2.0                                 # the arch's top, from the bone (+ = down)
        self.assertLessEqual(bottom_line - top, autorig.BROW_TOP_MAX * 20 + 1e-6)


class GripHand(unittest.TestCase):
    def test_a_props_sheet_hand_is_sized_to_the_characters_fist(self):
        d = tempfile.mkdtemp()
        try:
            fist = np.zeros((60, 50, 4))
            fist[10:50, 10:40] = [0.9, 0.7, 0.6, 1.0]
            png_io.write_png(os.path.join(d, "hand-fist.png"), fist)
            grip = np.zeros((180, 150, 4))
            grip[30:150, 30:120] = [0.9, 0.7, 0.6, 1.0]          # drawn three times as big
            out, k = ca.hand_like_fist(grip, d)
            self.assertAlmostEqual(k, 1 / 3, delta=0.02)
            self.assertAlmostEqual(float((out[..., 3] > 0.5).sum()) / (40 * 30), 1.0, delta=0.1)
            self.assertEqual(ca.hand_like_fist(grip, tempfile.gettempdir() + "/no-such-dir")[1], 1.0)
        finally:
            shutil.rmtree(d, ignore_errors=True)


def tearDownModule():
    for d, _ in Built._done.values():
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
