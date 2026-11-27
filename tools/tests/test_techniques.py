"""Tests for tools/techniques.py (the conflict filter) and the plan gate
technique_conflicts in tools/measure.py (standard library only)."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import measure  # noqa: E402
import techniques as tq  # noqa: E402

PLAN = os.path.join(HERE, "fixtures", "lamplighter", "plan.json")

# A lists B; C lists nothing but D lists C (a conflict both ways); E is free.
TECHS = [
    {"id": "A", "name": "Word-pop captions", "conflicts_with": ["B"], "use_count": 4, "last_used_at": "2026-11-10"},
    {"id": "B", "name": "Kinetic number count-up", "conflicts_with": [], "use_count": 1, "last_used_at": "2026-11-01"},
    {"id": "C", "name": "Whip pan between places", "use_count": 0, "last_used_at": None},
    {"id": "D", "name": "Match cut on the lamp", "conflicts_with": ["C"], "use_count": 2},
    {"id": "E", "name": "Ink-bleed reveal", "conflicts_with": [], "use_count": 0},
]


class ConflictFilter(unittest.TestCase):
    def test_a_conflict_goes_both_ways(self):
        m = tq.conflict_map(TECHS)
        self.assertEqual(m["A"], {"B"})
        self.assertEqual(m["B"], {"A"})
        self.assertEqual(m["C"], {"D"})
        self.assertNotIn("E", m)

    def test_conflicting_pairs(self):
        self.assertEqual(tq.conflicts_in(["B", "C", "A", "D", "E"], TECHS), [("A", "B"), ("C", "D")])
        self.assertEqual(tq.conflicts_in(["A", "C", "E"], TECHS), [])

    def test_pick_keeps_the_first_of_each_conflict(self):
        kept, dropped = tq.pick(["B", "A", "D", "C", "E"], TECHS)
        self.assertEqual(kept, ["B", "D", "E"])
        self.assertEqual(dropped, [{"id": "A", "conflicts_with": ["B"]}, {"id": "C", "conflicts_with": ["D"]}])

    def test_pick_respects_what_the_card_already_logged(self):
        kept, dropped = tq.pick(["A", "E"], TECHS, used=["B"])
        self.assertEqual(kept, ["E"])
        self.assertEqual(dropped, [{"id": "A", "conflicts_with": ["B"]}])

    def test_less_used_first(self):
        # C and E were never used: a tie, broken by name ("Ink-bleed…" before "Whip…").
        self.assertEqual([t["id"] for t in tq.rank(TECHS)], ["E", "C", "B", "D", "A"])

    def test_techniques_from_a_get_episode_answer(self):
        self.assertEqual(tq.techniques_of({"card": {}, "techniques": TECHS}), TECHS)
        self.assertEqual(tq.techniques_of(TECHS), TECHS)
        self.assertEqual(tq.techniques_of({"card": {}}), [])


class PlanGate(unittest.TestCase):
    def run_plan(self, scene_techniques):
        with open(PLAN) as f:
            plan = json.load(f)
        for i, ids in scene_techniques.items():
            plan["scenes"][i]["techniques"] = ids
        with tempfile.TemporaryDirectory() as d:
            p, e, out = os.path.join(d, "plan.json"), os.path.join(d, "episode.json"), os.path.join(d, "r.json")
            for path, obj in ((p, plan), (e, {"techniques": TECHS})):
                with open(path, "w") as f:
                    json.dump(obj, f)
            with redirect_stdout(io.StringIO()):
                code = measure.main(["plan", p, "--techniques", e, "--json", out])
            with open(out) as f:
                return code, json.load(f)

    def gate(self, rep):
        return next(g for g in rep["gates"] if g["name"] == "technique_conflicts")

    def test_two_conflicting_techniques_in_one_plan_fail(self):
        code, rep = self.run_plan({2: ["A"], 9: ["B"]})                # different scenes, same video
        self.assertEqual(code, 1)
        self.assertFalse(self.gate(rep)["ok"])
        self.assertIn('"Word-pop captions" conflicts with "Kinetic number count-up"', self.gate(rep)["detail"])

    def test_no_conflict_passes_and_unknown_ids_are_a_check(self):
        code, rep = self.run_plan({2: ["A", "E"], 5: ["C"], 7: ["Z"]})
        self.assertEqual(code, 0, rep["gates"])
        self.assertTrue(self.gate(rep)["ok"])
        self.assertTrue(any("technique Z is not an active technique" in c for c in rep["checks"]))

    def test_without_techniques_there_is_no_gate(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.json")
            with redirect_stdout(io.StringIO()):
                measure.main(["plan", PLAN, "--json", out])
            with open(out) as f:
                rep = json.load(f)
        self.assertFalse(any(g["name"] == "technique_conflicts" for g in rep["gates"]))

    def test_cli_check(self):
        with open(PLAN) as f:
            plan = json.load(f)
        plan["scenes"][0]["techniques"] = ["C", "D"]
        with tempfile.TemporaryDirectory() as d:
            p, e = os.path.join(d, "plan.json"), os.path.join(d, "episode.json")
            with open(p, "w") as f:
                json.dump({"plan": plan}, f)
            with open(e, "w") as f:
                json.dump({"techniques": TECHS}, f)
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = tq.main(["check", p, e])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(buf.getvalue())["conflicts"], [["Whip pan between places", "Match cut on the lamp"]])



class Drafts(unittest.TestCase):
    REF = {"ref": {"id": "r", "claude_decides": True}, "auto_approve": True,
           "channels": [{"id": "ch1", "name": "Debtland", "active": True}, {"id": "ch2", "name": "Old", "active": False}],
           "active_cards": [{"id": "A", "name": "Word-pop captions", "conflicts_with": ["B"]}, {"id": "B", "name": "Count-up"}]}

    def card(self, **kw):
        c = {"name": "Ink-bleed reveal", "channel_ids": ["ch1"], "format": "long",
             "check": {"passed": True, "note": "Fits Debtland's painterly look; no conflicts."}}
        c.update(kw)
        return c

    def test_a_good_card_passes(self):
        self.assertEqual(tq.validate_drafts({"techniques": [self.card(conflicts_with=["A"])]}, self.REF), [])

    def test_every_problem_is_named(self):
        bad = [self.card(name="word-pop CAPTIONS"),                         # an active name
               self.card(name="Ink-bleed reveal", channel_ids=["ch2", "zz"], conflicts_with=["E"]),
               self.card(name="Ink-bleed reveal", channel_id="ch1", check={"passed": "yes"})]
        problems = "\n".join(tq.validate_drafts({"techniques": bad}, self.REF))
        for words in ("an active card is already called that", "inactive", "zz is not a channel",
                      "E, which is not an active card", "the same name as card 2", "not both", "check must be"):
            self.assertIn(words, problems)

    def test_the_persons_scope_stays_when_claude_does_not_decide(self):
        ref = dict(self.REF, ref={"id": "r", "claude_decides": False})
        self.assertTrue(tq.validate_drafts({"techniques": [self.card()]}, ref))
        ok = {k: v for k, v in self.card().items() if k not in ("channel_ids", "format")}
        self.assertEqual(tq.validate_drafts({"techniques": [ok]}, ref), [])


if __name__ == "__main__":
    unittest.main()
