"""The parts sheet cutter on a REAL ChatGPT sheet (fixtures/rico-parts-sheet.png, Rico, made in ChatGPT
with the Hub's prompt): all seven rows are there, but row 1's five parts are drawn close together
(the two heads 13 px apart, the three-quarter head 18 px from the torso), which the first cutter
merged ("Row 1 (body): … found 3 of 5 parts"). The same sheet is then made harder the ways real
sheets are: parts pushed until they touch or overlap, a part touching the next row, broken outlines,
cream or grey paper with noise, soft (blurred) edges, a smaller canvas. Then the auto-rig on it and
the build of the character from it (no Remotion). Needs numpy and scipy only.
"""
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402

RICO = os.path.join(HERE, "fixtures", "rico-parts-sheet.png")
DESMOND = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "samples", "desmond-parts-sheet.png")
BUILD = "11111111-2222-4333-8444-555555555555"
_CACHE = {}


def rico():
    if "rgb" not in _CACHE:
        _CACHE["rgb"] = ps.read_sheet(RICO)
    return _CACHE["rgb"].copy()


def rico_cut():
    if "cut" not in _CACHE:
        _CACHE["cut"] = ps.cut_sheet(rico())
    return _CACHE["cut"]


def move(img, box, dx, dy=0):
    """Move the drawing inside box (x0, y0, x1, y1) by dx, dy; where it lands on another drawing the
    darker pixel wins (two parts drawn overlapping)."""
    x0, y0, x1, y1 = box
    out = img.copy()
    patch = img[y0:y1, x0:x1].copy()
    out[y0:y1, x0:x1] = 255
    out[y0 + dy:y1 + dy, x0 + dx:x1 + dx] = np.minimum(out[y0 + dy:y1 + dy, x0 + dx:x1 + dx], patch)
    return out


def row_of(rep, name):
    return next(r for r in rep["rows"] if r["row"] == name)


def width(rep, part):
    return rep["parts"][part]["size"][0]


