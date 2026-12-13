"""13 Dec 2026 (Dr. Fatima): a forearm drawn with its hand gave the rig two hands, one under the other."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    import numpy as np
    import autorig
except Exception:  # noqa: BLE001
    autorig = None

SKIN, WHITE, TEAL = (0.78, 0.55, 0.38), (0.96, 0.96, 0.96), (0.3, 0.6, 0.6)


def piece(bands, w=40):
    """[(rows, color)] top to bottom -> float RGBA."""
    rows = sum(n for n, _ in bands)
    a = np.zeros((rows + 4, w + 4, 4))
    y = 2
    for n, c in bands:
        a[y:y + n, 2:w + 2, :3] = c
        a[y:y + n, 2:w + 2, 3] = 1.0
        y += n
    return a


@unittest.skipIf(autorig is None, "needs numpy and scipy")
class DrawnHand(unittest.TestCase):
    def test_a_hand_under_the_sleeve_is_cut_off(self):
        pieces = {"forearm": piece([(120, WHITE), (50, SKIN)]), "hand-relaxed": piece([(60, SKIN)], 30)}
        out, done = autorig.drop_drawn_hand(pieces)
        self.assertIn("forearm", done)
        m = out["forearm"][..., 3] > 0.5
        self.assertLessEqual(int(np.where(m.any(axis=1))[0][-1]), 2 + 120 + 2)

    def test_the_fingertips_with_gaps_still_count(self):
        a = piece([(120, WHITE), (40, SKIN), (12, SKIN)])
        a[2 + 160:2 + 172, 2:42:2, :3] = 0.1                    # the fingers: every other column is outline
        a[2 + 170:2 + 172, 2:42, :3] = 0.1                       # and a dark outline under the fingertips
        pieces = {"forearm": a, "hand-relaxed": piece([(60, SKIN)], 30)}
        _out, done = autorig.drop_drawn_hand(pieces)
        self.assertIn("forearm", done)

    def test_a_sleeved_forearm_is_kept(self):
        pieces = {"forearm": piece([(170, WHITE)]), "hand-relaxed": piece([(60, SKIN)], 30)}
        out, done = autorig.drop_drawn_hand(pieces)
        self.assertEqual(done, {})
        self.assertIs(out["forearm"], pieces["forearm"])

    def test_a_bare_forearm_is_kept(self):
        pieces = {"forearm": piece([(10, TEAL), (160, SKIN)]), "hand-relaxed": piece([(60, SKIN)], 30)}
        _out, done = autorig.drop_drawn_hand(pieces)
        self.assertEqual(done, {})


if __name__ == "__main__":
    unittest.main()
