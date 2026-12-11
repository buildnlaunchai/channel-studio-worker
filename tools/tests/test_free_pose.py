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
    {"t_s": 1.6, "angles": {"upper_arm_r": -160, "upper_arm_l": 20}, "ease": "linear", "attach": [{"prop": "goggles", "bone": "head"}]}]}


class FreePose(unittest.TestCase):
    def test_a_swim_is_a_pose(self):
        self.assertEqual(c.check_motion([{"at_s": 0, "do": "place", "x": 0.2}, SWIM], "Nova", member=RIG)[1], [])

    def test_mistakes_are_named(self):
        bad = dict(SWIM, keys=[{"t_s": 1}, {"t_s": 0.5, "angles": {"tail": 5}}, {"t_s": 2, "reach": [{"end": "nose", "at": [0, 0]}]}, {"t_s": 3, "wings": 1}, {"t_s": 4, "attach": [{"prop": "cup", "bone": "tail"}]}])
        p = c.check_motion([bad], "Nova", member=RIG)[1]
        joined = " ".join(p)
        for words in ("rising", "must be a bone", "reach is", "unknown fields", "attach is"):
            self.assertIn(words, joined)
        self.assertIn("only a rig character", c.check_motion([SWIM], "Nova", member={"kind": "parts"})[1][0])

    def test_rig_core_plays_it(self):
        src = open(RIG_CORE, encoding="utf-8").read()
        for s in ("export type FreePoseKey", "export const freePoseAt", "export const POSE_LIMITS", "case 'pose':", "'pose'] as const"):
            self.assertIn(s, src)


class NobodyOnlyStands(unittest.TestCase):
    def plan(self, **person):
        return {"scenes": [{"id": "S1", "start_s": 0, "end_s": 8, "characters": [dict({"name": "Bea", "appearance": "new", "role": "baker"}, **person)]}]}

    def test_a_person_who_only_stands_is_named(self):
        p = c.still_people(self.plan()["scenes"], [{"scene": "S1", "name": "Bea", "as": "new"}])
        self.assertIn("only stands there", p[0])

    def test_a_move_or_a_reason_is_enough(self):
        for person in ({"motion": [{"at_s": 0, "do": "place", "x": 0.5}, SWIM]}, {"still_because": "she freezes in shock"}):
            self.assertEqual(c.still_people(self.plan(**person)["scenes"], [{"scene": "S1", "name": "Bea", "as": "new"}]), [])
        only_face = {"motion": [{"at_s": 0, "do": "place", "x": 0.5}, {"at_s": 1, "do": "expression", "expression": "sad"}]}
        self.assertTrue(c.still_people(self.plan(**only_face)["scenes"], [{"scene": "S1", "name": "Bea", "as": "new"}]))


if __name__ == "__main__":
    unittest.main()