class RealSheetTest(unittest.TestCase):
    def test_rico_is_cut_part_by_part(self):
        pieces, rep = rico_cut()
        self.assertEqual(rep["layout"], "v1")                     # Rico's sheet was made with the first prompt
        self.assertEqual(set(pieces), set(ps.CORE_PARTS))
        self.assertEqual([r["found"] for r in rep["rows"]], [5, 2, 5, 4, 4, 4, 9])
        self.assertTrue(all(r["joined"] == 0 and r["split"] == 0 and not r["dropped"] for r in rep["rows"]))
        # every row in its order, left to right
        for _row, parts in ps.LAYOUT_V1:
            xs = [rep["parts"][p]["box"][0] for p in parts]
            self.assertEqual(xs, sorted(xs), parts)
        # the two heads are two heads (the old cutter made one of them, then glued a torso on)
        for p in ("head-front", "head-side", "face-front", "face-side"):
            w, h = rep["parts"][p]["size"]
            self.assertLess(w, 230, p)
            self.assertGreater(h, w, p)
        w, h = rep["parts"]["thigh"]["size"]
        self.assertGreater(h, 1.8 * w)
        w, h = rep["parts"]["mouth-x"]["size"]
        self.assertGreater(w, 3 * h)
        a = pieces["torso-front"]
        self.assertEqual(float(a[0, 0, 3]), 0.0)
        self.assertLess(rep["parts"]["torso-front"]["halo"], 200)

    def test_parts_drawn_touching_are_split_where_they_meet(self):
        _, ref = rico_cut()
        cases = {
            "heads overlapping": (move(rico(), (218, 20, 432, 292), -22), "body", ("head-front", "head-side")),
            "torso against torso": (move(move(rico(), (636, 40, 830, 292), -30), (836, 100, 1018, 292), -55), "body",
                                    ("torso-front", "torso-side", "hips")),
            "hands overlapping": (move(rico(), (310, 885, 445, 1085), -140), "hands", ("hand-relaxed", "hand-point")),
            "mouths touching": (move(move(rico(), (240, 1420, 335, 1495), -25), (470, 1430, 552, 1508), -30), "mouths",
                                ("mouth-b", "mouth-c", "mouth-d", "mouth-e")),
        }
        for name, (img, row, parts) in cases.items():
            with self.subTest(name):
                pieces, rep = ps.cut_sheet(img)
                self.assertEqual(set(pieces), set(ps.CORE_PARTS))
                self.assertGreaterEqual(row_of(rep, row)["split"], 1)
                for p in parts:     # each one about its own width, not two parts and not a sliver
                    self.assertLess(abs(width(rep, p) - width(ref, p)), 0.2 * width(ref, p) + 8, (p, width(rep, p), width(ref, p)))
                for _r, ps_ in ps.LAYOUT_V1:
                    xs = [rep["parts"][p]["box"][0] for p in ps_]
                    self.assertEqual(xs, sorted(xs))

    def test_a_close_neighbour_never_shows_in_a_part(self):
        img = move(move(rico(), (636, 40, 830, 292), -30), (836, 100, 1018, 292), -55)
        pieces, rep = ps.cut_sheet(img)
        # the three-quarter torso's outline is 2 px from the hips' margin: none of it in the hips piece
        hips = pieces["hips"]
        self.assertLess(float(hips[:, :4, 3].max()), 0.05)

    def test_small_gaps_broken_outlines_and_specks(self):
        _, ref = rico_cut()
        near = move(rico(), (310, 885, 445, 1085), -128)            # two hands 4 px apart: still two
        broken = rico()
        broken[150:154, 440:630] = 255                               # white cuts through the jacket and the thigh
        broken[700:704, 430:550] = 255
        speck = rico()
        speck[565:571, 600:606] = 20                                 # a dot between rows 2 and 3
        for name, img in (("4 px apart", near), ("broken outlines", broken), ("a speck", speck)):
            with self.subTest(name):
                pieces, rep = ps.cut_sheet(img)
                self.assertEqual(set(pieces), set(ps.CORE_PARTS))
                for p in ("torso-front", "thigh", "hand-relaxed", "hand-point"):
                    self.assertLess(abs(width(rep, p) - width(ref, p)), 0.1 * width(ref, p) + 6, p)

    def test_off_white_paper_soft_edges_and_a_smaller_canvas(self):
        base = rico().astype(np.float64)
        rng = np.random.default_rng(1)
        cream = np.clip(base * (np.array([251, 244, 226]) / 255.0) + rng.normal(0, 2.0, base.shape), 0, 255).astype(np.uint8)
        grey = np.clip(base * 0.93 + 4, 0, 255).astype(np.uint8)
        soft = ndi.gaussian_filter(base, sigma=(1.4, 1.4, 0)).astype(np.uint8)
        k = 0.75
        iy, ix = (np.arange(int(1536 * k)) / k).astype(int), (np.arange(int(1024 * k)) / k).astype(int)
        small = rico()[iy][:, ix]
        for name, img in (("cream paper and noise", cream), ("light grey paper", grey), ("soft edges", soft), ("768 wide", small)):
            with self.subTest(name):
                pieces, rep = ps.cut_sheet(img)
                self.assertEqual(set(pieces), set(ps.CORE_PARTS))
                self.assertEqual([r["found"] for r in rep["rows"]], [5, 2, 5, 4, 4, 4, 9])
                # the paper is white again: a part's corner is transparent, its color not tinted cream
                a = pieces["head-front"]
                self.assertEqual(float(a[0, 0, 3]), 0.0)

    def test_whiten_leaves_white_and_dark_paper_alone(self):
        white = rico()
        self.assertIs(ps.whiten(white), white)
        dark = np.full((400, 300, 3), 90, np.uint8)
        self.assertIs(ps.whiten(dark), dark)
        cream = np.full((400, 300, 3), (250, 242, 222), np.uint8)
        self.assertEqual(ps.whiten(cream)[0, 0].tolist(), [255, 255, 255])

    def test_a_part_touching_the_next_row(self):
        # the hands moved up 40 px: the open hand now touches the front shoe of row 3
        base = rico()
        img = base.copy()
        img[860:1100] = 255
        img[820:1060] = np.minimum(img[820:1060], base[860:1100])
        self.assertTrue(ps.foreground(img)[850:856, 640:700].any())
        _, ref = rico_cut()
        pieces, rep = ps.cut_sheet(img)
        self.assertEqual(set(pieces), set(ps.CORE_PARTS))
        for p in ("shin-front", "hand-open"):
            h, h0 = rep["parts"][p]["size"][1], ref["parts"][p]["size"][1]
            self.assertLess(abs(h - h0), 0.1 * h0 + 6, (p, h, h0))

    def test_split_part_refuses_one_part_above_another(self):
        # a head on its neck narrows like two parts would, but one above the other: never split
        lab = np.zeros((200, 120), np.int32)
        yy, xx = np.mgrid[0:200, 0:120]
        lab[((xx - 60) / 50.0) ** 2 + ((yy - 60) / 55.0) ** 2 <= 1] = 1
        lab[(abs(xx - 60) < 12) & (yy > 100) & (yy < 190)] = 1
        part = {"box": [0, 0, 120, 200], "area": int((lab == 1).sum()), "labels": [1]}
        self.assertIsNone(ps.split_part(lab, part, 2))

    def test_a_missing_part_is_still_refused_by_row(self):
        # splitting fills a count only with two real parts drawn touching: a part that is not on the
        # sheet is never made up by cutting another in two (a side-view shoe off its leg, a mouth in half)
        for erase, row, found in (((1418, 1512, 348, 450), "Row 7 (mouths)", "found 8 of 9"),     # mouth D
                                  ((590, 845, 425, 555), "Row 3 (limbs)", "found 4 of 5"),       # the thigh
                                  ((890, 1085, 805, 945), "Row 4 (hands)", "found 3 of 4"),      # the fist
                                  ((20, 290, 218, 434), "Row 1 (body)", "found 4 of 5")):        # the three-quarter head
            with self.subTest(row):
                img = rico()
                y0, y1, x0, x1 = erase
                img[y0:y1, x0:x1] = 255
                with self.assertRaises(ps.SheetError) as cm:
                    ps.cut_sheet(img)
                self.assertIn(row, str(cm.exception))
                self.assertIn(found, str(cm.exception))


