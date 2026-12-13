"""13 Dec 2026 (Dr. Fatima, a Gemini sheet A): the faceless front head without its nose, eyes drawn on ovals of skin,
and the long coat on the torsos AND as a separate piece. Each fix touches only a sheet that has the mistake."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    import numpy as np
    import autorig
    import parts_sheet as ps
except Exception:  # noqa: BLE001
    ps = None

FX = os.path.join(os.path.dirname(__file__), "fixtures")
OLD = ["fenwick-parts-sheet.png", "gus-parts-sheet.png", "pip-parts-sheet.png", "rico-parts-sheet.png",
       "rico-sheet-v8.png", "vince-gemini-sheet-a.png", "vince-gemini-sheet-a2.png"]
_CUT = {}


def cut(name):
    if name not in _CUT:
        _CUT[name] = ps.cut_sheet(ps.read_sheet(os.path.join(FX, name)))[0]
    return _CUT[name]


@unittest.skipIf(ps is None, "needs numpy and scipy")
class GeminiFixes(unittest.TestCase):
    def test_fatima_gets_the_nose_of_her_face_head(self):
        p = cut("fatima-gemini-sheet-a.png")
        q, done = autorig.give_back_nose(p)
        self.assertEqual(done, ["head-front"])
        a, b = autorig._flat(p["head-front"]), autorig._flat(q["head-front"])
        changed = np.where(np.abs(a - b).sum(axis=2) > 0.05)
        H = a.shape[0]
        self.assertGreater(len(changed[0]), 50)
        self.assertTrue(0.40 * H < changed[0].min() and changed[0].max() < 0.80 * H)   # only the middle of the face

    def test_heads_that_have_their_nose_are_left_alone(self):
        for name in OLD:
            self.assertEqual(autorig.give_back_nose(cut(name))[1], [], name)

    def test_eyes_on_skin_ovals_lose_the_oval(self):
        p = cut("fatima-gemini-sheet-a.png")
        q, done = autorig.drop_eye_skin(p)
        self.assertIn("eye-open", done)
        a = autorig._flat(q["eye-open"])
        self.assertGreater(float((a[..., 3] < 0.5).mean()), float((autorig._flat(p["eye-open"])[..., 3] < 0.5).mean()) + 0.2)

    def test_drawn_eyelids_are_kept(self):
        for name in OLD:
            self.assertEqual(autorig.drop_eye_skin(cut(name))[1], [], name)

    def test_a_torso_with_the_whole_long_coat(self):
        self.assertTrue(ps.long_torso(cut("fatima-gemini-sheet-a.png")))
        for name in OLD:
            self.assertFalse(ps.long_torso(cut(name)), name)


if __name__ == "__main__":
    unittest.main()


class LongCoatProportionsTest(unittest.TestCase):
    """A torso that wears the whole long coat is not a body measure: no stretched legs, no shrunk arms."""

    def test_only_fatima_is_over_the_line(self):
        for f in OLD + ["fatima-gemini-sheet-a.png"]:
            pr = autorig.proportions(cut(f))
            over = pr["torso"] > autorig.LONG_COAT_TORSO * pr["head"]
            self.assertEqual(over, f.startswith("fatima"), f)


class SheetBPartAlreadyRightTest(unittest.TestCase):
    """13 Dec 2026: sheet B's back torso drawn at sheet A's size was shrunk with the rest of sheet B (x1/1.335)."""

    def test_fatima_keeps_her_back_view(self):
        b = ps.cut_extras(ps.read_sheet(os.path.join(FX, "fatima-gemini-sheet-b.png")))[0]
        a = cut("fatima-gemini-sheet-a.png")
        fitted, _k = ps.pack_fit(a, b)
        _use, left = ps.pack_usable(a, fitted)
        self.assertEqual(left, {})
