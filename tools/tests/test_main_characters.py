"""Hub batch 2 (contract 30): smart main characters — tools/main_characters.py and the draft's new fields.

MAIN / SIDE tagging; the fuzzy library match (landlord/landlady, "Grave's father"/"Mr. Grave senior") and its
reason; reuse before building and never twice in one script; OpenAI only for MAIN and only when available; the
fallback to Freestyle with its reason (no key, Claude only, the cap, an error, a rate limit, no credit); the cost
and spend on the draft. No network: bin/hub is never called."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402
import character_build as cb  # noqa: E402
import main_characters as mc  # noqa: E402

LIB = {"characters": [
    {"id": "c-okafor", "name": "Mrs. Okafor", "role": "landlord", "aliases": ["building owner"], "look": "tall, grey cardigan, reading glasses",
     "status": "draft", "key_here": None, "channels": [{"channel": "B", "key": "landlord"}]},
    {"id": "c-grave", "name": "Mr. Grave senior", "role": "retired baker", "aliases": [], "look": "white mustache, flour on his apron",
     "status": "approved", "key_here": "mr-grave", "channels": []},
    {"id": "c-rico", "name": "Rico", "role": "delivery kid", "aliases": [], "look": "yellow helmet, red jacket", "status": "approved",
     "key_here": None, "channels": []},
]}
AVAILABLE = {"available": True, "code": "available", "reason": "OpenAI is available", "estimate_usd": 0.38}
NO_KEY = {"available": False, "code": "no_key", "reason": "this Hub has no OpenAI key (secret OPENAI_API_KEY)"}
CAP = {"available": False, "code": "cap_reached", "reason": "the monthly OpenAI cap is reached (9.80 of 10.00 USD spent this month)"}
CLAUDE = {"available": False, "code": "claude_only", "reason": "the channel's Main characters setting is Claude only"}


def plan(*people_by_scene):
    return {"scenes": [{"id": f"S{i + 1}", "characters": ps} for i, ps in enumerate(people_by_scene)]}


class Tagging(unittest.TestCase):
    def test_main_when_named_speaking_or_in_two_scenes_else_side(self):
        self.assertEqual(mc.importance({"name": "Gerald Grave", "role": "Grave's father", "scenes": ["S1"]})[0], "main")
        self.assertEqual(mc.importance({"name": "the grocer", "role": "grocer", "scenes": ["S1"], "speaks": True})[0], "main")
        self.assertEqual(mc.importance({"name": "a nurse", "role": "nurse", "scenes": ["S1", "S4"]})[0], "main")
        imp, why = mc.importance({"name": "the grocer", "role": "grocer", "scenes": ["S2"]})
        self.assertEqual((imp, why), ("side", "unnamed, silent, in one scene"))
        self.assertEqual(mc.importance({"name": "Gerald", "role": "x", "scenes": [], "importance": "side"}), ("side", "the plan says side"))
        # speaking, read from the script's speaker tags
        self.assertEqual(mc.importance({"name": "the grocer", "role": "grocer", "scenes": ["S2"]}, speakers=["GROCER"])[0], "main")

    def test_proper_names(self):
        for n, r, want in [("Gerald Grave", "Grave's father", True), ("Mrs. Okafor", "landlord", True), ("Nonna Vee", "grandmother", True),
                           ("the grocer", "grocer", False), ("Landlady", "landlady", False), ("A cop", "police officer", False), ("", "x", False)]:
            self.assertEqual(mc.proper_name(n, r), want, n)

    def test_people_carries_the_plan_tags_and_a_crowd_stays_a_silhouette(self):
        cast = {"characters": [], "credits": []}
        rep = ch.check_people(plan(
            [{"name": "Mrs. Okafor", "acting": "knocks", "appearance": "new", "role": "landlady", "importance": "main", "aliases": ["landlord"]},
             {"name": "Passers-by", "acting": "walk past", "appearance": "silhouette", "role": "crowd", "art_choice": "shadows only, at night"}],
            [{"name": "Mrs. Okafor", "acting": "shouts", "appearance": "new", "role": "landlady", "speaks": True}]), cast)
        self.assertEqual(len(rep["designs_needed"]), 1)
        d = rep["designs_needed"][0]
        self.assertEqual((d["role"], d["importance"], d["aliases"], d["scenes"], d.get("speaks")), ("landlady", "main", ["landlord"], ["S1", "S2"], True))
        self.assertTrue(any(p["as"] == "silhouette" for p in rep["people"]), "the crowd stays a silhouette")


class LibraryMatch(unittest.TestCase):
    def test_landlady_finds_the_landlord_with_a_reason(self):
        m = mc.match({"name": "the landlady", "role": "landlady", "look": "grey cardigan"}, LIB["characters"])
        self.assertEqual(m["character"]["id"], "c-okafor")
        self.assertIn('role "landlady"', m["reason"])
        self.assertIn("landlord", m["reason"])

    def test_graves_father_finds_mr_grave_senior(self):
        m = mc.match({"name": "Grave's father", "role": "Grave's father"}, LIB["characters"])
        self.assertEqual(m["character"]["id"], "c-grave")
        self.assertIn('"Mr. Grave senior"', m["reason"])

    def test_an_alias_and_the_look(self):
        m = mc.match({"name": "the owner", "role": "building owner", "look": "tall woman in a grey cardigan and reading glasses"}, LIB["characters"])
        self.assertEqual(m["character"]["id"], "c-okafor")
        self.assertIn("look matches", m["reason"])

    def test_no_match(self):
        self.assertIsNone(mc.match({"name": "the grocer", "role": "grocer"}, LIB["characters"]))
        self.assertIsNone(mc.match({"name": "Dr. Lee", "role": "surgeon"}, LIB["characters"]))

    def test_two_named_people_are_not_one_for_a_near_role(self):
        lib = [{"id": "x", "name": "Gerald Grave", "role": "baker", "status": "approved", "key_here": None}]
        self.assertIsNone(mc.match({"name": "Tom Field", "role": "pastry cook"}, lib))


class Decide(unittest.TestCase):
    def test_reuse_openai_freestyle(self):
        designs = [{"role": "landlady", "name": "the landlady", "scenes": ["S1", "S3"]},                   # main, library has it
                   {"role": "grandmother", "name": "Nonna Vee", "scenes": ["S2"]},                         # main (named), no match
                   {"role": "grocer", "name": "the grocer", "scenes": ["S4"]}]                             # side
        rep = mc.decide(designs, LIB, AVAILABLE)
        a = {d["role"]: d for d in rep["decisions"]}
        self.assertEqual((a["landlady"]["action"], a["landlady"]["character_id"]), ("reuse", "c-okafor"))
        self.assertEqual((a["grandmother"]["action"], a["grandmother"]["estimate_usd"]), ("openai", 0.38))
        self.assertEqual(a["grocer"]["action"], "freestyle")
        self.assertNotIn("without_openai", a["grocer"], "a side character never uses OpenAI, so there is no fallback to explain")
        self.assertTrue(any("reuse \"Mrs. Okafor\"" in ln and "landlady" in ln for ln in rep["log"]), rep["log"])
        self.assertTrue(any(ln.startswith("the grocer (grocer): SIDE") for ln in rep["log"]), rep["log"])

    def test_already_in_this_channel_uses_its_key(self):
        rep = mc.decide([{"role": "baker's father", "name": "Mr. Grave senior", "scenes": ["S1"]}], LIB, AVAILABLE)
        d = rep["decisions"][0]
        self.assertEqual((d["action"], d["key"]), ("reuse", "mr-grave"))
        self.assertIn("already here as mr-grave", rep["log"][0])

    def test_never_built_twice_in_one_script(self):
        designs = [{"role": "landlord", "name": "the landlord", "scenes": ["S1"]}, {"role": "landlady", "name": "the landlady", "scenes": ["S5"]},
                   {"role": "surgeon", "name": "Dr. Lee", "scenes": ["S2"]}, {"role": "Surgeon", "name": "the surgeon", "scenes": ["S6"]}]
        rep = mc.decide(designs, {"characters": []}, AVAILABLE)
        self.assertEqual(len(rep["decisions"]), 2)
        land = next(d for d in rep["decisions"] if d["role"] == "landlord")
        self.assertEqual((land["scenes"], land["aliases"], land["importance"]), (["S1", "S5"], ["landlady", "the landlady"], "main"))

    def test_fallback_reasons(self):
        for st in (NO_KEY, CAP, CLAUDE):
            d = mc.decide([{"role": "grandmother", "name": "Nonna Vee", "scenes": ["S1"]}], {"characters": []}, st)["decisions"][0]
            self.assertEqual((d["action"], d["without_openai"]), ("freestyle", st["reason"]))
        rep = mc.decide([{"role": "grandmother", "name": "Nonna Vee", "scenes": ["S1"]}], {"characters": []}, None)
        self.assertEqual(rep["decisions"][0]["action"], "freestyle")
        self.assertIn("Built without OpenAI: OpenAI's status is unknown", rep["log"][0])

    def test_an_openai_failure_during_the_build(self):
        err = json.dumps({"error": "OpenAI not used: OpenAI is busy (rate limit). Build the character with Freestyle.", "reason_code": "rate_limit",
                          "reason": "OpenAI is busy (rate limit)", "http_status": 400})
        self.assertEqual(mc.fallback_reason(err), "OpenAI is busy (rate limit)")
        self.assertEqual(mc.fallback_reason("OpenAI not used: the account has no credit left. Build the character with Freestyle."), "the account has no credit left")
        self.assertEqual(mc.fallback_reason("HTTP 429 Too Many Requests"), "OpenAI is busy (rate limit)")
        self.assertEqual(mc.fallback_reason("insufficient_quota"), "the OpenAI account has no credit left")
        self.assertEqual(mc.fallback_reason("network down"), "OpenAI could not make the picture")


class DraftFields(unittest.TestCase):
    """character_build.py draft writes the v37 fields (the build itself is stubbed: no pictures, no upload)."""

    def _draft(self, **kw):
        tmp = tempfile.mkdtemp()
        folder = os.path.join(tmp, "built")
        os.makedirs(folder)
        with open(os.path.join(folder, "build.json"), "w") as fh:
            json.dump({"library": "built-nonna-abc123", "character": "nonna", "look": "round glasses, green shawl"}, fh)
        saved = (cb.from_sheet, cb.from_design, cb.preview, cb.upload_folder)
        cb.from_sheet = lambda *a, **k: (setattr(self, "torso", k.get("torso_path")) or folder)
        cb.preview = lambda *a, **k: None
        cb.upload_folder = lambda *a, **k: {"files_base": "https://pub.example/ytch/characters/draft-x/", "manifest_url": "m", "sheet_url": "s"}
        try:
            return cb.draft("ch-1", "grandmother", "Nonna Vee is in every scene.", sheet_path="sheet.png", name="Nonna Vee", work=tmp, **kw)["body"]
        finally:
            cb.from_sheet, cb.from_design, cb.preview, cb.upload_folder = saved

    def test_openai_main_character(self):
        body = self._draft(torso_path="torso.png", importance="main", aliases=["Nonna", "grandmother"], openai_cost=0.38, spend_ids=["s1", "s2"])
        c = body["character"]
        self.assertEqual(self.torso, "torso.png", "the torso goes to the cutter")
        self.assertEqual((c["importance"], c["aliases"], c["openai"], c["rig"]["source"]), ("main", ["Nonna"], {"cost_usd": 0.38, "spend_ids": ["s1", "s2"]}, "openai"))
        self.assertEqual(c["look"], "round glasses, green shawl")
        self.assertNotIn("built_without_openai", c)

    def test_built_without_openai(self):
        c = self._draft(importance="main", built_without_openai="this Hub has no OpenAI key (secret OPENAI_API_KEY)")["character"]
        self.assertEqual(c["built_without_openai"], "this Hub has no OpenAI key (secret OPENAI_API_KEY)")
        self.assertNotIn("openai", c)


if __name__ == "__main__":
    unittest.main()
