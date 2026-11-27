"""Animals on four legs (hub batch 1, phase 3): the body type from a cast card, the animal prompt, the
cutter on Pepper's sheet (a black cat Claude drew in code: fixtures/make_pepper_sheet.py), the rig, the
poses on the floor and the planted gaits. No Remotion (the build runs without its preview)."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))

import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import quadruped as q  # noqa: E402
import rig_library as rl  # noqa: E402

SHEET = os.path.join(HERE, "fixtures", "pepper-quadruped-sheet.png")


class BodyType(unittest.TestCase):
    def test_animals_from_the_cast_card(self):
        for t in ("Pepper, black cat, the pizzeria's cat", "Biscuit — a golden retriever puppy", "the shop's pet",
                  "Tabby kitten, scared of everything", "a fox", "Old dog"):
            self.assertEqual(q.body_type(t), "quadruped", t)

    def test_people_stay_people(self):
        for t in ("Rico, pizza delivery rider", "Mira Hale, rookie field agent", "Catherine", "cat owner who hates dogs",
                  "Scatter brained clerk", "Doug, night guard", ""):
            self.assertEqual(q.body_type(t), "biped", t)


class Prompt(unittest.TestCase):
    def test_the_animal_prompt_asks_for_every_row(self):
        p = q.prompt("Pepper", "a small black cat with yellow-green eyes and a red collar", "flat cartoon")
        for w in ("Pepper", "red collar", "SIDE VIEW facing RIGHT", "THREE-QUARTER", "NO ears", "4 parts", "BASE piece",
                  "TIP piece", "ONE ear seen from the front", "Row 9, EXPRESSION MOUTHS", "ROUND", "30 pixels"):
            self.assertIn(w, p)
        self.assertNotIn("HANDS", p)
        self.assertEqual(len(q.LAYOUT), 9)
        self.assertEqual(sum(len(r[1]) for r in q.LAYOUT), len(q.PARTS))


class PepperBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder = cb.from_sheet(SHEET, cls.tmp, "pepper", "Pepper", "upload", "pepper-test", body="quadruped", log=lambda m: None)
        with open(os.path.join(cls.folder, "build.json")) as fh:
            cls.build = json.load(fh)
        with open(os.path.join(cls.folder, "parts.json")) as fh:
            cls.m = json.load(fh)
        cls.rig = cls.m["parts"]["character"]["pepper"]["rig"]
        cls.sizes = {k: tuple(v["size"]) for k, v in cls.rig["pieces"].items()}

    def test_the_sheet_cuts_into_every_part(self):
        rows = self.build["cut"]["rows"]
        self.assertEqual([r["row"] for r in rows], [r for r, _ in q.LAYOUT])
        self.assertTrue(all(r["found"] == r["parts"] and not r["dropped"] for r in rows), rows)
        self.assertEqual(self.build["body"], "quadruped")

    def test_the_manifest_is_an_animal(self):
        self.assertEqual(self.m["body"], "quadruped")
        self.assertEqual(self.m["roles"], {"idle": "idle", "walk": "walk", "run": "trot"})
        for a in ("sit", "lie_down", "jump", "stretch", "tail_swish", "ear_twitch", "head_turn", "walk", "trot"):
            self.assertIn(a, self.m["actions"])
        for a in ("point", "wave", "open_palm", "fist", "hand_on_hip"):
            self.assertNotIn(a, self.m["actions"], "an animal never points or waves")
        self.assertTrue(self.m["actions"]["jump"].get("hop"))
        self.assertEqual(set(self.rig["views"]), {"side", "three-quarter"})
        self.assertEqual(self.rig["views"]["side"]["faces"], "side")
        self.assertEqual(self.rig["views"]["three-quarter"]["faces"], "camera")

    def test_four_legs_a_tail_and_two_ears_in_each_view(self):
        for v, ears in (("side", ("ear_near", "ear_far")), ("three-quarter", ("ear_r", "ear_l"))):
            ids = {b["id"] for b in self.rig["views"][v]["bones"]}
            for b in ("upper_fn", "lower_fn", "upper_ff", "lower_ff", "upper_bn", "lower_bn", "upper_bf", "lower_bf",
                      "tail_1", "tail_2", "tail_3", "head", "eye_r", "eye_l", "mouth") + ears:
                self.assertIn(b, ids, (v, b))
            self.assertEqual(len(rl.rig_feet(self.rig, v)), 4)

    def test_the_face_slots_are_a_persons(self):
        self.assertEqual(len(self.rig["slots"]["mouth"]["states"]), 16)       # nine lip-sync, five expression, hub batch 5's tight and tense
        self.assertIn("closed", self.rig["slots"]["eye"]["states"])
        self.assertGreaterEqual(len(self.rig["face"]["expressions"]), 6)

    def _lowest(self, view, pose):
        pv = self.rig["poses"][pose]["views"][view]
        placed = rl.rig_pose(self.rig, view, self.sizes, angles=pv.get("angles"), offset=(0.0, self.rig["views"][view]["shift"] + pv.get("drop", 0)))
        rest = rl.rig_pose(self.rig, view, self.sizes, offset=(0.0, self.rig["views"][view]["shift"]))
        ground = max(rl._lowest_contact(self.rig, rest, f)[0][1] for f in rl.rig_feet(self.rig, view))
        # each paw against its own rest height (the far legs stand a little higher: they are further back)
        paws = {f: rl._lowest_contact(self.rig, placed, f)[0][1] - rl._lowest_contact(self.rig, rest, f)[0][1] + ground
                for f in rl.rig_feet(self.rig, view)}
        return ground, paws

    def test_sitting_the_front_paw_is_on_the_floor_and_nothing_under_it(self):
        for v in ("side", "three-quarter"):
            ground, paws = self._lowest(v, "sit")
            self.assertGreater(self.rig["poses"]["sit"]["views"][v]["drop"], 10, "the hips go down")
            self.assertLess(abs(paws["lower_fn"] - ground), 3, (v, paws, ground))      # the near front paw stands on the floor
            self.assertLessEqual(max(paws.values()), ground + 6, "nothing goes through the floor")

    def test_lying_down_is_low_and_never_under_the_floor(self):
        for v in ("side", "three-quarter"):
            ground, paws = self._lowest(v, "lie_down")
            self.assertGreater(self.rig["poses"]["lie_down"]["views"][v]["drop"], 10)
            self.assertLessEqual(max(paws.values()), ground + 6)

    def test_the_gaits_keep_a_paw_planted(self):
        for g in ("walk", "run"):
            gait = self.rig["gaits"][g]
            self.assertEqual(gait["slide"], 0.0, g)
            self.assertGreater(gait["stride"], 40, g)
        self.assertGreater(self.rig["gaits"]["run"]["stride"], self.rig["gaits"]["walk"]["stride"], "a trot covers more ground")

    def test_a_person_still_builds_as_before(self):
        folder = cb.from_sheet(os.path.join(HERE, "fixtures", "rico-sheet-v8.png"), self.tmp, "rico", "Rico", "upload", "rico-test",
                               log=lambda m: None)
        with open(os.path.join(folder, "parts.json")) as fh:
            m = json.load(fh)
        self.assertNotIn("body", m)
        self.assertIn("point", m["actions"])
        self.assertEqual(set(m["parts"]["character"]["rico"]["rig"]["views"]), {"front", "three-quarter"})


class SheetJson(unittest.TestCase):
    def test_the_synced_sheet_json_carries_the_animal_prompt(self):
        d = ps.sheet_json()
        self.assertIn("quadruped", d)
        self.assertIn("{who}", d["quadruped"]["prompt"])
        self.assertEqual([r["row"] for r in d["quadruped"]["rows"]], [r for r, _ in q.LAYOUT])
        self.assertIn("cat", d["quadruped"]["animal_words"])


if __name__ == "__main__":
    unittest.main()
