import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import png_io  # noqa: E402
import set_design as sd  # noqa: E402
import shot_check as sc  # noqa: E402

OBJ = ["a scarred iron anvil on an oak stump", "a brick forge with a roaring coal fire", "a leather bellows with brass nails",
       "a rack of long-handled tongs", "a water barrel with a rusted hoop", "a pile of coal in the corner",
       "a soot-black chimney hood", "half-finished breastplate on the bench", "a wooden bench cut with old marks",
       "hammers hung on pegs by the door", "a grindstone with a foot pedal", "an oil lamp with a cracked chimney",
       "sparks frozen in the fire light", "a small barred window with blue night", "straw on the stone floor",
       "a cloak thrown over a stool"]
LAYERS = ["back", "mid", "mid", "back", "floor", "floor", "back", "mid", "mid", "back", "mid", "near", "mid", "back", "floor", "near"]


def forge(n=16):
    return {"key": "forge", "name": "Forge", "scenes": ["S1", "S2"], "shots": ["wide", "close"],
            "objects": [{"what": w, "layer": l} for w, l in list(zip(OBJ, LAYERS))[:n]],
            "light": {"key": "left", "color": "#ffb060"}}


class SetDesignTest(unittest.TestCase):
    def test_a_rich_main_set_passes(self):
        self.assertTrue(sd.check({"sets": [forge()]})["ok"])

    def test_a_thin_main_set_and_vague_objects_fail(self):
        s = forge(8)
        s["objects"].append({"what": "props", "layer": "mid"})
        rep = sd.check({"sets": [s]})
        self.assertFalse(rep["ok"])
        self.assertTrue(any("not specific" in p for p in rep["problems"]))
        self.assertTrue(any("needs at least 15" in p for p in rep["problems"]))

    def test_every_scene_of_the_plan_has_a_set(self):
        rep = sd.check({"sets": [forge()]}, {"scenes": [{"id": "S1"}, {"id": "S3"}, {"id": "S4", "no_set": True}]})
        self.assertEqual([p for p in rep["problems"] if "S3" in p][0][:3], "S3:")
        self.assertFalse(any(p.startswith("S4") for p in rep["problems"]))

    def test_an_empty_still_is_flagged(self):
        d = tempfile.mkdtemp()
        try:
            blank = np.full((90, 160, 4), 120, np.uint8)
            png_io.write_png(os.path.join(d, "set-forge-wide.png"), blank)
            busy = (np.random.default_rng(1).random((90, 160, 4)) * 255).astype(np.uint8)
            busy[..., 3] = 255
            png_io.write_png(os.path.join(d, "set-forge-close.png"), busy)
            rep = sd.stills(d)
            by = {s["still"]: s for s in rep["stills"]}
            self.assertTrue(by["set-forge-wide.png"]["flags"])
            self.assertFalse(by["set-forge-close.png"]["flags"])
        finally:
            shutil.rmtree(d)


def shot(i, size, people=(), kind="story", length=5, props=()):
    return {"id": f"S{i}", "at_s": i * length, "end_s": (i + 1) * length, "size": size, "kind": kind,
            "people": list(people), "props": list(props)}


VIC = {"name": "Victor", "main": True, "box": [0.3, 0.2, 0.2, 0.7], "facing": "right", "moves": "leans on the counter, points at the ledger"}
VAL = {"name": "Valeria", "box": [0.6, 0.25, 0.2, 0.65], "facing": "left", "speaks": True, "moves": "folds her arms, steps back"}


class ShotCheckTest(unittest.TestCase):
    def test_a_good_mix_passes(self):
        rep = sc.check({"duration_s": 30, "people_story": True,
                        "shots": [shot(0, "wide", [dict(VIC, box=[0.3, 0.5, 0.08, 0.3])], kind="establishing"),
                                  shot(1, "medium", [VIC, VAL]), shot(2, "close", [VIC])]})
        self.assertTrue(rep["ok"], rep["problems"])

    def test_the_sample_mistakes_are_named(self):
        small = dict(VIC, box=[0.3, 0.5, 0.08, 0.3], facing="camera")
        other = dict(VAL, box=[0.6, 0.5, 0.08, 0.3], facing="camera")
        rep = sc.check({"duration_s": 30, "people_story": True,
                        "shots": [shot(0, "wide", [small, other]), shot(1, "wide", []), shot(2, "wide", [small],
                                  props=[{"what": "hammer", "box": [0.31, 0.5, 0.05, 0.05], "held_by": None}])]})
        text = " ".join(rep["problems"])
        for want in ("every shot is wide", "never taller", "do not face each other", "nobody in the frame", "floats"):
            self.assertIn(want, text)

    def test_nobody_only_stands_there(self):
        still = {k: v for k, v in VIC.items() if k != "moves"}
        rep = sc.check({"duration_s": 10, "shots": [shot(0, "medium", [still]), shot(1, "close", [VIC])]})
        self.assertIn("nobody moves", " ".join(rep["problems"]))
        rep = sc.check({"duration_s": 10, "shots": [dict(shot(0, "medium", [still]), still_because="she freezes"), shot(1, "close", [VIC])]})
        self.assertNotIn("nobody moves", " ".join(rep["problems"]))


if __name__ == "__main__":
    unittest.main()
