"""Ideas from the Studio Guide (ERP yt_channel_hub_v43.sql): tools/ideas.py and the daily idea task.

Four kinds of channel: DNA only, Guide only (Department of Impossible Things), both, neither.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import ideas  # noqa: E402


def ctx(source=None, dna=None, guide=None, cast=(), ready=(), past=(), brief=None):
    label = {"both": f"Ideas from Studio Guide v{guide} + Channel DNA v{dna}", "guide": f"Ideas from Studio Guide v{guide}",
             "dna": f"Ideas from Channel DNA v{dna}"}.get(source)
    return {"channel": {"id": "c1", "name": "Test"},
            "source": {"source": source, "dna_version": dna, "guide_version": guide, "label": label},
            "brief": brief or {}, "conflicts": [], "rules": [], "lessons": [], "banned_topics": [],
            "cast": list(cast), "ready_characters": list(ready), "past_titles": list(past)}


DIT_CAST = [
    {"key": "mira", "name": "Mira Hale", "role": "clerk", "approved_rig": True, "on_screen": True, "character_status": "active"},
    {"key": "director", "name": "The Director", "role": "boss", "approved_rig": False, "on_screen": True, "character_status": "draft"},
    {"key": "narrator", "name": "Narrator", "role": "narrator", "approved_rig": False, "on_screen": False, "character_status": None},
]
DIT = ctx("guide", guide=20, cast=DIT_CAST, ready=["mira"], past=["The Licence for Rain Indoors"],
          brief={"premise": "A government office that licenses impossible things."})


def rows(*specs):
    return {"channel_id": "c1", "rows": [dict({"title": t}, **kw) for t, kw in specs]}


class IdeaSource(unittest.TestCase):
    def test_dna_only(self):
        c = ctx("dna", dna=3)
        self.assertEqual(ideas.source_line(c), "dna v3")
        fixed, probs = ideas.check(rows(*[(f"Budget idea {i}", {}) for i in range(5)]), c)
        self.assertEqual(probs, [])
        self.assertTrue(all(r["dna_version"] == 3 and r["guide_version"] is None and r["characters"] == []
                            and r["needs_new_character"] is False for r in fixed["rows"]))

    def test_guide_only_dit(self):
        self.assertEqual(ideas.source_line(DIT), "guide v20")
        fixed, probs = ideas.check(rows(
            ("Mira Licenses a Haunted Stapler", {"characters": ["MIRA", "narrator"]}),
            ("A Permit for Tuesday Twice", {"characters": ["mira"]}),
            ("The Form That Fills Itself", {"characters": ["mira"]}),
            ("Lost Property: One Shadow", {"characters": ["mira", "narrator"]}),
            ("The Director Signs Off", {"characters": ["mira", "director"]}),
        ), DIT)
        self.assertEqual(probs, [])
        by = {r["title"]: r for r in fixed["rows"]}
        self.assertEqual(by["Mira Licenses a Haunted Stapler"]["characters"], ["mira", "narrator"])
        self.assertFalse(by["Mira Licenses a Haunted Stapler"]["needs_new_character"], "a voice-only narrator is ready")
        self.assertTrue(by["The Director Signs Off"]["needs_new_character"], "a draft is not an approved rig")
        self.assertEqual(by["The Director Signs Off"]["new_character"], "director")
        self.assertTrue(all(r["guide_version"] == 20 and r["dna_version"] is None for r in fixed["rows"]))

    def test_both(self):
        c = ctx("both", dna=2, guide=4, cast=DIT_CAST, ready=["mira"])
        self.assertEqual(ideas.source_line(c), "both: guide v4 + dna v2")
        fixed, probs = ideas.check(rows(("One", {"characters": ["mira"]})), c)
        self.assertEqual(probs, [])
        self.assertEqual((fixed["rows"][0]["dna_version"], fixed["rows"][0]["guide_version"]), (2, 4))

    def test_neither_is_skipped(self):
        c = ctx(None)
        self.assertEqual(ideas.source_line(c), "none")
        _, probs = ideas.check(rows(("Anything", {})), c)
        self.assertTrue(probs and "skip it" in probs[0])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "ctx.json"
            p.write_text(json.dumps(c))
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "ideas.py"), "source", str(p)], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout.strip()), (2, "none"))


class ReadyCast(unittest.TestCase):
    def test_prefers_ready_characters(self):
        _, probs = ideas.check(rows(*[(f"Director story {i}", {"characters": ["director"]}) for i in range(5)]), DIT)
        self.assertTrue(any("only 0 of 5 ideas use only ready characters" in p for p in probs), probs)
        _, probs = ideas.check(rows(*[(f"Mira {i}", {"characters": ["mira"]}) for i in range(4)],
                                    ("A Dragon Applies for Parking", {"characters": ["mira"], "new_character": "a polite dragon"})), DIT)
        self.assertEqual(probs, [], "4 of 5 on the ready cast is enough")

    def test_unknown_cast_key_needs_a_name(self):
        _, probs = ideas.check(rows(("Ghost", {"characters": ["ghost"]})), DIT)
        self.assertTrue(any("not in the cast" in p for p in probs), probs)
        fixed, probs = ideas.check(rows(("Ghost", {"characters": ["mira", "ghost"], "new_character": "a filing ghost"}),
                                        *[(f"Mira {i}", {"characters": ["mira"]}) for i in range(4)]), DIT)
        self.assertEqual(probs, [])
        self.assertTrue(fixed["rows"][0]["needs_new_character"])

    def test_no_repeats(self):
        _, probs = ideas.check(rows(("the licence for rain  indoors", {"characters": ["mira"]})), DIT)
        self.assertTrue(any("repeats a past video" in p for p in probs), probs)
        _, probs = ideas.check(rows(("Same", {}), ("same", {})), ctx("dna", dna=1))
        self.assertTrue(any("twice" in p for p in probs), probs)

    def test_brief_names_the_source_and_who_is_ready(self):
        t = ideas.brief_text(DIT)
        self.assertIn("Ideas from Studio Guide v20", t)
        self.assertIn("`mira` Mira Hale", t)
        self.assertIn("[ready]", t)
        self.assertIn("needs a character (draft)", t)
        self.assertIn("The Licence for Rain Indoors", t)


class TaskAndHub(unittest.TestCase):
    def test_task_uses_idea_context_and_skips_only_neither(self):
        t = (ROOT / "tasks" / "daily-trends-and-ideas.md").read_text()
        self.assertIn("bin/hub idea_context", t)
        self.assertIn("tools/ideas.py check", t)
        self.assertNotIn("If the channel has no `current_dna`, skip it", t)
        self.assertIn("neither", t)

    def test_bin_hub_idea_context_is_a_read(self):
        src = (ROOT / "bin" / "hub").read_text()
        self.assertIn('"idea_context":', src)
        writes = src[src.index("WRITE_TOOLS = {"):src.index("}", src.index("WRITE_TOOLS = {"))]
        self.assertNotIn('"idea_context"', writes)
        self.assertIn('"save_ideas"', writes)


if __name__ == "__main__":
    unittest.main()
