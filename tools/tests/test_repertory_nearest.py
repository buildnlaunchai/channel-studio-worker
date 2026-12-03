import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import repertory as rp  # noqa: E402

REP = {"supporting_repertory": True, "repertory": [
    {"character_id": "a" * 8, "name": "Dana", "roles": ["doctor"], "tags": ["woman", "adult"], "description": "hospital doctor in a white coat"},
    {"character_id": "b" * 8, "name": "Old Sam", "roles": ["shopkeeper"], "tags": ["man", "elderly"], "description": "grey beard, apron"},
]}


class NearestTest(unittest.TestCase):
    def test_a_role_match_plays_first(self):
        r = rp.resolve({"appearance": "repertory", "role": "doctor"}, REP)
        self.assertEqual((r["as"], r["name"], r.get("nearest")), ("repertory", "Dana", None))

    def test_no_role_match_takes_the_nearest_repertory_character(self):
        r = rp.resolve({"appearance": "repertory", "role": "blacksmith", "look": "elderly man with a beard"}, REP)
        self.assertEqual((r["as"], r["name"], r["nearest"]), ("repertory", "Old Sam", True))

    def test_nothing_near_means_claude_draws_them(self):
        r = rp.resolve({"appearance": "repertory", "role": "astronaut"}, REP)
        self.assertEqual(r["as"], "new")

    def test_never_a_cast_member_as_the_nearest(self):
        cast = {"characters": [{"key": "mira", "name": "Mira", "role": "lead"}]}
        plan = {"scenes": [{"id": "S1", "characters": [{"name": "Astronaut", "appearance": "repertory", "role": "astronaut"}]}]}
        res = rp.who_plays(plan, cast, REP)
        self.assertNotEqual(res["people"][0].get("key"), "mira")


if __name__ == "__main__":
    unittest.main()
