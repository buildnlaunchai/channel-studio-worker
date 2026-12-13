import unittest
from tools import perf_checkup as pc

GET = {"job": {"id": "j1", "kind": "checkup"},
       "guide": {"sections": [{"kind": "rules", "data": {"items": [{"id": "r1", "text": "Open with history.", "scope": "every_video"}]}}]},
       "ideas": ["Old idea"],
       "episodes": [{"episode_id": "e1", "youtube_url": "https://www.youtube.com/watch?v=abc"}],
       "channels": [{"link_id": "l1", "title": "T", "channel": {"subscribers": 4, "last28": {"views": 100, "estimatedMinutesWatched": 120, "averageViewDuration": 31}},
                     "videos": [{"id": "abc", "title": "Long", "short": False, "duration_s": 600, "views": 124, "avd_s": 40,
                                 "retention": [[i / 100, 1 - (0.5 if i >= 8 else i * 0.01)] for i in range(100)]},
                                {"id": "s1", "title": "Short", "short": True, "duration_s": 48, "views": 1225}]}]}

GOOD = {"report": {"summary": "Shorts carry the channel; long videos lose people early.", "verdict": "growing",
                   "verdict_note": "Shorts up", "working": ["x"], "hurting": ["y"],
                   "advice": [{"title": "Open with the mystery", "text": "Ask first.", "for": "video"}]},
        "suggestions": [
            {"kind": "instruction", "text": "Ask the question first.", "why": "45% leave by 0:40", "fit": "replaces",
             "old_text": "Open with history.", "ops": [{"op": "update_item", "section": "rules", "id": "r1", "patch": {"text": "Ask the question first."}}]},
            {"kind": "lesson", "text": "Answer before history.", "why": "drop at 0:48", "fit": "fits",
             "video": {"video_id": "abc", "from_s": 48, "to_s": 78, "left_pct": 50},
             "ops": [{"op": "add_item", "section": "learned", "item": {"text": "Answer before history.", "scope": "every_video"}}]},
            {"kind": "idea", "text": "Tigers", "why": "best topic", "idea": {"title": "New idea", "hook": "An empty boat."}}]}


class PerfCheckupTest(unittest.TestCase):
    def test_facts_finds_the_drop_and_the_episode(self):
        f = pc.facts(GET)
        long = f["channels"][0]["videos"][0]
        self.assertEqual(long["episode_id"], "e1")
        self.assertTrue(long["drops"])
        self.assertLessEqual(abs(long["drops"][0]["from_s"] - 48), 30)
        self.assertEqual(f["channels"][0]["shorts"]["avg_views"], 1225)

    def test_good_run_passes(self):
        self.assertEqual(pc.check(GOOD, GET), [])

    def test_mistakes_are_named(self):
        bad = {"report": {"summary": "short"}, "suggestions": [
            {"kind": "instruction", "text": "A", "fit": "replaces", "ops": [{"op": "update_item", "section": "rules", "id": "nope"}]},
            {"kind": "idea", "text": "x", "why": "y", "idea": {"title": "Old idea", "hook": "h"}}]}
        errs = " | ".join(pc.check(bad, GET))
        for want in ("report.summary", "text 2-1000", "does not have (nope)", "old_text", "already one of"):
            self.assertIn(want, errs)

    def test_ask_makes_instructions_only(self):
        get = dict(GET, job={"id": "j", "kind": "ask"})
        errs = pc.check({"report": None, "suggestions": [GOOD["suggestions"][2]]}, get)
        self.assertTrue(any("instructions only" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
