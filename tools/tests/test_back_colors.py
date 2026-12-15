"""15 Dec 2026: a back part may show what the front does not (Marcus's backpack, Hassan's shirt tail)."""
import os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import parts_sheet as ps

RED, GREY, BLUE, GREEN, WHITE = (np.array(c) for c in ([.86, .15, .17], [.26, .26, .24], [.2, .3, .8], [.26, .39, .31], [.95, .94, .91]))


class BackColors(unittest.TestCase):
    def test_backpack_on_the_back(self):
        self.assertTrue(ps._near_back([(GREY, .38), (RED, .24)], [(RED, .48), (np.array([.7, .7, .68]), .17)]))

    def test_shirt_tail_on_the_hips(self):
        self.assertTrue(ps._near_back([(WHITE, .3), (GREEN - .04, .24)], [(GREEN, .75)]))

    def test_another_jacket_is_still_refused(self):
        self.assertFalse(ps._near_back([(BLUE, .8)], [(RED, .5)]))

    def test_front_parts_keep_the_strict_check(self):
        self.assertFalse(ps._near([(GREY, .38), (RED, .24)], [(RED, .48)]))


if __name__ == "__main__":
    unittest.main()
