"""14 Dec 2026: one drawing per eye and brow state; the second eye and brow are mirrored in every view (not only facing us)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import rig_library as rl


def _rig(pattern, side_mirror=None):
    far = {} if side_mirror is None else {"mirror": side_mirror}
    bones = [{"id": "head", "piece": "head", "pivot": [50, 50]},
             {"id": "eye_r", "parent": "head", "at": [35, 40], "slot": "eye"},
             {"id": "eye_l", "parent": "head", "at": [65, 40], "slot": "eye", "scale": [0.78, 1], **far},
             {"id": "brow_l", "parent": "head", "at": [65, 30], "slot": "brow", "scale": [0.78, 1]}]
    return {"slots": {"eye": {"pattern": pattern, "default": "open"}, "brow": {"pattern": "brow-{state}", "default": "neutral"}},
            "views": {"side": {"faces": "side", "root": [0, 0], "bones": bones, "draw": [b["id"] for b in bones], "shift": 0}},
            "pieces": {}}


class PairedEyes(unittest.TestCase):
    sizes = {"head": [100, 100], "eye-open": [20, 10], "brow-neutral": [20, 6], "eye-open-": [20, 10]}

    def flips(self, rig):
        p = rl.rig_pose(rig, "side", self.sizes)
        return {b: p[b]["image"][0] < 0 for b in ("eye_r", "eye_l", "brow_l")}

    def test_three_quarter_second_eye_and_brow_mirrored(self):
        self.assertEqual(self.flips(_rig("eye-{state}")), {"eye_r": False, "eye_l": True, "brow_l": True})

    def test_own_left_and_right_pieces_not_mirrored(self):
        self.assertFalse(self.flips(_rig("eye-{state}-{side}"))["eye_l"])

    def test_a_rig_that_says_no_keeps_it(self):
        self.assertFalse(self.flips(_rig("eye-{state}", side_mirror=False))["eye_l"])


if __name__ == "__main__":
    unittest.main()
