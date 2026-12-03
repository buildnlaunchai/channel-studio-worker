"""Tests for a channel's characters (tools/characters.py, contract 25): the
Hub's cast answer (the DIT seed), its checks (exact ids, unique keys, no
twins, installed libraries, voices, sway), the plan's on-screen people
(cast members by key or name, silhouettes, off screen, from behind refused
without back views; Look figures are in test_look_figures.py), proposals for a role that
repeats (stable, never a twin of the cast), fetch through a stand-in Hub,
and movement (contract 26): every move's fields and order, actions only from
the member's own (a frames library's sequences, a parts library's poses),
silhouettes that only walk, run, turn and jump, nobody moving off screen.
"""
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402
import rig_library as rl  # noqa: E402

with open(os.path.join(rl.LIBS, "seeds", "dit.json"), encoding="utf-8") as _fh:
    SEED = json.load(_fh)
CHANNEL = "00000000-0000-4000-8000-000000000001"


def member(data, key):
    """One cast member of an answer, by its key."""
    return next(c for c in data["characters"] if c["key"] == key)


def answer(mutate=None):
    """bin/hub channel_characters' answer for the DIT channel after the v26 and v27 seeds."""
    data = {"channel_id": CHANNEL, "characters": copy.deepcopy(SEED["characters"])}
    if mutate:
        mutate(data)
    return data


def plan(*scenes):
    return {"schema": "ytch.plan/1", "scenes": [{"id": f"S{i + 1}", "characters": c} for i, c in enumerate(scenes)]}


class CastTest(unittest.TestCase):



    def test_messages(self):
        # hub batch 6: a member whose library is not there is MISSING (listed with why), the rest of the cast loads
        def add(d):
            d["characters"].append(dict(d["characters"][0], key="mira-2", name="Mira Two", library="no-such-library", seed=77))
        cast = ch.load_cast(answer(add))
        gone = cast["missing"][0]
        self.assertEqual(gone["key"], "mira-2")
        self.assertIn("no-such-library is not available", gone["why"])
        self.assertIn("has no character yet: build one in Characters", gone["text"])
        self.assertEqual(len(cast["characters"]), 1)

    def test_fetch(self):
        calls = []

        def fake_hub(tool, args):
            calls.append((tool, args))
            return {"characters": copy.deepcopy(SEED["characters"])}
        cast = ch.fetch(CHANNEL, hub_fn=fake_hub)
        self.assertEqual(calls, [("channel_characters", {"channel_id": CHANNEL})])
        self.assertEqual(cast["channel_id"], CHANNEL)
        self.assertEqual(len(cast["characters"]), 1)
        with self.assertRaises(ch.CastError):
            ch.fetch(CHANNEL, hub_fn=lambda t, a: None)


class PeopleTest(unittest.TestCase):
    def setUp(self):
        self.cast = ch.load_cast(answer())



    def test_from_behind_needs_a_back_view(self):
        rep = ch.check_people(plan([{"name": "Driver", "appearance": "from_behind"}]), self.cast)
        self.assertFalse(rep["ok"])
        self.assertIn("no installed library has back views", rep["problems"][0])

    def test_unknown_cast_key(self):
        rep = ch.check_people(plan([{"name": "X", "cast": "janitor"}]), self.cast)
        self.assertFalse(rep["ok"])
        self.assertIn("janitor", rep["problems"][0])

    def test_a_repeated_role_is_never_proposed(self):
        rep = ch.check_people(plan([{"name": "Night janitor", "appearance": "silhouette", "art_choice": "only his shadow"}],
                                   [{"name": "Night Janitor", "appearance": "silhouette", "art_choice": "only his shadow"}],
                                   [{"name": "A courier", "appearance": "off_screen"}]), self.cast)
        self.assertTrue(rep["ok"])
        self.assertNotIn("proposals", rep)       # 3 Dec 2026: no proposals; Claude never builds a cast member

    def test_no_scenes(self):
        with self.assertRaises(ch.CastError):
            ch.check_people({"schema": "ytch.plan/1"}, self.cast)




