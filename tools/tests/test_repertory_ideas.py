"""ERP v45 (Repertory ideas): the ideas queue's shared rules — classify (role family, age band, gender, skin tone), the
near-duplicate check, the coverage map and its gaps, the ChatGPT prompt (the builder's own, with the style reference
line), the 40 seeds, the routine's check, a video's demand and usage; the planner's rules (the same face never plays two
roles in one video; ties go to the least used in the channel, the plan being made left out); a Repertory build (no
channel) through character_build.job; bin/hub's tools. The Hub's _shared/hubRepertoryIdeas_test.ts checks the same
cases (CASES below)."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import repertory as rp  # noqa: E402
import repertory_ideas as ri  # noqa: E402
import repertory_pack as pack  # noqa: E402

_l = importlib.machinery.SourceFileLoader("hubcli", os.path.join(REPO, "bin", "hub"))
hubcli = importlib.util.module_from_spec(importlib.util.spec_from_loader("hubcli", _l))
_l.exec_module(hubcli)

U = "00000000-0000-4000-8000-0000000000%02d"
# the same cases as the Hub's _shared/hubRepertoryIdeas_test.ts
CASES = {
    "classify": [
        ({"name": "Dr. Fatima", "roles": ["doctor"], "tags": ["woman", "adult", "hijab"], "look": "a 39-year-old woman, medium brown skin"},
         {"family": "health", "age": "adult", "gender": "female", "skin": "brown"}),
        ({"name": "Leo", "roles": ["boy", "student"], "tags": ["boy", "child"], "look": "an 8-year-old boy, fair skin with freckles"},
         {"family": "kids", "age": "child", "gender": "male", "skin": "light"}),
        ({"name": "Walt", "roles": ["farmer"], "tags": [], "look": "a 56-year-old man, weathered tan skin"},
         {"family": "trades", "age": "middle-aged", "gender": "male", "skin": "tan"}),
        ({"name": "Kit", "roles": ["astronaut"], "tags": ["teen"], "look": ""}, {"family": None, "age": "teen", "gender": None, "skin": None}),
        ({"name": "Rose", "roles": ["grandma"], "tags": ["dark skin"], "look": ""}, {"family": "family", "age": "elder", "gender": "female", "skin": "dark"}),
    ],
    "dup": [
        ({"name": "Dana", "roles": ["doctor"]}, {"name": "dana ", "roles": ["chef"]}, True),
        ({"name": "A", "roles": ["doctor"], "tags": ["woman", "adult", "brown skin"]}, {"name": "B", "roles": ["physician"], "tags": ["woman", "adult", "brown skin"]}, True),
        ({"name": "A", "roles": ["doctor"], "tags": ["woman", "adult", "brown skin"]}, {"name": "B", "roles": ["doctor"], "tags": ["woman", "adult", "dark skin"]}, False),
        ({"name": "A", "roles": ["doctor"], "tags": ["woman", "adult"]}, {"name": "B", "roles": ["doctor"], "tags": ["woman", "adult", "hijab"]}, False),
        ({"name": "A", "roles": ["doctor"], "tags": ["woman"]}, {"name": "B", "roles": ["doctor"], "tags": ["man"]}, False),
        ({"name": "A", "roles": ["cop"], "tags": ["man"]}, {"name": "B", "roles": ["police officer"], "tags": ["man", "adult"]}, True),
        ({"name": "A", "roles": ["chef"]}, {"name": "B", "roles": ["doctor"]}, False),
        ({"id": "i2", "name": "Dana in winter", "roles": ["doctor"], "tags": ["woman"], "variant_of_idea": "i1"},
         {"id": "i1", "name": "Dana", "roles": ["doctor"], "tags": ["woman"]}, False),
    ],
}


class Classify(unittest.TestCase):
    def test_cases(self):
        for item, want in CASES["classify"]:
            self.assertEqual(ri.classify(item), want, item["name"])

    def test_fill_tags_adds_gender_age_skin_build(self):
        t = ri.fill_tags({"name": "X", "roles": ["nurse"], "tags": ["glasses"], "look": "a 33-year-old man, stocky, light brown skin"})
        self.assertEqual(t, ["glasses", "man", "adult", "brown skin", "heavy"])
        self.assertEqual(ri.fill_tags({"name": "Y", "roles": ["kid"], "tags": ["girl", "child", "dark skin"], "look": "a small girl, deep brown skin"}),
                         ["girl", "child", "dark skin", "slim"], "nothing twice")


class Duplicates(unittest.TestCase):
    def test_cases(self):
        for a, b, want in CASES["dup"]:
            self.assertEqual(ri.near_duplicate(a, b)[0], want, f"{a} / {b}")
            self.assertEqual(ri.near_duplicate(b, a)[0], want, "both ways")

    def test_duplicates_of_library_and_queue(self):
        lib = [{"id": U % 1, "name": "Dana", "roles": ["doctor"], "tags": ["woman", "adult"]}]
        ideas = [{"id": U % 2, "name": "Ben", "roles": ["doctor"], "tags": ["man", "adult"]},
                 {"id": U % 3, "name": "Old", "roles": ["doctor"], "tags": ["woman", "adult"], "deleted_at": "2026-11-01"}]
        d = ri.duplicates_of({"name": "Zoe", "roles": ["physician"], "tags": ["woman"]}, lib, ideas)
        self.assertEqual([(x["kind"], x["name"]) for x in d], [("library", "Dana")], "a deleted idea never counts")
        self.assertIn("plays doctor", d[0]["why"][0])


class Coverage(unittest.TestCase):
    def test_cells_gaps_and_unplaced(self):
        lib = [{"name": "Dana", "roles": ["doctor"], "tags": ["woman", "adult", "brown skin"]}]
        ideas = [{"name": "Ben", "roles": ["doctor"], "tags": ["man", "adult", "light skin"], "status": "to_make"},
                 {"name": "Old", "roles": ["doctor"], "tags": ["man", "adult", "dark skin"], "status": "skipped"},
                 {"name": "Kit", "roles": ["astronaut"], "tags": ["teen"], "status": "to_make"}]
        cov = ri.coverage(lib, ideas)
        cell = cov["cells"]["health"]["adult"]
        self.assertEqual(cell["female"]["brown"], {"library": ["Dana"], "ideas": []})
        self.assertEqual(cell["male"]["light"], {"library": [], "ideas": ["Ben"]})
        self.assertEqual(cell["male"]["dark"], {"library": [], "ideas": []}, "a skipped idea is a gap again")
        self.assertEqual([u["name"] for u in cov["unplaced"]], ["Kit"])
        self.assertEqual(cov["covered"], 2)
        self.assertEqual(cov["total"], sum(len(a) for a in ri.ALLOWED_AGES.values()) * 8)
        self.assertEqual(len(cov["gaps"]), cov["total"] - 2)
        self.assertNotIn("child", cov["cells"]["health"], "only the ages a family has")
        first = cov["gaps"][:len(ri.FAMILY_IDS)]
        self.assertEqual(len({g["family"] for g in first}), len(ri.FAMILY_IDS), "round-robin: one gap of each family first")
        self.assertEqual(first[-1]["family"], "health", "the fullest family last")

    def test_gap_idea(self):
        gap = {"family": "family", "age": "elder", "gender": "female", "skin": "dark"}
        idea = ri.gap_idea(gap, ["Aisha", "lena"])
        self.assertEqual(idea["name"], "Yuki", "a first name nobody has")
        self.assertEqual(idea["roles"][0], "grandma")
        self.assertEqual(ri.classify(idea), {"family": "family", "age": "elder", "gender": "female", "skin": "dark"}, "it fills its gap")
        self.assertEqual(idea["source"], "coverage")
        self.assertIn("75-year-old woman", idea["look"])

    def test_seeds_cover_without_duplicates(self):
        seeds = ri.seed_ideas()
        cov = ri.coverage([], seeds)
        self.assertEqual(cov["unplaced"], [], "every seed is placed")
        for i, a in enumerate(seeds):
            for b in seeds[i + 1:]:
                self.assertFalse(ri.near_duplicate(a, b)[0], f"{a['name']} / {b['name']}")


class Prompt(unittest.TestCase):
    def test_the_builders_prompt_with_the_look(self):
        idea = {"name": "Dana", "look": "a 39-year-old woman, medium brown skin; wearing a white coat"}
        p = ri.prompt(idea)
        self.assertEqual(p, ps.prompt("Dana", idea["look"], ri.STYLE))
        self.assertIn("Row 9, EXTRAS", p)
        self.assertEqual(ri.STYLE, pack.STYLE, "the pack's style")
        withref = ri.prompt(idea, {"kind": "character", "name": "Mira Hale"})
        self.assertTrue(withref.startswith(p) and "attach the picture of Mira Hale" in withref)
        self.assertEqual(ri.prompt({**idea, "prompt": "My own prompt."}), "My own prompt.", "an idea's own prompt wins")

    def test_seeds_are_the_pack(self):
        seeds = ri.seed_ideas()
        self.assertEqual(len(seeds), 40)
        self.assertEqual([s["name"] for s in sorted(seeds, key=lambda s: s["priority"])[:12]], [c[0] for c in pack.CHARACTERS if c[7]])
        self.assertEqual(len({s["seed_key"] for s in seeds}), 40)
        leo = next(s for s in seeds if s["name"] == "Leo")
        self.assertEqual(ri.prompt(leo), pack.filled_prompt(next(c for c in pack.CHARACTERS if c[0] == "Leo")), "the same prompt as the pack")
        self.assertTrue(all(len(s["tags"]) <= 12 and len(s["description"]) <= 300 for s in seeds))
        self.assertIn("ARRAY['boy', 'child', 'freckles', 'light skin', 'slim']::TEXT[]", ri.seed_sql())


class Check(unittest.TestCase):
    CTX = {"library": [{"id": U % 1, "name": "Dana", "roles": ["doctor"], "tags": ["woman", "adult", "brown skin"]}],
           "ideas": [{"id": U % 2, "name": "Ben", "roles": ["chef"], "tags": ["man", "adult"], "status": "to_make"}]}

    def test_ready_rows_problems_and_skips(self):
        new = {"rows": [
            {"name": "Zoe", "roles": ["physician"], "tags": ["woman", "adult"], "look": "a woman, medium brown skin", "reason": "x",
             "source": "demand", "demand_role": "doctor"},                                     # = Dana
            {"name": "Lars", "roles": ["Lighthouse keeper"], "look": "a 70-year-old man, pale skin; wearing a yellow raincoat",
             "reason": "Needed 3 times.", "source": "demand", "demand_role": "lighthouse keeper"},
            {"name": "Lars two", "roles": ["lighthouse keeper"], "look": "a 71-year-old man, light skin", "reason": "y",
             "source": "demand", "demand_role": "lighthouse keeper"},                          # = Lars (above it)
            {"name": "No look", "roles": ["x"], "reason": "z", "source": "coverage"}]}
        rows, problems, skipped = ri.check(new, self.CTX)
        self.assertEqual([r["name"] for r in rows], ["Lars"])
        self.assertEqual(rows[0]["roles"], ["lighthouse keeper"])
        self.assertEqual(rows[0]["tags"], ["man", "elder", "light skin"])
        self.assertEqual([s["name"] for s in skipped], ["Zoe", "Lars two"])
        self.assertIn("library Dana", skipped[0]["why"])
        self.assertEqual(problems, ["idea 4 (No look): a Look line (age, build, skin, hair; wearing one outfit; accessories)"])
        _r, p2, _s = ri.check({"rows": [{"name": "D", "roles": ["x"], "look": "y", "reason": "z", "source": "demand"}]}, self.CTX)
        self.assertIn("demand_role", p2[0])

    def test_cli(self):
        d = tempfile.mkdtemp()
        try:
            ctx, new, out = (os.path.join(d, n) for n in ("ctx.json", "new.json", "out.json"))
            with open(ctx, "w") as fh:
                json.dump(self.CTX, fh)
            with open(new, "w") as fh:
                json.dump({"rows": [{"name": "Lars", "roles": ["lighthouse keeper"], "look": "a 70-year-old man", "reason": "r",
                                     "source": "coverage"}]}, fh)
            self.assertEqual(ri.main(["check", new, "--context", ctx, "--out", out]), 0)
            with open(out) as fh:
                self.assertEqual(json.load(fh)["rows"][0]["source"], "coverage")
        finally:
            shutil.rmtree(d, ignore_errors=True)


REP = {"supporting_repertory": True, "repertory": [
    {"character_id": U % 1, "name": "Dana", "roles": ["doctor"], "tags": ["woman", "adult"], "uses": [{"ref": "episode:a", "at": "2026-11-01"}] * 3},
    {"character_id": U % 2, "name": "Ben", "roles": ["doctor"], "tags": ["man", "adult"], "uses": [{"ref": "episode:b", "at": "2026-11-20"}]},
    {"character_id": U % 3, "name": "Cy", "roles": ["doctor"], "tags": ["man"], "uses": [{"ref": "episode:c", "at": "2026-11-02"}]},
    {"character_id": U % 4, "name": "Hale", "roles": ["police officer"], "tags": ["woman"], "uses": []},
]}


def plan(*scenes):
    return {"scenes": [{"id": f"S{i + 1}", "characters": people} for i, people in enumerate(scenes)]}


class PlannerRules(unittest.TestCase):
    def test_variety_ties_go_to_the_least_used_then_least_recent(self):
        r = rp.resolve({"role": "doctor", "appearance": "repertory"}, REP)
        self.assertEqual(r["name"], "Cy", "Ben and Cy used once (Dana 3 times): Cy longer ago")
        self.assertEqual(r["tie"], {"of": 3, "uses": 1})
        self.assertEqual(rp.resolve({"role": "doctor", "appearance": "repertory"}, REP, plan_ref="episode:c")["name"], "Cy",
                         "this plan's own use is left out: the same plan gets the same character again")
        self.assertEqual(rp.resolve({"role": "doctor", "appearance": "repertory"}, REP, plan_ref="episode:b")["name"], "Ben")
        self.assertEqual(rp.resolve({"role": "woman doctor", "appearance": "repertory"}, REP)["name"], "Dana", "a better score still wins")

    def test_the_same_face_never_plays_two_roles(self):
        p = plan([{"name": "Dr. Ruiz", "role": "doctor", "appearance": "repertory"}, {"name": "Dr. Kay", "role": "doctor", "appearance": "repertory"}],
                 [{"name": "Dr. Ruiz", "role": "doctor", "appearance": "repertory"}])
        res = rp.who_plays(p, {"characters": []}, REP)
        by = [(x["scene"], x["name"], x.get("played_by")) for x in res["people"]]
        self.assertEqual(by, [("S1", "Dr. Ruiz", "Cy"), ("S1", "Dr. Kay", "Ben"), ("S2", "Dr. Ruiz", "Cy")], "the same person keeps one face")
        crowd = plan([{"name": f"Doctor {i}", "role": "doctor", "appearance": "repertory"} for i in range(4)])
        res = rp.who_plays(crowd, {"characters": []}, REP)
        self.assertEqual([x.get("played_by") for x in res["people"]], ["Cy", "Ben", "Dana", None])
        self.assertEqual(res["needs_new"][0]["same_face"], True)
        self.assertIn("already plays someone else", res["warnings"][0])

    def test_a_pick_claims_its_character_first(self):
        p = plan([{"name": "Dr. A", "role": "doctor", "appearance": "repertory"}],
                 [{"name": "Dr. B", "role": "doctor", "appearance": "repertory", "plays": U % 3}])
        res = rp.who_plays(p, {"characters": []}, REP)
        self.assertEqual([(x["name"], x["played_by"], x["picked"]) for x in res["people"]], [("Dr. A", "Ben", False), ("Dr. B", "Cy", True)])

    def test_deterministic(self):
        p = plan([{"name": "Dr. A", "role": "doctor", "appearance": "repertory"}, {"name": "Officer", "role": "cop", "appearance": "repertory"}])
        a = rp.who_plays(p, {"characters": []}, REP, plan_ref="episode:z")
        shuffled = {**REP, "repertory": list(reversed(REP["repertory"]))}
        self.assertEqual(a, rp.who_plays(p, {"characters": []}, shuffled, plan_ref="episode:z"))


class DemandAndUsage(unittest.TestCase):
    def test_demand_and_usage_of_a_plan(self):
        p = plan([{"name": "the astronaut", "role": "astronaut", "appearance": "repertory"}, {"name": "Dr. A", "role": "doctor", "appearance": "repertory"}],
                 [{"name": "the pilot", "role": "pilot", "appearance": "new"}, {"name": "Rex", "role": "hero", "appearance": "new", "importance": "main"},
                  {"name": "a cop", "role": "police officer", "appearance": "new"}, {"name": "the astronaut", "role": "astronaut", "appearance": "repertory"}])
        who = rp.who_plays(p, {"characters": []}, REP)
        demand, usage = ri.demand_and_usage(who, p, {**REP, "all_roles": [{"character_id": U % 4, "roles": ["police officer"]}] + REP["repertory"]})
        self.assertEqual([d["role"] for d in demand], ["astronaut", "pilot"], "once per role; never a main character; a role someone plays is no demand")
        self.assertEqual(usage, [{"character_id": U % 3, "role": "Dr. A"}])

    def test_record_replaces_this_plans_rows(self):
        calls = []
        who = {"people": [{"as": "repertory", "character_id": U % 2, "name": "the doctor"}], "needs_new": [{"role": "astronaut"}]}
        ri.record(who, None, REP, "ch1", "ep1", hub_fn=lambda t, a: calls.append((t, a)) or {"ok": True})
        self.assertEqual([t for t, _a in calls], ["repertory_demand", "repertory_usage"])
        self.assertEqual(calls[0][1], {"plan_ref": "episode:ep1", "channel_id": "ch1", "episode_id": "ep1", "roles": [{"role": "astronaut", "description": None}]})
        self.assertEqual(calls[1][1]["uses"], [{"character_id": U % 2, "role": "the doctor"}])
        with self.assertRaises(ri.IdeaError):
            ri.record(who, None, REP, "ch1", None, hub_fn=lambda t, a: None)


class RepertoryBuild(unittest.TestCase):
    """A Repertory build has no channel: the job builds it like any upload and uploads with channel_id null."""

    def test_job_with_no_channel(self):
        import test_character_system as tcs
        t = tcs.JobTest("test_upload_job_saves_the_still_preview")
        t.setUp()
        try:
            hub = tcs.FakeHub({"id": tcs.BUILD, "channel_id": None, "repertory": True, "source": "upload", "key": "dr_fatima", "name": "Dr. Fatima",
                               "input": {"sheet_url": "https://pub.example/sheet.png", "idea_id": U % 9},
                               "cast": {"key": "dr_fatima", "name": "Dr. Fatima", "role": "doctor"}, "guide": {"version": None, "style": {}}})
            res = cb.job(tcs.BUILD, work=t.d, hub_fn=hub, log=lambda *_: None)
            self.assertEqual(res["status"], "preview")
            ups = [a for tool, a in hub.calls if tool == "upload_url"]
            self.assertTrue(ups and all(a["channel_id"] is None and a["kind"] == "character" for a in ups))
            self.assertEqual(next(a for tool, a in hub.calls if tool == "character_build_save")["result"]["rig"]["source"], "upload")
        finally:
            t.tearDown()


class HubTools(unittest.TestCase):
    def test_tools_writes_and_the_dash_name(self):
        for tool in ("repertory_ideas", "repertory_ideas_add", "repertory_demand", "repertory_usage"):
            self.assertIn(tool, hubcli.TOOLS)
        for tool in ("repertory_ideas_add", "repertory_demand", "repertory_usage"):
            self.assertIn(tool, hubcli.WRITE_TOOLS, "repeat-safe writes")
        self.assertNotIn("repertory_ideas", hubcli.WRITE_TOOLS)
        with open(os.path.join(REPO, "bin", "hub")) as fh:
            self.assertIn('tool.replace("-", "_")', fh.read(), "bin/hub repertory-ideas works too")


if __name__ == "__main__":
    unittest.main()
