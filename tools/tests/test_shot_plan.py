"""The shot planner's check refuses only real mistakes; the summary never judges (tools/shot_plan.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shot_plan as sp  # noqa: E402


def plan(*shots, chars=("Victor", "Cynthia")):
    return {"scenes": [{"id": "S1", "start_s": 0, "end_s": 20, "characters": [{"name": n} for n in chars], "shots": list(shots)}]}


class ShotPlanTest(unittest.TestCase):
    def test_a_good_plan_passes_without_quotas(self):
        # ten wide shots in a row, the same place: the planner's choice, never a refusal
        shots = [{"id": f"S1.{i}", "at_s": i, "end_s": i + 1, "size": "wide", "subject": "the castle",
                  "set": {"place": "castle"}} for i in range(10)]
        self.assertEqual(sp.check(plan(*shots)), [])
        self.assertEqual(sp.summary(plan(*shots))["places"]["castle"]["uses"], 10)

    def test_real_mistakes(self):
        cast = {"characters": [{"key": "victor", "name": "Victor", "expressions": ["neutral", "scared"]}]}
        p = sp.check(plan({"id": "a", "at_s": 0, "end_s": 2, "size": "close", "people": [{"name": "Victor", "expression": "smug"}]},
                          {"id": "b", "at_s": 2, "end_s": 4, "size": "two_shot", "people": [{"name": "Victor"}, {"name": "victor"}]},
                          {"id": "c", "at_s": 4, "end_s": 30, "size": "medium", "people": [{"name": "Werner"}]},
                          {"id": "d", "at_s": 5, "end_s": 6, "size": "close"}), cast)
        text = " | ".join(p)
        for want in ("cannot show 'smug'", "twice", "outside its scene", "not in scene S1", "say what the shot shows"):
            self.assertIn(want, text)

    def test_colour_script_and_frames(self):
        pl = plan({"id": "a", "at_s": 0, "end_s": 2, "size": "insert", "subject": "the mask"})
        pl["chapters"] = [{"id": "c1", "colour": {"mood": "cold", "palette": ["#112233", "blue"]}}]
        self.assertTrue(any("#RRGGBB" in x for x in sp.check(pl)))
        self.assertEqual(sp.frames(pl, 30), [{"id": "a", "frame": 30}])


if __name__ == "__main__":
    unittest.main()
