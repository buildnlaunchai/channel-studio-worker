"""4 Dec 2026: a character made as one pack (model sheet, parts sheet A, parts sheet B): sheet B's prompt, its cut, the
check that it matches sheet A, and a rig built from both (a back view, the new hands, a seated thigh)."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402

RICO = os.path.join(HERE, "fixtures", "rico-parts-sheet.png")
_A = {}


def sheet_a():
    if not _A:
        _A.update(ps.cut_sheet(ps.read_sheet(RICO))[0])
    return _A


def stand_in_b(path, recolor=False, shin_back=True):
    """A sheet B drawn from Rico's own sheet A parts (the back and the profile stand in for themselves).
    shin_back=False: a sheet B from before 7 Dec 2026 (no lower leg from behind in the back row)."""
    a = sheet_a()

    def img(p, sy=1.0):
        arr = np.asarray(a[p])
        arr = (arr * 255).round().astype(np.uint8) if arr.dtype != np.uint8 else arr
        im = Image.fromarray(arr, "RGBA")
        return im.resize((im.width, max(1, int(im.height * sy))))
    rows = [[img("head-front"), img("torso-front"), img("hips")] + ([img("shin-front")] if shin_back else []), [img("head-side"), img("face-side")],
            [img("hand-relaxed"), img("hand-open"), img("hand-fist"), img("hand-point")],
            [img("hand-fist"), img("hand-open"), img("hand-point"), img("hand-open")], [img("thigh", 0.4)]]
    h, w = ps.read_sheet(RICO).shape[:2]
    canvas = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    y = int(0.03 * h)
    for r in rows:
        rh = max(i.height for i in r)
        gap = (w - sum(i.width for i in r)) // (len(r) + 1)
        x = gap
        for i in r:
            canvas.alpha_composite(i, (x, y + (rh - i.height) // 2))
            x += i.width + gap
        y += rh + int(0.04 * h)
    rgb = canvas.convert("RGB")
    if recolor:
        r_, g_, b_ = rgb.split()
        rgb = Image.merge("RGB", (g_, b_, r_))
    rgb.save(path)
    return path


class Prompts(unittest.TestCase):
    def test_every_prompt_of_the_pack_works_with_or_without_a_picture(self):
        for p in (ps.model_prompt("Lena"), ps.prompt("Lena"), ps.extras_prompt("Lena")):
            self.assertIn("Lena", p)
        self.assertIn("REFERENCE", ps.model_prompt("Lena"))
        self.assertIn("REFERENCE", ps.prompt("Lena"))
        self.assertIn("attached", ps.extras_prompt("Lena"))

    def test_sheet_b_asks_for_every_extras_part_in_its_rows(self):
        p = ps.extras_prompt("Lena")
        for part in ps.EXTRAS_PARTS:
            self.assertIn(ps.PART_WORDS[part], p, part)
        self.assertEqual(len(ps.LAYOUT_EXTRAS), p.count("\nRow "))

    def test_no_ball_joints_and_an_empty_grip(self):
        self.assertIn("no mannequin ball joints", ps.prompt())
        self.assertIn("handle that is NOT drawn", ps.prompt())

    def test_the_hub_gets_the_pack_prompts(self):
        j = ps.sheet_json()
        self.assertIn("model_prompt", j)
        self.assertIn("extras_prompt", j)
        self.assertEqual([r["row"] for r in j["extras_rows"]], [r for r, _ in ps.LAYOUT_EXTRAS])


class Cut(unittest.TestCase):
    def test_sheet_b_is_cut_into_its_parts_and_matches_sheet_a(self):
        with tempfile.TemporaryDirectory() as d:
            pieces, rep = ps.cut_extras(ps.read_sheet(stand_in_b(os.path.join(d, "b.png"))))
            self.assertEqual(sorted(pieces), sorted(ps.EXTRAS_PARTS))
            self.assertEqual(ps.pack_check(sheet_a(), pieces), [])

    def test_an_older_sheet_b_without_the_lower_leg_from_behind_still_cuts(self):
        with tempfile.TemporaryDirectory() as d:
            pieces, _rep = ps.cut_extras(ps.read_sheet(stand_in_b(os.path.join(d, "b.png"), shin_back=False)))
            self.assertEqual(sorted(pieces), sorted(p for p in ps.EXTRAS_PARTS if p != "shin-back"))
            self.assertIn("HEEL", ps.extras_prompt("Rico"))

    def test_a_sheet_b_in_other_colors_is_named(self):
        with tempfile.TemporaryDirectory() as d:
            pieces, _ = ps.cut_extras(ps.read_sheet(stand_in_b(os.path.join(d, "b.png"), recolor=True)))
            probs = ps.pack_check(sheet_a(), pieces)
            self.assertTrue(any("colors do not match" in p for p in probs), probs)

    def test_a_sheet_b_at_another_scale_is_named(self):
        small = {p: v[::2, ::2] for p, v in ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0].items()}
        probs = ps.pack_check(sheet_a(), small)
        self.assertTrue(any("the size of" in p for p in probs), probs)


    def test_a_sheet_b_drawn_bigger_all_over_is_scaled_back(self):
        # Priya (5 Dec 2026): every part of sheet B 1.4-1.55 x sheet A's: one scale, so it is brought back and matches
        b = ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0]
        big = {p: ps._resize(v, 1.5) for p, v in b.items()}
        self.assertTrue(any("the size of" in p for p in ps.pack_check(sheet_a(), big)))
        fit, k = ps.pack_fit(sheet_a(), big)
        self.assertAlmostEqual(k, 1.5, delta=0.08)
        self.assertEqual([p for p in ps.pack_check(sheet_a(), fit) if "the size of" in p], [])

    def test_a_sheet_b_drawn_bigger_by_different_amounts_is_fitted_part_by_part(self):
        # Dr. Fatima (7 Dec 2026): head-back 135 %, torso-back 123 %, hips-back 158 %, profile 143 %, hands bigger too
        b = ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0]
        k = {"head-back": 1.35, "torso-back": 1.23, "hips-back": 1.58, "head-profile": 1.43, "face-profile": 1.43,
             "shin-back": 1.3, "thigh-sit": 1.4}
        big = {p: ps._resize(v, k.get(p, 1.38)) for p, v in b.items()}
        self.assertTrue(any("the size of" in p for p in ps.pack_check(sheet_a(), big)))
        fit, scale = ps.pack_fit(sheet_a(), big)
        self.assertGreater(scale, 1.2)
        self.assertEqual([p for p in ps.pack_check(sheet_a(), fit) if "the size of" in p], [])
        self.assertIn("never enlarge the parts", ps.extras_prompt("Rico"))

    def test_parts_at_different_scales_are_not_scaled(self):
        b = ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0]
        mixed = dict(b, **{"head-back": ps._resize(b["head-back"], 2.0)})
        self.assertEqual(ps.pack_fit(sheet_a(), mixed)[1], 1.0)
        self.assertEqual(ps.pack_fit(sheet_a(), b)[1], 1.0)

    def test_the_back_of_the_head_is_not_held_to_the_face_colors(self):
        b = ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0]
        hb = np.array(b["head-back"], dtype=np.float64)
        if hb.max() > 1:
            hb = hb / 255.0
        hb[..., :3] = np.where(hb[..., 3:4] > 0.5, [0.08, 0.06, 0.05], hb[..., :3])     # all hair
        probs = ps.pack_check(sheet_a(), dict(b, **{"head-back": hb}))
        self.assertFalse(any("head-back's colors" in p for p in probs), probs)


    def test_a_part_that_does_not_match_is_left_out_not_a_failed_build(self):
        # 8 Dec 2026 (Sue Storm, Silver Surfer): sheet B's thigh in other colors, its back view at another scale
        b = ps.cut_extras(ps.read_sheet(stand_in_b(tempfile.mktemp(suffix=".png"))))[0]
        ts = np.array(b["thigh-sit"], dtype=np.float64)
        if ts.max() > 1:
            ts = ts / 255.0
        ts[..., :3] = np.where(ts[..., 3:4] > 0.5, [0.1, 0.8, 0.1], ts[..., :3])         # bright green trousers
        bad = dict(b, **{"thigh-sit": ts, "torso-back": ps._resize(b["torso-back"], 3.0)})
        use, left = ps.pack_usable(sheet_a(), bad)
        self.assertIn("thigh-sit", left)
        for p in ("head-back", "torso-back", "hips-back"):                    # one back part wrong: no back view
            self.assertIn(p, left)
            self.assertNotIn(p, use)
        self.assertTrue(any(p.startswith("hand-") for p in use))             # the new hands are still used
        good, none = ps.pack_usable(sheet_a(), b)
        self.assertEqual(none, {})
        self.assertEqual(sorted(good), sorted(b))


class Build(unittest.TestCase):
    def test_a_rig_from_both_sheets_has_a_back_view_the_new_hands_and_a_seated_thigh(self):
        with tempfile.TemporaryDirectory() as d:
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", "11111111-2222-4333-8444-555555555555", log=lambda *_: None,
                                   extras_path=stand_in_b(os.path.join(d, "b.png")))
            rig = json.load(open(os.path.join(folder, "rico", "rig.json")))
            self.assertEqual(sorted(rig["views"]), ["back", "front", "three-quarter"])
            back = rig["views"]["back"]
            self.assertTrue(back["away"])
            ids = {b["id"]: b for b in back["bones"]}
            self.assertNotIn("eye_r", ids)                                   # no face from behind
            self.assertTrue(ids["upper_arm_r"].get("mirror"))                # the right arm is the mirrored one from behind
            self.assertGreater(ids["upper_arm_r"]["at"][0], ids["upper_arm_l"]["at"][0])   # and on screen right
            for h in autorig.PACK_HANDS:
                self.assertIn(h[len("hand-"):], rig["slots"]["hand"]["states"])
                self.assertIn(h, rig["pieces"])
            self.assertIn("thigh-sit", rig["pieces"])
            # 7 Dec 2026: from behind the shoes show their heels (the lower leg from behind), not their laces and toes
            self.assertEqual(ids["shin_r"]["piece"], "shin-back")
            self.assertEqual(ids["shin_l"]["piece"], "shin-back")
            self.assertIn("shin-back", rig["pieces"])

    def test_an_older_sheet_b_keeps_the_front_lower_leg_from_behind(self):
        with tempfile.TemporaryDirectory() as d:
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", "11111111-2222-4333-8444-555555555555", log=lambda *_: None,
                                   extras_path=stand_in_b(os.path.join(d, "b.png"), shin_back=False))
            rig = json.load(open(os.path.join(folder, "rico", "rig.json")))
            ids = {b["id"]: b for b in rig["views"]["back"]["bones"]}
            self.assertEqual(ids["shin_r"]["piece"], "shin-front")

    def test_a_sheet_b_that_does_not_match_still_builds_without_those_parts(self):
        # 8 Dec 2026: never a failed build for sheet B; the parts that do not match are left out, with a note
        with tempfile.TemporaryDirectory() as d:
            notes = []
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", "11111111-2222-4333-8444-555555555555", log=notes.append,
                                   extras_path=stand_in_b(os.path.join(d, "b.png"), recolor=True))
            rig = json.load(open(os.path.join(folder, "rico", "rig.json")))
            self.assertIn("front", rig["views"])
            self.assertTrue(any("left out" in n for n in notes), notes)

    def test_without_sheet_b_the_rig_is_as_before(self):
        with tempfile.TemporaryDirectory() as d:
            folder = cb.from_sheet(RICO, d, "rico", "Rico", "upload", "11111111-2222-4333-8444-555555555555", log=lambda *_: None)
            rig = json.load(open(os.path.join(folder, "rico", "rig.json")))
            self.assertEqual(sorted(rig["views"]), ["front", "three-quarter"])
            self.assertEqual(rig["slots"]["hand"]["states"][:4], ["relaxed", "point", "open", "fist"])


if __name__ == "__main__":
    unittest.main()
