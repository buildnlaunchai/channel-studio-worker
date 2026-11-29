"""Snowy Studio's changes to the character builder (tools/caparison/worker_rig_patches.py)."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402

SKIN = np.array([0.80, 0.55, 0.40])
HAIR = np.array([0.20, 0.15, 0.12])


def long_hair_head(h=300, w=240, hair_below=0.3):
    """A face (skin oval) with dark hair around it that hangs well below the chin."""
    yy, xx = np.mgrid[:h, :w]
    a = np.zeros((h, w, 4))
    hair = (((yy - 0.45 * h) / (0.5 * h)) ** 2 + ((xx - w / 2) / (0.48 * w)) ** 2) <= 1
    face_h = (1 - hair_below) * h * 0.55
    face = (((yy - 0.42 * h) / (face_h / 2)) ** 2 + ((xx - w / 2) / (0.3 * w)) ** 2) <= 1
    a[hair, :3] = HAIR
    a[hair, 3] = 1
    a[face, :3] = SKIN
    a[face, 3] = 1
    return a, float(np.where(face.any(axis=1))[0][-1])


class SkinChin(unittest.TestCase):
    def test_long_hair_below_the_chin_does_not_move_the_chin(self):
        head, chin = long_hair_head()
        m = autorig._mask(head)
        j = autorig.head_joints(m, head, SKIN)
        self.assertTrue(j.get("neckless"))
        self.assertAlmostEqual(j["chin"][1], chin, delta=0.03 * head.shape[0])
        self.assertAlmostEqual(j["chin"][0], head.shape[1] / 2, delta=3)
        self.assertGreater(autorig.head_joints_shape(m)["chin"][1] - j["chin"][1], 0.15 * head.shape[0])

    def test_the_chin_goes_onto_the_collar(self):
        head, _ = long_hair_head()
        m = autorig._mask(head)
        hj = autorig.head_joints(m, head, SKIN)
        torso = np.zeros((400, 300), bool)
        torso[100:380, 50:250] = True
        seat = autorig.seat_neck(torso, m, {"neck": [150.0, 95.0]}, hj)
        chin_at = seat[1] - (hj["neck"][1] - hj["chin"][1])
        self.assertGreater(chin_at, 100)                    # never above the collar: no gap
        self.assertLess(chin_at, 100 + 0.1 * m.shape[0])

    def test_a_mask_keeps_the_shape_rule(self):
        head, _ = long_hair_head()
        head[..., :3] = [0.5, 0.5, 0.55]                   # grey metal: no skin
        m = autorig._mask(head)
        self.assertEqual(autorig.head_joints(m, head, SKIN), autorig.head_joints_shape(m))


class FaceParts(unittest.TestCase):
    def test_parts_turned_off_stay_in_the_view_but_are_never_drawn(self):
        rig = {"views": {"front": {"bones": [{"id": "head"}, {"id": "mouth", "slot": "mouth"}, {"id": "eye_r", "slot": "eye"}],
                                   "draw": ["head", "mouth", "eye_r"]}}}
        out = autorig.without_face_parts(rig, ["mouth"])
        bones = {b["id"]: b for b in out["views"]["front"]["bones"]}
        self.assertEqual(out["views"]["front"]["draw"], ["head", "mouth", "eye_r"])
        self.assertTrue(bones["mouth"].get("prop"))
        self.assertFalse(bones["eye_r"].get("prop"))
        self.assertEqual(autorig.face_off_of({"mouth": "none"}, {"face_off": ["eyes"]}, {"face_on": ["eyes"]}), ["mouth"])


if __name__ == "__main__":
    unittest.main()
