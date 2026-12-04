import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import repertory as rp  # noqa: E402

# the live Repertory's shape (4 Dec 2026): roles and tags only, no look text
REP = {"supporting_repertory": True, "repertory": [
    {"character_id": "amara", "name": "Amara", "roles": ["girl", "student", "child"], "tags": ["girl", "child", "dark skin"]},
    {"character_id": "byte", "name": "Byte", "roles": ["hacker", "programmer"], "tags": ["man", "young adult", "light skin"],
     "uses": [{"ref": "episode:x", "at": "2026-12-01"}]},
    {"character_id": "priya", "name": "Priya", "roles": ["office worker", "employee", "clerk"], "tags": ["woman", "young adult"]},
    {"character_id": "reyes", "name": "Officer Reyes", "roles": ["police officer", "cop"], "tags": ["man", "adult"],
     "uses": [{"ref": "episode:y", "at": "2026-12-02"}]},
]}
CAST = {"characters": [{"key": "mira", "name": "Mira", "role": "lead"}]}


class EverydayTest(unittest.TestCase):
    def test_the_bezos_shareholder_gets_a_repertory_character(self):
        # the Bezos video: "Shareholder (generic original figure)", role "Amazon shareholder", marked new
        res = rp.people([{"name": "Shareholder (generic original figure)", "kind": "new", "role": "Amazon shareholder", "scenes": 3}],
                        CAST, REP)
        p = res["people"][0]
        self.assertEqual(p["kind"], "repertory")
        self.assertIn(p["played_by"], {"Priya"})          # least used adult (Byte and Reyes were used before)
        self.assertTrue(res["changed"])

    def test_a_man_stays_a_man(self):
        r = rp.resolve({"role": "shareholder", "look": "a man in a suit"}, REP, fallback=True)
        self.assertEqual(r["as"], "repertory")
        self.assertIn(r["name"], {"Byte", "Officer Reyes"})

    def test_a_child_is_only_played_by_a_child(self):
        r = rp.resolve({"role": "customer", "look": "a little girl"}, REP, fallback=True)
        self.assertEqual(r["name"], "Amara")

    def test_a_costume_role_never_falls_back(self):
        r = rp.resolve({"role": "astronaut"}, REP, fallback=True)
        self.assertEqual(r["as"], "new")

    def test_the_old_call_does_not_fall_back(self):
        # ideas.py uses resolve without fallback: a role nobody plays still needs a new character
        self.assertEqual(rp.resolve({"role": "shareholder", "appearance": "repertory"}, REP)["as"], "new")

    def test_a_reason_keeps_them_new(self):
        res = rp.people([{"name": "Founder", "kind": "new", "role": "founder", "reason": "a real person, drawn as an original figure"}],
                        CAST, REP)
        self.assertEqual(res["people"][0]["kind"], "new")
        self.assertFalse(res["changed"])

    def test_cast_and_switch_off_are_left_as_they_are(self):
        needs = [{"name": "Mira", "kind": "cast", "cast_key": "mira"}, {"name": "Customer", "kind": "new", "role": "customer"}]
        self.assertEqual(rp.people(needs, CAST, {**REP, "supporting_repertory": False})["people"], needs)
        self.assertEqual(rp.people(needs, CAST, REP)["people"][0], needs[0])

    def test_two_people_never_share_one_character(self):
        res = rp.people([{"name": "Investor A", "kind": "new", "role": "investor", "look": "woman"},
                         {"name": "Investor B", "kind": "new", "role": "investor", "look": "woman"}], CAST, REP)
        a, b = res["people"]
        self.assertEqual(a["played_by"], "Priya")
        self.assertNotEqual(b.get("played_by"), "Priya")

    def test_a_plan_marked_new_is_flagged(self):
        plan = {"scenes": [{"id": "S1", "characters": [{"name": "Shareholder", "appearance": "new", "role": "shareholder"}]}]}
        res = rp.who_plays(plan, CAST, REP)
        self.assertEqual(len(res["use_repertory"]), 1)
        self.assertTrue(any("set appearance repertory" in w for w in res["warnings"]))
        plan["scenes"][0]["characters"][0]["reason"] = "a real person"
        self.assertEqual(rp.who_plays(plan, CAST, REP)["use_repertory"], [])


class MainCharacterTest(unittest.TestCase):
    def test_a_main_character_is_never_cast_from_the_repertory(self):
        plan = {"scenes": [{"id": "S1", "characters": [{"name": "Rex", "role": "customer", "appearance": "new", "importance": "main"}]}]}
        self.assertEqual(rp.who_plays(plan, CAST, REP)["use_repertory"], [])
        res = rp.people([{"name": "Rex", "kind": "new", "role": "customer", "importance": "main"}], CAST, REP)
        self.assertEqual(res["people"][0]["kind"], "new")


if __name__ == "__main__":
    unittest.main()
