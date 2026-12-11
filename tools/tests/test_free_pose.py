"""12 Dec 2026: free poses — Claude moves a rig character any way a shot needs (keys of angles, reaches and the body),
no fixed list of actions; checked before the plan is saved, and rig-core plays them."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import characters as c  # noqa: E402

RIG_CORE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "kits", "libraries", "rig-core.tsx")
RIG = {"kind": "rig"}
SWIM = {"at_s": 1, "do": "pose", "view": "side", "for_s": 3, "x": 0.8, "keys": [
    {"t_s": 0, "body": {"turn": 80, "dy": 0.3}, "angles": {"upper_arm_r": -160, "upper_arm_l": 20}},
    {"t_s": 0.8, "angles": {"upper_arm_r": 20, "upper_arm_l": -160}, "reach": [{"end": "foot_r", "at": [-0.5, 0.1]}]},
    {"t_s": 1.6, "angles": {"upper_arm_r": -160, "upper_arm_l": 20}, "ease": "linear"}]}


class FreePose(unittest.TestCase):
    def test_a_swim_is_a_pose(self):
        self.assertEqual(c.check_motion([{"at_s": 0, "do": "place", "x": 0.2}, SWIM], "Nova", member=RIG)[1], [])

    def test_mistakes_are_named(self):
        bad = dict(SWIM, keys=[{"t_s": 1}, {"t_s": 0.5, "angles": {"tail": 5}}, {"t_s": 2, "reach": [{"end": "nose", "at": [0, 0]}]}, {"t_s": 3, "wings": 1}])
        p = c.check_motion([bad], "Nova", member=RIG)[1]
        joined = " ".join(p)
        for words in ("rising", "must be a bone", "reach is", "unknown fields"):
            self.assertIn(words, joined)
        self.assertIn("only a rig character", c.check_motion([SWIM], "Nova", member={"kind": "parts"})[1][0])

    def test_rig_core_plays_it(self):
        src = open(RIG_CORE, encoding="utf-8").read()
        for s in ("export type FreePoseKey", "export const freePoseAt", "export const POSE_LIMITS", "case 'pose':", "'pose'] as const"):
            self.assertIn(s, src)


if __name__ == "__main__":
    unittest.main()
