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
    def test_the_seed(self):
        cast = ch.load_cast(answer())
        keys = [c["key"] for c in cast["characters"]]
        self.assertEqual(keys, ["mira", "agent", "scientist", "guard", "clerk", "civilian"])
        agent = cast["characters"][1]
        self.assertEqual(agent["parts"]["pose"], "standing/crossed-arms-2")
        self.assertEqual(len(agent["poses"]["pose"]), 4)
        self.assertTrue(all(c["can_blink"] and c["can_talk"] for c in cast["characters"]))
        seeds = [c["seed"] for c in cast["characters"]]
        self.assertEqual(len(seeds), len(set(seeds)), "two cast members would blink together")
        self.assertEqual(cast["credits"], ["Characters: Caparison's own cut-out rigs",
                                           "Characters: Open Peeps by Pablo Stanley (openpeeps.com), CC0"])
        self.assertEqual(agent["credit"], cast["credits"][1])
        self.assertEqual(ch.load_cast(answer()), cast, "the same cast every load")
        # the lead: Mira Hale, a rig character (our own art)
        mira = cast["characters"][0]
        self.assertEqual((mira["name"], mira["role"], mira["library"]), ("Mira Hale", "rookie field agent", "caparison-rigs"))
        self.assertEqual(mira["parts"], {"character": "mira-hale", "view": "three-quarter"})
        self.assertEqual((mira["kind"], mira["talk_mode"]), ("rig", "mouth"))
        self.assertEqual(mira["actions"], ["fist", "hand_on_hip", "idle", "jump", "open_palm", "point", "run", "walk", "write"])
        self.assertEqual(mira["expressions"], ["neutral", "suspicious", "shocked", "tired", "determined", "smile"])
        self.assertEqual(mira["views"], ["front", "three-quarter"])

    def test_each_library_its_credit(self):
        def add(d):
            d["characters"].append({"key": "visitor", "name": "Visitor", "library": "humaaans",
                                    "parts": {"bottom": "standing/skirt", "body": "trench-coat", "head": "pony"}, "tint": "#915B3C"})
        cast = ch.load_cast(answer(add))
        self.assertEqual(len(cast["credits"]), 3)       # the rigs, Open Peeps and Humaaans, once each
        self.assertIn("Humaaans", cast["credits"][-1])
        self.assertFalse(cast["characters"][-1]["can_talk"])

    def test_refusals(self):
        cases = {
            "duplicate key": lambda d: d["characters"].append(dict(d["characters"][0], tint="#FFFFFF")),
            "bad key": lambda d: d["characters"][0].update(key="Agent One"),
            "unknown field": lambda d: d["characters"][0].update(hat="beanie"),
            "loose name": lambda d: d["characters"][3]["parts"].update(face="Blank"),
            "other outfit": lambda d: member(d, "agent")["poses"]["pose"].append("standing/walking-3"),
            "a rig has no poses": lambda d: member(d, "mira").update(poses={"view": ["front"]}),
            "a rig's unknown view": lambda d: member(d, "mira")["parts"].update(view="back"),
            "a rig's unknown expression": lambda d: member(d, "mira").update(expression="grumpy"),
            "twins": lambda d: d["characters"].__setitem__(4, dict(d["characters"][3], key="clerk-2", seed=99)),
            "sway": lambda d: d["characters"][2].update(sway=9),
            "voice": lambda d: d["characters"][0].update(voice={"voice_id": "x"}),
            "name": lambda d: d["characters"][0].update(name=""),
        }
        for name, mutate in cases.items():
            with self.subTest(name):
                with self.assertRaises(ch.CastError):
                    ch.load_cast(answer(mutate))
        with self.assertRaises(ch.CastError):
            ch.load_cast({"characters": "nope"})
        # the Hub's rig editor fields (2026-11-24: rejected, so a sample lost its whole cast) are accepted
        ok = ch.load_cast(answer(lambda d: d["characters"][0].update(open_edit=None, rig_version=2)))
        self.assertEqual(len(ok["characters"]), len(ch.load_cast(answer())["characters"]))

    def test_messages(self):
        with self.assertRaises(ch.CastError) as cm:
            ch.load_cast(answer(lambda d: d["characters"][3]["parts"].update(face="Blank")))
        self.assertIn("'blank'", str(cm.exception))
        # hub batch 6: a member whose library is not there is MISSING (listed with why), the rest of the cast loads
        cast = ch.load_cast(answer(lambda d: d["characters"][0].update(library="no-such-library")))
        gone = cast["missing"][0]
        self.assertEqual(gone["key"], SEED["characters"][0]["key"])
        self.assertIn("no-such-library is not available", gone["why"])
        self.assertIn("has no character yet: build one in Characters", gone["text"])
        self.assertEqual(len(cast["characters"]), len(SEED["characters"]) - 1)
        with self.assertRaises(ch.CastError) as cm:
            ch.load_cast(answer(lambda d: d["characters"].__setitem__(4, dict(d["characters"][3], key="clerk-2", seed=99))))
        self.assertIn("look the same", str(cm.exception))

    def test_fetch(self):
        calls = []

        def fake_hub(tool, args):
            calls.append((tool, args))
            return {"characters": copy.deepcopy(SEED["characters"])}
        cast = ch.fetch(CHANNEL, hub_fn=fake_hub)
        self.assertEqual(calls, [("channel_characters", {"channel_id": CHANNEL})])
        self.assertEqual(cast["channel_id"], CHANNEL)
        self.assertEqual(len(cast["characters"]), 6)
        with self.assertRaises(ch.CastError):
            ch.fetch(CHANNEL, hub_fn=lambda t, a: None)