class RealSheetRigTest(unittest.TestCase):
    def test_thick_arms_hang_at_the_torso_edges(self):
        pieces, _ = rico_cut()
        parts = autorig.measure(pieces)
        m = autorig._mask(pieces["torso-front"])
        arm_w = autorig._body_width(autorig._mask(pieces["upper-arm"]))
        tj = parts["torso-front"]["joints"]
        # ChatGPT's puffy sleeves are about half the torso's width; at rest the arms cover at most ~60 % of it
        y0, y1, x0, x1 = autorig._rows(m)
        band = m[y0 + int(0.06 * (y1 - y0)): y0 + int(0.22 * (y1 - y0)) + 1]
        cols = np.where(band.any(axis=0))[0]
        top = cols[-1] - cols[0]
        covered = (tj["shoulder_r"][0] + 0.5 * arm_w - cols[0]) + (cols[-1] - (tj["shoulder_l"][0] - 0.5 * arm_w))
        self.assertLess(covered / top, 0.65)
        self.assertLess(tj["shoulder_r"][0], tj["neck"][0])
        self.assertGreater(tj["shoulder_l"][0], tj["neck"][0])

    def test_narrow_arms_keep_their_shoulders(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(DESMOND))
        m = autorig._mask(pieces["torso-front"])
        arm_w = autorig._body_width(autorig._mask(pieces["upper-arm"]))
        tj = autorig.torso_joints(m, arm_w)
        y0, y1, _, _ = autorig._rows(m)
        cols = np.where(m[y0 + int(0.06 * (y1 - y0)): y0 + int(0.22 * (y1 - y0)) + 1].any(axis=0))[0]
        self.assertAlmostEqual(tj["shoulder_r"][0], cols[0] + 0.5 * arm_w, places=6)

    def test_build_rico_from_the_real_sheet(self):
        d = tempfile.mkdtemp()
        try:
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", BUILD, log=lambda *_: None)
            import json
            with open(os.path.join(folder, "build.json")) as fh:
                b = json.load(fh)
            self.assertTrue(b["face"]["front"]["found"] and b["face"]["side"]["found"])
            self.assertEqual(len(b["cut"]["parts"]), len(ps.CORE_PARTS))
            with open(os.path.join(folder, "parts.json")) as fh:
                m = json.load(fh)
            self.assertTrue(set(m["actions"]) >= {"point", "open_palm", "fist", "wave", "hand_on_hip", "walk", "run"})
        finally:
            shutil.rmtree(d, ignore_errors=True)


class PromptTest(unittest.TestCase):
    def test_the_prompt_asks_for_white_gaps(self):
        t = ps.prompt("Rico")
        self.assertIn("at least 30 pixels wide, between every two parts and between the rows", t)
        self.assertIn("No part may touch or overlap another part", t)
        self.assertIn("not shorts", t)
        self.assertIn("nothing touches the edge", ps.part_prompt("hips"))


if __name__ == "__main__":
    unittest.main()
