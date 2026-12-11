"""083: "Tell Claude how it moves": the moves Claude writes for one built character are checked before they are saved."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import character_move as cm  # noqa: E402
import routing  # noqa: E402

OK = [{"at_s": 0, "do": "place", "x": 0.4},
      {"at_s": 0.5, "do": "pose", "for_s": 3, "keys": [{"t_s": 0}, {"t_s": 0.8, "body": {"dy": 0.3}, "angles": {"thigh_r": -80}}]},
      {"at_s": 4, "do": "expression", "expression": "happy"}]


class CharacterMove(unittest.TestCase):
    def test_good_moves_pass(self):
        self.assertEqual(cm.check(OK)[1], [])

    def test_too_long_or_broken(self):
        long_ = OK + [{"at_s": 18, "do": "pose", "for_s": 5, "keys": [{"t_s": 0}]}]
        self.assertIn("at most 20 s", " ".join(cm.check(long_)[1]))
        self.assertTrue(cm.check([{"at_s": 0, "do": "pose", "keys": [{"t_s": 0, "angles": {"wing": 4}}]}])[1])
        self.assertIn("1-12 moves", cm.check([])[1][0])

    def test_the_job_is_routed(self):
        self.assertEqual(routing.ROUTES["character_move"], "tasks/character-move.md")


if __name__ == "__main__":
    unittest.main()