class PeopleTest(unittest.TestCase):
    def setUp(self):
        self.cast = ch.load_cast(answer())

    def test_cast_by_key_and_name(self):
        rep = ch.check_people(plan([{"name": "Agent Cole", "cast": "agent", "acting": "points"}],
                                   [{"name": "Staff scientist", "acting": "nods"}, {"name": "guard", "acting": "yawns"}]), self.cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual([(p["as"], p.get("key")) for p in rep["people"]], [("cast", "agent"), ("cast", "scientist"), ("cast", "guard")])

    def test_someone_not_in_the_cast(self):
        rep = ch.check_people(plan([{"name": "A passer-by", "acting": "walks past"}]), self.cast)
        self.assertFalse(rep["ok"])
        self.assertIn("guide_cast", rep["problems"][0])
        rep = ch.check_people(plan([{"name": "A passer-by", "appearance": "silhouette"}],
                                   [{"name": "The caller", "appearance": "off_screen"}]), self.cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual([p["as"] for p in rep["people"]], ["silhouette", "off_screen"])

    def test_from_behind_needs_a_back_view(self):
        rep = ch.check_people(plan([{"name": "Driver", "appearance": "from_behind"}]), self.cast)
        self.assertFalse(rep["ok"])
        self.assertIn("no installed library has back views", rep["problems"][0])

    def test_unknown_cast_key(self):
        rep = ch.check_people(plan([{"name": "X", "cast": "janitor"}]), self.cast)
        self.assertFalse(rep["ok"])
        self.assertIn("janitor", rep["problems"][0])

    def test_a_repeated_role_is_proposed(self):
        rep = ch.check_people(plan([{"name": "Night janitor", "appearance": "silhouette"}],
                                   [{"name": "Night Janitor", "appearance": "silhouette"}],
                                   [{"name": "A courier", "appearance": "off_screen"}]), self.cast)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["proposals"], [{"role": "Night janitor", "scenes": ["S1", "S2"]}])

    def test_no_scenes(self):
        with self.assertRaises(ch.CastError):
            ch.check_people({"schema": "ytch.plan/1"}, self.cast)


class ProposeTest(unittest.TestCase):
    def test_a_new_look_every_time_the_same(self):
        cast = ch.load_cast(answer())
        a = ch.propose("night janitor", cast)
        self.assertEqual(a, ch.propose("night janitor", cast), "the same role gets the same proposal")
        self.assertEqual(a["key"], "night-janitor")
        self.assertEqual(a["library"], "open-peeps")
        # it joins the cast without a twin, and it can blink and talk
        joined = answer(lambda d: d["characters"].append(dict(a, name=a["name"])))
        full = ch.load_cast(joined)
        self.assertTrue(full["characters"][-1]["can_blink"] and full["characters"][-1]["can_talk"])
        m = rl.load_manifest("open-peeps")
        for pid in a["poses"]["pose"]:
            self.assertEqual(m["parts"]["pose"][pid]["outfit"], m["parts"]["pose"][a["parts"]["pose"]]["outfit"])
        hu = ch.propose("night janitor", cast, library="humaaans")
        self.assertEqual(hu["library"], "humaaans")
        self.assertNotEqual(ch.propose("courier", cast), a)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "cast.json")
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(answer(), fh)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ch.main(["check", f]), 0)
            self.assertIn("6 characters", out.getvalue())
            p = os.path.join(tmp, "plan.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(plan([{"name": "Bystander", "acting": "stares"}]), fh)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ch.main(["people", p, "--cast", f]), 1)
            o = os.path.join(tmp, "proposal.json")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(ch.main(["propose", "night janitor", "--cast", f, "--channel", CHANNEL, "--out", o]), 0)
            with open(o, encoding="utf-8") as fh:
                body = json.load(fh)
            self.assertEqual(body["channel_id"], CHANNEL)
            self.assertIn("more than one scene", body["reason"])
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(ch.main(["check", os.path.join(tmp, "missing.json")]), 2)


class MotionTest(unittest.TestCase):
    """scenes[].characters[].motion (contract 26) in tools/characters.py people."""

    def setUp(self):
        def add(d):
            d["characters"].append({"key": "bot", "name": "Bolt", "role": "robot helper", "library": "kenney-toon",
                                    "parts": {"character": "robot"}, "tint": "#7FB2E5"})
            d["characters"].append({"key": "bot-2", "name": "Bolt Two", "library": "kenney-toon", "parts": {"character": "robot"}})
        self.cast = ch.load_cast(answer(add))

    def _scene(self, *people, start=0, end=12):
        return {"schema": "ytch.plan/1", "scenes": [{"id": "S1", "start_s": start, "end_s": end, "characters": list(people)}]}

    def test_the_cast_says_how_each_member_moves(self):
        by = {c["key"]: c for c in self.cast["characters"]}
        self.assertEqual((by["bot"]["kind"], by["bot"]["talk_mode"]), ("frames", "pose"))
        self.assertIn("wave", by["bot"]["actions"])
        self.assertEqual((by["agent"]["kind"], by["agent"]["talk_mode"]), ("parts", "mouth"))
        self.assertEqual(by["agent"]["actions"], ["cross_arms", "dance", "jump", "point", "rest"])
        self.assertEqual(by["bot"]["credit"], "Characters: Toon Characters by Kenney (kenney.nl), CC0")
        self.assertEqual((by["mira"]["kind"], by["mira"]["talk_mode"]), ("rig", "mouth"))
        self.assertEqual(len(self.cast["credits"]), 3)

    def test_a_good_motion(self):
        rep = ch.check_people(self._scene(
            {"name": "Bolt", "acting": "walks in, waves, runs off", "cast": "bot", "motion": [
                {"at_s": 0.5, "do": "enter", "from": "left", "x": 0.35}, {"at_s": 3, "do": "action", "action": "wave", "for_s": 1.5},
                {"at_s": 5, "do": "face", "dir": "left"}, {"at_s": 9, "do": "exit", "to": "left", "gait": "run"}]},
            {"name": "Agent", "acting": "walks in, points", "cast": "agent", "motion": [
                {"at_s": 0, "do": "place", "x": 0.8, "face": "left"}, {"at_s": 1, "do": "walk_to", "x": 0.6},
                {"at_s": 4, "do": "action", "action": "point"}, {"at_s": 6, "do": "run_to", "x": 0.4}]},
            {"name": "Guard", "acting": "crosses", "appearance": "silhouette", "motion": [
                {"at_s": 2, "do": "enter", "from": "right", "x": 0.5}, {"at_s": 4, "do": "action", "action": "jump"},
                {"at_s": 6, "do": "exit", "to": "left"}]}), self.cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual(len(rep["people"][0]["motion"]), 4)
        self.assertNotIn("motion", ch.check_people(self._scene({"name": "Bolt", "cast": "bot"}), self.cast)["people"][0])

    def test_a_rig_character_turns_to_the_front_and_changes_expression(self):
        mira = [{"at_s": 0.3, "do": "enter", "from": "left", "x": 0.42}, {"at_s": 2.4, "do": "face", "dir": "front"},
                {"at_s": 3.3, "do": "action", "action": "open_palm", "for_s": 1.8}, {"at_s": 5.7, "do": "expression", "expression": "suspicious"},
                {"at_s": 6.2, "do": "action", "action": "write", "for_s": 2.8}, {"at_s": 9.3, "do": "expression", "expression": "neutral"},
                {"at_s": 9.5, "do": "exit", "to": "right"}]
        rep = ch.check_people(self._scene({"name": "Mira", "cast": "mira", "motion": mira}), self.cast)
        self.assertTrue(rep["ok"], rep["problems"])
        self.assertEqual(len(rep["people"][0]["motion"]), 7)
        # a parts or frames character cannot face the camera; an expression must be the member's own
        rep = ch.check_people(self._scene(
            {"name": "Agent", "cast": "agent", "motion": [{"at_s": 1, "do": "face", "dir": "front"},
                                                         {"at_s": 2, "do": "expression", "expression": "suspicious"}]},
            {"name": "Mira", "cast": "mira", "motion": [{"at_s": 1, "do": "expression", "expression": "grumpy"},
                                                       {"at_s": 2, "do": "face", "dir": "up"}]},
            {"name": "Bolt", "cast": "bot", "motion": [{"at_s": 1, "do": "expression", "expression": "smile"}]},
            {"name": "Guard", "appearance": "silhouette", "motion": [{"at_s": 1, "do": "face", "dir": "front"}]}), self.cast)
        self.assertFalse(rep["ok"])
        probs = "\n".join(rep["problems"])
        self.assertIn("only a rig character", probs)
        self.assertIn("'grumpy' is not one of its own (neutral, suspicious, shocked, tired, determined, smile)", probs)
        self.assertIn("dir must be left or right (or front)", probs)
        self.assertIn("'smile' is not one of its own (it has none)", probs)
        self.assertEqual(sum("only a rig character" in p for p in rep["problems"]), 2)       # the agent and the silhouette
        self.assertNotIn("Agent: motion[1]", probs, "Open Peeps faces have the expression 'suspicious'")

    def test_actions_only_from_the_member(self):
        rep = ch.check_people(self._scene(
            {"name": "Agent", "cast": "agent", "motion": [{"at_s": 1, "do": "action", "action": "wave"}]},
            {"name": "Bolt", "cast": "bot", "motion": [{"at_s": 1, "do": "action", "action": "sit"}]},
            {"name": "Guard", "appearance": "silhouette", "motion": [{"at_s": 1, "do": "action", "action": "wave"}]}), self.cast)
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["problems"]), 3)
        self.assertIn("cannot 'wave' (it can: cross_arms, dance, jump, point, rest)", rep["problems"][0])
        self.assertIn("cannot 'sit'", rep["problems"][1])
        self.assertIn("(it can: jump)", rep["problems"][2])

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
                rep = ch.check_people(self._scene({"name": "Bolt", "cast": "bot", "motion": [mv]}), self.cast)
                self.assertFalse(rep["ok"])
                self.assertIn(want, " | ".join(rep["problems"]))
        rep = ch.check_people(self._scene({"name": "Bolt", "cast": "bot", "motion": "walk in"}), self.cast)
        self.assertIn("motion must be a list", rep["problems"][0])

    def test_order_on_and_off_the_stage(self):
        def probs(*moves):
            return ch.check_people(self._scene({"name": "Bolt", "cast": "bot", "motion": list(moves)}), self.cast)["problems"]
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

    def test_an_old_cast_file_checks_the_form_only(self):
        # characters.json from before contract 26 has no actions: the form is checked, the action later by the rig
        old = copy.deepcopy(self.cast)
        for c in old["characters"]:
            c.pop("actions")
        rep = ch.check_people(self._scene({"name": "Agent", "cast": "agent", "motion": [{"at_s": 1, "do": "action", "action": "wave"}]}), old)
        self.assertTrue(rep["ok"], rep["problems"])

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            castf = os.path.join(tmp, "characters.json")
            with open(castf, "w", encoding="utf-8") as fh:
                json.dump(self.cast, fh)
            planf = os.path.join(tmp, "plan.json")
            with open(planf, "w", encoding="utf-8") as fh:
                json.dump(self._scene({"name": "Bolt", "cast": "bot", "motion": [{"at_s": 1, "do": "action", "action": "moonwalk"}]}), fh)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ch.main(["people", planf, "--cast", castf]), 1)
            self.assertIn("cannot 'moonwalk'", out.getvalue())


if __name__ == "__main__":
    unittest.main()