class MotionTest(unittest.TestCase):
    """scenes[].characters[].motion (contract 26) in tools/characters.py people."""

    def setUp(self):
        self.cast = ch.load_cast(answer())


    def _scene(self, *people, start=0, end=12):
        return {"schema": "ytch.plan/1", "scenes": [{"id": "S1", "start_s": start, "end_s": end, "characters": list(people)}]}





    def test_bad_moves(self):
        cases = [
            ({"at_s": 1, "do": "teleport"}, "do must be one of"),
            ({"at_s": 1, "do": "walk_to", "x": 1.4}, "x is where the feet stand"),
            ({"at_s": 1, "do": "walk_to"}, "needs x"),
            ({"at_s": 1, "do": "enter", "from": "top", "x": 0.5}, "from must be left or right"),
            ({"at_s": 1, "do": "exit", "to": "left", "gait": "crawl"}, "gait must be walk or run"),
            ({"at_s": 1, "do": "action", "action": "wave", "for_s": 99}, "for_s must be"),
            ({"at_s": 1, "do": "action", "action": "Wave!"}, "action must be an action id"),
            ({"at_s": -1, "do": "face", "dir": "left"}, "at_s must be"),
            ({"at_s": 30, "do": "face", "dir": "left"}, "outside its scene"),
            ({"at_s": 1, "do": "face", "dir": "left", "speed": 2}, "unknown fields speed"),
            ("walk", "must be an object"),
        ]
        for mv, want in cases:
            with self.subTest(want=want):
                rep = ch.check_people(self._scene({"name": "Mira", "cast": "mira", "motion": [mv]}), self.cast)
                self.assertFalse(rep["ok"])
                self.assertIn(want, " | ".join(rep["problems"]))
        rep = ch.check_people(self._scene({"name": "Mira", "cast": "mira", "motion": "walk in"}), self.cast)
        self.assertIn("motion must be a list", rep["problems"][0])

    def test_order_on_and_off_the_stage(self):
        def probs(*moves):
            return ch.check_people(self._scene({"name": "Mira", "cast": "mira", "motion": list(moves)}), self.cast)["problems"]
        self.assertIn("time order", probs({"at_s": 3, "do": "walk_to", "x": 0.5}, {"at_s": 2, "do": "walk_to", "x": 0.2})[0])
        self.assertIn("place only as the first move", probs({"at_s": 1, "do": "walk_to", "x": 0.5}, {"at_s": 2, "do": "place", "x": 0.2})[0])
        self.assertIn("comes after the exit", probs({"at_s": 1, "do": "exit", "to": "left"}, {"at_s": 3, "do": "walk_to", "x": 0.2})[0])
        self.assertIn("already on the stage", probs({"at_s": 1, "do": "enter", "from": "left", "x": 0.3},
                                                    {"at_s": 3, "do": "enter", "from": "left", "x": 0.4})[0])
        self.assertEqual(probs({"at_s": 1, "do": "enter", "from": "left", "x": 0.3}, {"at_s": 3, "do": "exit", "to": "right"},
                               {"at_s": 6, "do": "enter", "from": "right", "x": 0.7}), [], "exit, then enter again")
        self.assertIn("at most 40 moves", probs(*[{"at_s": 1 + i * 0.1, "do": "face", "dir": "left"} for i in range(41)])[0])

    def test_a_fetched_cast_file_reads_again(self):
        # fetch writes the checked cast; people and propose read that file again (this failed before contract 26)
        again = ch.load_cast(json.loads(json.dumps(self.cast)))
        self.assertEqual(again, self.cast)
        lied = json.loads(json.dumps(self.cast))
        lied["characters"][0]["actions"] = ["fly"]
        self.assertNotIn("fly", ch.load_cast(lied)["characters"][0]["actions"], "derived keys are worked out again")

    def test_off_screen_does_not_move(self):
        rep = ch.check_people(self._scene({"name": "Caller", "appearance": "off_screen",
                                           "motion": [{"at_s": 1, "do": "face", "dir": "left"}]}), self.cast)
        self.assertIn("off screen, so it has no motion", rep["problems"][0])


    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            castf = os.path.join(tmp, "characters.json")
            with open(castf, "w", encoding="utf-8") as fh:
                json.dump(self.cast, fh)
            planf = os.path.join(tmp, "plan.json")
            with open(planf, "w", encoding="utf-8") as fh:
                json.dump(self._scene({"name": "Mira", "cast": "mira", "motion": [{"at_s": 1, "do": "action", "action": "moonwalk"}]}), fh)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ch.main(["people", planf, "--cast", castf]), 1)
            self.assertIn("cannot 'moonwalk'", out.getvalue())


if __name__ == "__main__":
    unittest.main()


class PeopleRulesTest(unittest.TestCase):
    """2 Dec 2026: only Caparison rigs, the Repertory and Claude's own designs draw people; no Extras, no Look figures,
    a silhouette only as an art choice, never the same character twice in one shot."""

    def setUp(self):
        self.cast = ch.load_cast(answer())

    def test_the_same_character_twice_in_one_shot(self):
        rep = ch.check_people(plan([{"name": "Mira", "cast": "mira"}, {"name": "Mira again", "cast": "mira"}]), self.cast)
        self.assertTrue(any("never the same character twice" in p for p in rep["problems"]), rep["problems"])
        rep = ch.check_people(plan([{"name": "Mira", "cast": "mira"}], [{"name": "Mira", "cast": "mira"}]), self.cast)
        self.assertFalse(any("twice" in p for p in rep["problems"]), rep["problems"])

    def test_a_silhouette_needs_an_art_choice(self):
        rep = ch.check_people(plan([{"name": "A guard", "appearance": "silhouette"}]), self.cast)
        self.assertTrue(any("never a default" in p for p in rep["problems"]), rep["problems"])
        rep = ch.check_people(plan([{"name": "A guard", "appearance": "silhouette",
                                     "art_choice": "a shadow on the wall builds suspense"}]), self.cast)
        self.assertFalse(any("never a default" in p for p in rep["problems"]), rep["problems"])

    def test_no_extras(self):
        rep = ch.check_people(plan([{"name": "A shopper", "appearance": "extra"}]), self.cast)
        self.assertFalse(rep["ok"])
        bad = ch.check_crowd({"crowd": {"mode": "extras", "count": 4}}, "S1")
        self.assertIn("Extras are gone", bad[0])
        self.assertEqual(ch.check_crowd({"crowd": {"mode": "repertory", "count": 4}}, "S1"), [])
        self.assertEqual(ch.check_crowd({"crowd": {"mode": "claude", "count": 4}}, "S1"), [])
        self.assertIn("art_choice", ch.check_crowd({"crowd": {"mode": "silhouettes", "count": 4}}, "S1")[0])

