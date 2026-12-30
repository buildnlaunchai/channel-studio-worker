"""20 Dec 2026: a wordless Guide (no narrator, no dialogue) wins over a sample's Voice option.

Four samples of a wordless channel were built, rendered and checked, then failed at the save: the Voice option was
still "Guide cast", so the Hub wanted spoken lines. Now the sample is made with No voice and saved as one."""
import json
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import reference  # noqa: E402
import sample_run  # noqa: E402

GAME06_VOICE = ("No narration and no dialogue, exactly like the reference: the film is wordless from start to end "
                "(Whisper found no speech). Never add a narrator or spoken lines.")


class WordlessText(unittest.TestCase):
    def test_wordless_guides(self):
        for t in (GAME06_VOICE, "Wordless.", "A silent film: mime only.", "No narrator, no dialogue.",
                  "Without narration and without dialogue; grunts only."):
            self.assertTrue(reference.wordless_text(t), t)

    def test_guides_that_speak(self):
        for t in ("A warm narrator, US English.", "No narrator: the two heroes talk in short lines.",
                  "Dialogue only, no narration.", "", None):
            self.assertFalse(reference.wordless_text(t), t)

    def test_reason_from_style_rule_or_note(self):
        self.assertIn("Voice", reference.wordless_reason({"style": {"Voice": GAME06_VOICE}}))
        self.assertIn("rule", reference.wordless_reason({"rules": [{"text": "Wordless videos, never a narrator."}]}))
        self.assertIn("note", reference.wordless_reason({}, "No narrator and no dialogue, just the story."))
        self.assertIsNone(reference.wordless_reason({"style": {"Voice": "A calm narrator."}}, "A fishing trip."))

    def test_a_long_story_about_a_silent_man_keeps_its_voice(self):
        story = "The keeper climbs the tower in the rain and never speaks of it. " * 200
        self.assertIsNone(reference.wordless_reason({}, story))
        self.assertIn("note", reference.wordless_reason({}, story + "No narrator and no dialogue, please."))


class LongStory(unittest.TestCase):
    def test_a_long_story_reaches_claude_whole(self):
        r, _ = runner({"style": {"Voice": "A calm narrator."}}, voice={"mode": "cast"}, idea="Rain on the tower. " * 3000)
        brief = r.start()
        with open(r.path("idea.md"), encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), ("Rain on the tower. " * 3000).strip())
        self.assertLess(len(brief["idea"]), 400)
        self.assertIn("idea.md", brief["story"])

    def test_a_short_idea_is_in_the_brief(self):
        brief = runner({"style": {}}, voice={"mode": "cast"}, idea="A fishing trip")[0].start()
        self.assertEqual(brief["idea"], "A fishing trip")
        self.assertNotIn("story", brief)


def runner(snapshot, voice=None, idea=None):
    root = tempfile.mkdtemp()
    calls = []

    def hub(tool, args):
        calls.append((tool, args))
        if tool == "sample_claim":
            return {"sample": {"claim_id": "c1", "channel_id": "ch1", "guide_version": 5, "idea": idea,
                               "options": {"voice": voice or {"mode": "cast"}, "quality": "draft"}},
                    "snapshot": snapshot}
        if tool == "upload_url":
            return {"signedUrl": "https://r2/put", "key": "ytch/samples/x.mp4", "contentType": "video/mp4"}
        return {}

    def run(cmd, **kw):
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    r = sample_run.Runner("s1", root=root, run=run, hub=hub, log=lambda m: None)
    r.progress = lambda *a, **k: None
    r.sh = lambda cmd, what=None: None
    r._floor = lambda p: None
    r._places = lambda *a: None
    r._people_brief = lambda: ""
    return r, calls


class WordlessSample(unittest.TestCase):
    def test_start_switches_a_wordless_guide_to_no_voice(self):
        r, _ = runner({"style": {"Voice": GAME06_VOICE}})
        out = r.start()
        self.assertEqual(out["voice"], "none")
        self.assertIn("No voice", out["wordless"])
        st = r.state()
        self.assertEqual((st["voice_mode"], st["voice_asked"]), ("none", "cast"))

    def test_a_speaking_guide_keeps_its_voice(self):
        r, _ = runner({"style": {"Voice": "A warm narrator."}})
        out = r.start()
        self.assertEqual(out["voice"], "cast")
        self.assertNotIn("wordless", out)

    def test_the_wordless_step_needs_a_reason(self):
        r, _ = runner({"style": {"Voice": "A warm narrator."}}, idea="narrator nai, story diye")
        r.start()
        with self.assertRaises(sample_run.Exit) as e:
            r.wordless("")
        self.assertEqual(e.exception.code, sample_run.NEEDS)
        out = r.wordless("The person's note: no narrator, the story tells itself.")
        self.assertEqual((out["voice"], out["voice_asked"]), ("none", "cast"))

    def test_save_tells_the_hub_it_is_wordless(self):
        r, calls = runner({"style": {"Voice": GAME06_VOICE}})
        r.start()
        with open(r.path("safety.json"), "w") as fh:
            json.dump({"duration_s": 30, "speech": {"narration": "none", "speech_present": False, "lines": 0, "lines_voiced": 0}}, fh)
        open(r.path("sample.mp4"), "wb").close()
        r._keep_source = lambda st: None
        r.save("Gone Fishing", "A wordless chase.")
        body = [a for t, a in calls if t == "sample_save"][0]
        self.assertEqual((body["qc"]["narration"], body["qc"]["wordless"], body["qc"]["voice_asked"]), ("none", True, "cast"))
        self.assertTrue(body["script"].strip())


if __name__ == "__main__":
    unittest.main()
