"""4 Dec 2026: an uploaded rig no longer reads as a robot: no grey ball joints on the limb ends, talk gestures."""
import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import autorig  # noqa: E402

GREEN, GREY, INK = (0.29, 0.35, 0.22), (0.82, 0.80, 0.78), (0.08, 0.08, 0.08)


def limb(h=200, w=60, disc_top=True, disc_bottom=True, colour=GREEN):
    """A limb piece: a coloured bar with an outline and a light grey disc at each end (as an AI parts sheet draws it)."""
    a = np.zeros((h, w, 4))
    a[:, :, 3] = 0
    a[5:h - 5, 5:w - 5, :3] = colour
    a[5:h - 5, 5:w - 5, 3] = 1
    a[5:h - 5, 5:8, :3] = INK
    a[5:h - 5, w - 8:w - 5, :3] = INK
    yy, xx = np.mgrid[0:h, 0:w]
    for on, cy in ((disc_top, 22), (disc_bottom, h - 22)):
        if on:
            d = np.hypot(xx - w / 2, yy - cy) < 18
            a[d, :3] = GREY
            a[d, 3] = 1
    return a


class PlainJoints(unittest.TestCase):
    def test_a_grey_disc_takes_the_limb_colour_and_the_outline_stays(self):
        a, n = autorig.plain_joint_disc(limb(), ("top", "bottom"))
        self.assertGreater(n, 500)
        self.assertTrue(np.allclose(a[22, 30, :3], GREEN, atol=0.04))
        self.assertTrue(np.allclose(a[178, 30, :3], GREEN, atol=0.04))
        self.assertTrue(np.allclose(a[100, 6, :3], INK, atol=0.01))

    def test_only_the_named_ends_are_painted(self):
        a, _ = autorig.plain_joint_disc(limb(), ("top",))
        self.assertTrue(np.allclose(a[22, 30, :3], GREEN, atol=0.04))
        self.assertTrue(np.allclose(a[178, 30, :3], GREY, atol=0.01))   # a shin's bottom (a shoe's sole) is never touched

    def test_a_grey_limb_and_a_limb_without_discs_are_left_alone(self):
        for piece in (limb(colour=(0.8, 0.8, 0.79)), limb(disc_top=False, disc_bottom=False)):
            a, n = autorig.plain_joint_disc(piece)
            self.assertEqual(n, 0)
            self.assertTrue(np.allclose(a, piece))

    def test_plain_joints_works_on_the_limb_pieces_only(self):
        out, done = autorig.plain_joints({"forearm": limb(), "torso-front": limb(), "shin-front": limb()})
        self.assertEqual(sorted(done), ["forearm", "shin-front"])
        self.assertTrue(np.allclose(out["torso-front"], limb()))


class TalkPoses(unittest.TestCase):
    def test_every_talk_pose_has_both_views_and_uses_rig_bones(self):
        bones = {"upper_arm_r", "forearm_r", "upper_arm_l", "forearm_l", "torso", "head"}
        for k, p in autorig.TALK_POSES.items():
            self.assertEqual(set(p["views"]), {"front", "three-quarter"}, k)
            for v in p["views"].values():
                self.assertTrue(set(v["angles"]) <= bones, k)

    def test_add_talk_poses_adds_what_a_built_rig_lacks_and_the_actions(self):
        man = {"parts": {"character": {"c": {"rig": {"poses": {"wave": {"label": "Wave", "views": {}}}}}}}, "actions": {"wave": {"pose": "wave"}}}
        added = autorig.add_talk_poses(man)
        self.assertEqual(added, sorted(autorig.TALK_POSES))
        self.assertIn("explain", man["parts"]["character"]["c"]["rig"]["poses"])
        self.assertEqual(man["actions"]["shrug"]["pose"], "shrug")
        self.assertEqual(autorig.add_talk_poses(man), [])     # twice is the same

    def test_the_cli_paints_a_built_folder_in_place(self):
        import png_io
        with tempfile.TemporaryDirectory() as d:
            png_io.write_png(os.path.join(d, "thigh.png"), limb())
            self.assertEqual(autorig.main(["plain-joints", d]), 0)
            a = png_io.read_rgba(os.path.join(d, "thigh.png"))
            a = a / 255.0 if a.max() > 1 else a
            self.assertTrue(np.allclose(a[22, 30, :3], GREEN, atol=0.05))


if __name__ == "__main__":
    unittest.main()
