"""Rig Studio (13 Dec 2026): a joint placed in one view moves only that view (fixes.view_joints)."""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402

PARTS = {
    "torso-front": {"size": [100, 160], "joints": {"neck": [50, 4], "shoulder_r": [12, 20], "shoulder_l": [88, 20], "waist": [50, 150]}},
}


class ViewJointsTest(unittest.TestCase):
    def test_only_the_named_view_changes(self):
        class FakeRig:
            pass
        calls = []

        def build(parts, face, name="C", feature_scale=None):
            calls.append(copy.deepcopy(parts))
            x = parts["upper-arm"]["joints"]["bottom"][0]
            return {"views": {v: {"bones": [{"id": "forearm_r", "at": [x, 0]}], "draw": ["forearm_r"]}
                              for v in ("front", "three-quarter", "back")}}
        real = autorig.build_rig
        autorig.build_rig = build
        try:
            parts = {"upper-arm": {"size": [40, 120], "joints": {"top": [20, 5], "bottom": [20, 110]}}}
            rig = build(parts, {})
            rig["views"]["front"]["draw"] = ["x", "forearm_r"]
            cb.apply_view_joints(rig, parts, {}, {"front": {"upper-arm": {"bottom": [26, 111]}, "nope": {"a": [1, 1]}}})
        finally:
            autorig.build_rig = real
        self.assertEqual(rig["views"]["front"]["bones"][0]["at"], [26.0, 0])
        self.assertEqual(rig["views"]["three-quarter"]["bones"][0]["at"], [20, 0])
        self.assertEqual(rig["views"]["back"]["bones"][0]["at"], [20, 0])
        self.assertEqual(rig["views"]["front"]["draw"], ["x", "forearm_r"])      # its draw order stays
        self.assertEqual(parts["upper-arm"]["joints"]["bottom"], [20, 110])      # the shared joints are not changed

    def test_nothing_named_changes_nothing(self):
        rig = {"views": {"front": {"bones": [1]}}}
        self.assertEqual(cb.apply_view_joints(rig, {}, {}, None), {"views": {"front": {"bones": [1]}}})


if __name__ == "__main__":
    unittest.main()
