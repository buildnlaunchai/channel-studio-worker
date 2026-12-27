"""Tests for tools/reference.py (worker contract 21, reference videos): the Guide
snapshot, who owns each aspect, the multi-speaker script, the per-speaker TTS
order and timing, the safety-only QC gates, the recipe and analysis shapes,
and the sample window. (The routing of the two Studio fire texts:
test_reference_routing.py.)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import reference as ref  # noqa: E402

try:
    import numpy as np  # noqa: F401
    import scipy  # noqa: F401
    import soundfile  # noqa: F401
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

R1, R2 = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
UUID = "0b6f2f8e-3c1a-4d2e-9f7a-5b1c2d3e4f50"
ANALYSIS = {
    "schema": "ytch.reference_analysis/1", "duration_s": 62.5,
    "hook": {"first_cut_s": 0.8, "first_text_s": 0.4, "first_voice_s": 0.2, "hook_end_s": 4.5},
    "shots": {"count": 31, "avg_s": 2.0, "median_s": 1.8, "per_section": [{"start_s": 0, "end_s": 5, "avg_shot_s": 1.1}]},
    "cuts": [0.8, 1.9, 3.1], "motion": {"moves": [{"type": "push_in", "count": 6}]},
    "look": {"palette": ["#1A2B3C", "#F2C14E"]}, "type": {"case": "upper"},
    "text": {"behaviour": "Word by word, on the spoken word."}, "sound": {"music_bed": True, "sfx_per_min": 9},
    "recipe": "Cold open on the answer; 2 s shots; slow push-ins; yellow captions.",
    "bible": {"fields": {k: ("Flat 2D vector shapes with a 5 px dark outline, flat base colour and one soft shade tone; "
                             "deep teal gradient #386C7B to #0C1A26; god rays and three layers of floating particles. " * 2)
                         for k in ("Look", "Animation", "Camera", "On-screen text", "Pacing")},
              "frames": ["https://pub-x.r2.dev/ytch/refs/sheet-1.jpg"]},
}
SNAP = {
    "episode_id": "ep-1", "guide_version": 7, "current_version": 9,
    "basics": {"Format": "Animated explainer", "Length": "8–10 min"},
    "style": {"Subtitles": "yes, yellow, word by word"},
    "cast": [{"key": "narrator", "name": "Narrator", "voice": {"voice_id": "VoiceN1"}},
             {"key": "rosa", "name": "Rosa", "voice": {"voice_id": None, "source": "auto"}}],
    "aspects": {"hook": {"reference_id": R2, "filename": "two.mov", "recipe": "fast", "analysis": ANALYSIS},
                "pacing": {"reference_id": R1, "filename": "one.mp4", "recipe": "calm", "analysis": ANALYSIS},
                "motion": None, "look": {"reference_id": R1, "filename": "one.mp4", "recipe": "calm", "analysis": ANALYSIS},
                "text": None, "sound": {"reference_id": R2, "filename": "two.mov", "recipe": "fast", "analysis": ANALYSIS}},
    "rules": [{"id": "subs", "text": "Yellow subtitles on every video", "scope": "every_video"}],
    "learned": [{"id": "l1", "text": "Shorter hook for this one", "scope": "this_video", "episode_id": "ep-1"}],
    "golden": None, "sample": {"state": "pending", "note": None}, "voiceover": None, "kit": {"channel_name": "Money Lab"},
}
SCRIPT = """# The coffee test

## Cast
- Narrator — warm, dry
- Rosa — 30s, store clerk

L001 NARRATOR: Why does a $5 coffee cost you $1,800 a year? [beat: question]
L002 [rosa] I sell about ninety of them a day.
[show: $1,800]
- L003 Rosa: Most people never do the math. [pause 0.5]
**L004** narrator: Let's do it now.
"""


class Snapshot(unittest.TestCase):
    def test_from_get_episode_and_from_guide_snapshot(self):
        self.assertIs(ref.snapshot_of({"mode": "reference", "guide": SNAP}), SNAP)
        self.assertIs(ref.snapshot_of(SNAP), SNAP)

    def test_a_standard_video_has_none(self):
        with self.assertRaises(ref.NotReference):
            ref.snapshot_of({"mode": "standard", "guide": None})
        with self.assertRaises(ref.NotReference):
            ref.snapshot_of({"card": {}})

    def test_rules_cast_and_subtitles(self):
        self.assertEqual([r["text"] for r in ref.rules_for(SNAP)], ["Yellow subtitles on every video", "Shorter hook for this one"])
        self.assertEqual(ref.cast_of(SNAP)["narrator"]["voice_id"], "VoiceN1")
        self.assertIsNone(ref.cast_of(SNAP)["rosa"]["voice_id"])
        self.assertEqual(ref.voices_to_make(SNAP, ["narrator", "rosa"]), ["rosa"])
        self.assertTrue(ref.subtitles_on(SNAP))

    def test_subtitles_off_and_from_rules(self):
        self.assertFalse(ref.subtitles_on({**SNAP, "style": {"Subtitles": "no"}}))
        self.assertTrue(ref.subtitles_on({"rules": [{"text": "Always burn in captions"}]}))
        self.assertFalse(ref.subtitles_on({"rules": [{"text": "Never use subtitles"}]}))
        self.assertFalse(ref.subtitles_on({}))
        self.assertTrue(ref.subtitles_on({"golden": {"recipe": {"text": {"subtitles": True}}}}))


class Aspects(unittest.TestCase):
    def test_each_aspect_follows_its_reference_or_the_kit(self):
        plan = ref.aspect_plan(SNAP)
        self.assertEqual(set(plan), set(ref.ASPECTS))
        self.assertEqual((plan["hook"]["source"], plan["hook"]["reference_id"]), ("reference", R2))
        self.assertEqual(plan["pacing"]["reference_id"], R1)
        self.assertEqual(plan["motion"], {"source": "kit"})
        self.assertEqual(plan["text"], {"source": "kit"})
        self.assertEqual(plan["hook"]["analysis"]["schema"], "ytch.reference_analysis/1")

    def test_owners_from_a_guide_body(self):
        body = {"sections": [{"kind": "references", "data": {"items": [{"id": R1, "takes": ["pacing", "look"]}, {"id": R2, "takes": ["hook"]}]}}]}
        self.assertEqual(ref.owners_from_body(body), {"pacing": R1, "look": R1, "hook": R2})
        body["sections"][0]["data"]["items"][1]["takes"].append("look")
        with self.assertRaises(ValueError):
            ref.owners_from_body(body)


class Script(unittest.TestCase):
    def test_speaker_tags_from_the_cast(self):
        lines = ref.parse_script(SCRIPT, ref.cast_of(SNAP))
        self.assertEqual([(x["id"], x["speaker"]) for x in lines],
                         [("L001", "narrator"), ("L002", "rosa"), ("L003", "rosa"), ("L004", "narrator")])
        self.assertEqual(lines[0]["text"], "Why does a $5 coffee cost you $1,800 a year?")
        self.assertEqual(lines[2]["text"], "Most people never do the math.")
        self.assertEqual(ref.speakers_of(lines), ["narrator", "rosa"])

    def test_problems_are_all_named(self):
        bad = "L001 NARRATOR: Hi.\nL002 BEN: Who am I?\nL003 no colon here\nL001 Rosa: Again.\n"
        with self.assertRaises(ref.ScriptError) as cm:
            ref.parse_script(bad, ref.cast_of(SNAP))
        p = " | ".join(cm.exception.problems)
        self.assertIn('L002: "BEN" is not in the Guide\'s cast', p)
        self.assertIn("line 3: no speaker tag", p)
        self.assertIn("L001: the same line id twice", p)
        with self.assertRaises(ref.ScriptError):
            ref.parse_script("# just a title\n", ref.cast_of(SNAP))


class ScenePlan(unittest.TestCase):
    LINES = [{"id": f"L{i:03d}", "speaker": "rosa", "text": "x"} for i in range(1, 7)]
    GOOD = [{"lines": "L001–L003", "shows": "Rosa at the till; a $4.99 tag swings in", "camera": "slow push-in", "on_screen": "$4.99"},
            {"lines": "L004-L006", "shows": "A receipt unrolls into a chart", "camera": None}]

    def test_a_good_plan(self):
        self.assertEqual(ref.validate_scenes(self.GOOD, self.LINES), [])
        self.assertEqual(ref.validate_scenes({"scenes": self.GOOD}), [])
        self.assertEqual(ref.scene_ranges("L001–L004, L006"), [(1, 4), (6, 6)])

    def test_the_shape(self):
        self.assertEqual(ref.validate_scenes([]), ["scenes: a list of 1–60 scenes"])
        self.assertEqual(ref.validate_scenes([self.GOOD[0]] * 61), ["scenes: a list of 1–60 scenes"])
        p = ref.validate_scenes([{"lines": "", "shows": "x" * 601, "camera": 5}, {"lines": "the end", "shows": "y"}])
        self.assertEqual(len(p), 4, p)
        self.assertTrue(p[0].startswith("scenes[0].lines"))
        self.assertTrue(p[1].startswith("scenes[0].shows"))
        self.assertTrue(p[2].startswith("scenes[0].camera"))
        self.assertIn("names no script line", p[3])

    def test_against_the_script(self):
        p = ref.validate_scenes([{"lines": "L001–L003", "shows": "a"}, {"lines": "L003, L009", "shows": "b"}], self.LINES)
        self.assertEqual(p, ["scenes[1].lines: L009 is not a line of the script",
                             "scenes[1]: starts at L003, before the scene before it ends (keep script order, no overlap)",
                             "spoken lines in no scene: L004, L005, L006"])


class Voices(unittest.TestCase):
    def test_jobs_in_script_order_with_each_speakers_voice(self):
        cast = ref.cast_of({**SNAP, "cast": [{"key": "narrator", "name": "Narrator", "voice": {"voice_id": "VoiceN1"}},
                                             {"key": "rosa", "name": "Rosa", "voice": {"voice_id": "VoiceR2"}}]})
        jobs = ref.tts_jobs(ref.parse_script(SCRIPT, cast), cast)
        self.assertEqual([(j["n"], j["line_id"], j["voice_id"]) for j in jobs],
                         [(1, "L001", "VoiceN1"), (2, "L002", "VoiceR2"), (3, "L003", "VoiceR2"), (4, "L004", "VoiceN1")])
        self.assertIsNone(jobs[0]["previous_text"])
        self.assertEqual(jobs[1]["previous_text"], jobs[0]["text"])
        self.assertIsNone(jobs[-1]["next_text"])

    def test_no_job_without_a_voice(self):
        with self.assertRaises(ref.ScriptError) as cm:
            ref.tts_jobs(ref.parse_script(SCRIPT, ref.cast_of(SNAP)), ref.cast_of(SNAP))
        self.assertIn("rosa has no voice yet", cm.exception.problems[0])

    def test_assembly_order_gaps_pauses_and_word_times(self):
        clips = [  # out of order on purpose
            {"line_id": "L002", "speaker": "rosa", "duration_s": 2.0, "words": [{"word": "I", "start": 0.1, "end": 0.2}]},
            {"line_id": "L001", "speaker": "narrator", "duration_s": 3.0, "words": [{"word": "Why", "start": 0.0, "end": 0.3},
                                                                                    {"word": "year", "start": 2.5, "end": 2.9}]},
            {"line_id": "L003", "speaker": "rosa", "duration_s": 1.5, "words": [{"text": "Most", "start": 0.0, "end": 0.4}]},
        ]
        tl = ref.assemble(clips, gap_s=0.25, pauses={"L003": 0.5})
        self.assertEqual([(x["line_id"], x["start_s"], x["end_s"]) for x in tl["lines"]],
                         [("L001", 0.0, 3.0), ("L002", 3.25, 5.25), ("L003", 6.0, 7.5)])
        self.assertEqual([(w["word"], w["start"]) for w in tl["words"]], [("Why", 0.0), ("year", 2.5), ("I", 3.35), ("Most", 6.0)])
        self.assertEqual(tl["duration_s"], 7.5)
        tl2 = ref.assemble(clips, order=["L003", "L001", "L002"], gap_s=0.0)
        self.assertEqual(tl2["lines"][0]["line_id"], "L003")

    def test_assembly_refuses_bad_clips(self):
        with self.assertRaises(ValueError):
            ref.assemble([{"line_id": "L001", "duration_s": 1.0}], order=["L001", "L002"])
        with self.assertRaises(ValueError):
            ref.assemble([{"line_id": "L001", "duration_s": 1.0, "words": [{"word": "x", "start": 0.5, "end": 2.0}]}])
        with self.assertRaises(ValueError):
            ref.assemble([{"line_id": "L001", "duration_s": 0}])


class SafetyGates(unittest.TestCase):
    def test_only_the_safety_gates(self):
        self.assertEqual(ref.safety_gate_names(True), ["audio.loudness", "audio.true_peak", "render.photosensitivity",
                                                       "render.frozen", "render.tiled", "render.empty_frames", "sfx.no_silent_cue", "render.text_on_word",
                                                       "audio.speech_present"])
        self.assertNotIn("render.text_on_word", ref.safety_gate_names(False))
        # contract 24: no narration (No voice) → no speech gate; no audio at all → no loudness gates.
        self.assertNotIn("audio.speech_present", ref.safety_gate_names(False, narration=False))
        self.assertEqual(ref.safety_gate_names(False, narration=False, audio=False),
                         ["render.photosensitivity", "render.frozen", "render.tiled", "render.empty_frames", "sfx.no_silent_cue"])
        for skipped in ("script.question", "script.promise", "plan.labels", "plan.energy", "render.pops", "plan-vs-shots.scenes"):
            self.assertNotIn(skipped, ref.SAFETY_GATES)

    def test_results(self):
        audio = {"gates": [{"name": "loudness", "ok": True, "detail": "-14.1 LUFS"}, {"name": "true_peak", "ok": False, "detail": "-0.4 dBTP"},
                           {"name": "sfx_density", "ok": False, "detail": "not a reference gate"}]}
        res = ref.gate_results(audio, flashes=[], frozen=[(10.0, 15.0)], silent=["S3"], text_off=[], subtitles=False)
        self.assertEqual(res["failed"], ["audio.true_peak", "render.frozen", "sfx.no_silent_cue"])
        self.assertEqual(res["passed"], ["audio.loudness", "render.photosensitivity"])
        self.assertEqual(res["skipped"], ["render.tiled", "render.empty_frames", "render.text_on_word", "audio.speech_present"])
        self.assertEqual(res["speech"], {"narration": "none", "speech_present": False, "lines": 0, "lines_voiced": 0})
        self.assertFalse(res["ok"])
        res = ref.gate_results(audio, [], [], [], ['"SAVE" at 0:12 (+0.60 s from "save")'], subtitles=True)
        self.assertIn("render.text_on_word", res["failed"])
        self.assertNotIn("sfx_density", " ".join(g["name"] for g in res["gates"]))
        self.assertIn("audio.loudness", ref.gate_results({}, [], [], [], [], False)["failed"])   # not measured = not passed
        # 4 Dec 2026: a tiled render fails QC with the times; a clean one passes
        bad = ref.gate_results(audio, [], [], [], [], False, tiled=[{"t": 31.9, "repeat": "41% x 35% of the frame"}])
        self.assertIn("render.tiled", bad["failed"])
        self.assertIn("31.9 s", next(g["detail"] for g in bad["gates"] if g["name"] == "render.tiled"))
        self.assertIn("render.tiled", ref.gate_results(audio, [], [], [], [], False, tiled=[])["passed"])

    def test_frozen_four_seconds_or_more_outside_holds(self):
        fps = 6.0
        diff = [5.0] * 12 + [0.0] * 30 + [5.0] * 6 + [0.0] * 18 + [5.0] * 3   # 5.0 s frozen at 2 s, 3.0 s at 8 s
        self.assertEqual(ref.frozen_stretches(diff, fps), [(2.0, 7.0)])
        self.assertEqual(ref.frozen_stretches(diff, fps, holds=[(2.0, 7.0)]), [])
        self.assertEqual(ref.frozen_stretches([0.0] * 30, fps), [(0.0, 5.0)])

    def test_silent_cues(self):
        self.assertEqual(ref.silent_cues([{"id": "S1"}, {"id": "S2"}, {"cue": "S3"}], [{"id": "S1", "file": "a.wav"}, {"id": "S2"}]), ["S2", "S3"])


class Shapes(unittest.TestCase):
    RECIPE = {"schema": "ytch.recipe/1", "hook": {"end_s": 4.5}, "shots": [{"start_s": 0, "end_s": 2.1}, {"start_s": 2.1, "end_s": 4.0}],
              "motion": {"moves": ["push_in"]}, "look": {"palette": ["#1A2B3C"]}, "text": {"subtitles": True}, "sound": {"music": "bed"}}

    def test_recipe(self):
        self.assertEqual(ref.validate_recipe(self.RECIPE), [])
        bad = {**self.RECIPE, "schema": "x", "text": {}, "shots": [{"start_s": 2, "end_s": 3}, {"start_s": 1, "end_s": 1.5}]}
        p = ref.validate_recipe(bad)
        self.assertIn('schema: exactly "ytch.recipe/1"', p)
        self.assertIn("text: {subtitles: true|false, …}", p)
        self.assertIn("shots[1]: starts before the shot before it ends", p)
        self.assertEqual(ref.validate_recipe([]), ["recipe: a JSON object"])

    def test_analysis(self):
        self.assertEqual(ref.validate_analysis(ANALYSIS), [])
        thin = dict(ANALYSIS, bible={"fields": {"Look": "flat"}})
        self.assertTrue(any("also write" in x for x in ref.validate_analysis(thin)))
        self.assertTrue(any("too short" in x for x in ref.validate_analysis(thin)))
        p = ref.validate_analysis({**ANALYSIS, "cuts": [3, 1], "look": {"palette": ["yellow"]}, "recipe": ""})
        self.assertIn("cuts[1]: in ascending order", p)
        self.assertIn('look.palette[0]: a hex colour like "#1A2B3C"', p)
        self.assertIn("recipe: a short recipe text, 1–4000 characters", p)

    def test_list_items(self):
        ok = {**ANALYSIS, "list_items": [{"topic": "camera", "text": "Slow night drone", "pictures": ["https://x.dev/1.jpg"]}]}
        self.assertEqual(ref.validate_analysis(ok), [])
        self.assertIn("list_items: 1 to 30 {topic, text, pictures?}", ref.validate_analysis({**ANALYSIS, "list_items": []}))
        p = ref.validate_analysis({**ANALYSIS, "list_items": [{"topic": "vibe", "text": " ", "pictures": ["x"]}, 3]})
        self.assertEqual([x.split(":")[0] for x in p], ["list_items[0].topic", "list_items[0].text", "list_items[0].pictures", "list_items[1]"])

    def test_analysis_from_the_measuring_report(self):
        report = {"duration_s": 12.0, "cuts": [2.0, 4.0, 9.0], "shot_count": 4, "avg_shot_s": 3.0, "median_shot_s": 2.5,
                  "camera_moves": {"static": 2, "push_in": 1, "pan": 0}, "cuts_per_minute": 15, "overall_palette": ["#aabbcc", "nope", "#112233"],
                  "shots": [{"start": 0, "end": 2}, {"start": 2, "end": 4}, {"start": 4, "end": 9}, {"start": 9, "end": 12}]}
        a = ref.analysis_from_report(report, hook_end=2.0)
        self.assertEqual(a["cuts"], [2.0, 4.0, 9.0])
        self.assertEqual(a["look"]["palette"], ["#AABBCC", "#112233"])
        self.assertEqual(a["motion"]["moves"], [{"type": "static", "count": 2}, {"type": "push_in", "count": 1}])
        self.assertEqual(a["shots"]["per_section"][0], {"start_s": 0.0, "end_s": 2.0, "avg_shot_s": 2.0, "shots": 1})
        self.assertEqual(len(a["shots"]["per_section"]), 4)
        # Only what Claude still has to write is missing.
        p = ref.validate_analysis(a)
        self.assertTrue(p)
        self.assertTrue(all(x.startswith(("text.", "sound", "recipe", "bible")) for x in p), p)

    def test_sample_window(self):
        recipe = {"shots": [{"start_s": i * 4.0, "end_s": (i + 1) * 4.0} for i in range(20)]}
        self.assertEqual(ref.sample_window(recipe), (0.0, 28.0))
        self.assertEqual(ref.sample_window({"shots": [{"start_s": 0, "end_s": 40}]}), (0.0, 32.0))
        with self.assertRaises(ValueError):
            ref.sample_window({"shots": [{"start_s": 0, "end_s": 10}]})


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        p = subprocess.run([sys.executable, os.path.join(REPO, "tools", "reference.py"), *args], capture_output=True, text=True)
        return p.returncode, p.stdout

    def test_snapshot_and_script(self):
        with tempfile.TemporaryDirectory() as d:
            ep = os.path.join(d, "episode.json")
            with open(ep, "w") as f:
                json.dump({"mode": "reference", "guide": SNAP}, f)
            sc = os.path.join(d, "script.md")
            with open(sc, "w") as f:
                f.write(SCRIPT)
            code, out = self.run_cli("snapshot", ep)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["aspects"]["motion"], {"source": "kit"})
            code, out = self.run_cli("script", sc, "--episode", ep)
            self.assertEqual((code, json.loads(out)["voices_to_make"]), (0, ["rosa"]))
            code, _ = self.run_cli("tts-plan", sc, "--episode", ep)
            self.assertEqual(code, 1)
            with open(ep, "w") as f:
                json.dump({"mode": "standard", "guide": None}, f)
            self.assertEqual(self.run_cli("snapshot", ep)[0], 2)

    def test_scenes(self):
        with tempfile.TemporaryDirectory() as d:
            ep, sc, plan = (os.path.join(d, n) for n in ("episode.json", "script.md", "scene-plan.json"))
            with open(ep, "w") as f:
                json.dump({"mode": "reference", "guide": SNAP}, f)
            with open(sc, "w") as f:
                f.write(SCRIPT)
            ids = [ln["id"] for ln in ref.parse_script(SCRIPT, ref.cast_of(ref.snapshot_of({"mode": "reference", "guide": SNAP})))]
            with open(plan, "w") as f:
                json.dump({"episode_id": "e", "run_id": "r", "scenes": [{"lines": f"{ids[0]}–{ids[-1]}", "shows": "the whole script"}]}, f)
            code, out = self.run_cli("scenes", plan, "--script", sc, "--episode", ep)
            self.assertEqual((code, json.loads(out)["scenes"]), (0, 1))
            with open(plan, "w") as f:
                json.dump({"scenes": [{"lines": ids[0], "shows": "only the first line"}]}, f)
            code, out = self.run_cli("scenes", plan, "--script", sc, "--episode", ep)
            self.assertEqual(code, 1)
            self.assertIn("spoken lines in no scene", json.loads(out)["problems"][-1])


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class QcOnARender(unittest.TestCase):
    def test_a_frozen_stretch_and_no_flashes(self):
        with tempfile.TemporaryDirectory() as d:
            moving = os.path.join(d, "a.mp4")
            still = os.path.join(d, "b.mp4")
            both = os.path.join(d, "v.mp4")
            ff = ["ffmpeg", "-v", "error", "-y"]
            subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=2", "-pix_fmt", "yuv420p", moving], check=True)
            subprocess.run(ff + ["-f", "lavfi", "-i", "color=c=0x334455:size=320x180:rate=30:duration=5", "-pix_fmt", "yuv420p", still], check=True)
            lst = os.path.join(d, "list.txt")
            with open(lst, "w") as f:
                f.write(f"file '{moving}'\nfile '{still}'\n")
            subprocess.run(ff + ["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", both], check=True)
            audio = {"gates": [{"name": "loudness", "ok": True, "detail": "-14.0"}, {"name": "true_peak", "ok": True, "detail": "-1.2"}]}
            res = ref.run_qc(both, {**SNAP, "style": {"Subtitles": "no"}, "rules": []}, audio, recipe=None)
            self.assertIn("render.frozen", res["failed"])
            self.assertIn("render.photosensitivity", res["passed"])
            # 4 Dec 2026: run_qc measures tiled and empty frames itself (tools/tile_check.py, tools/frame_check.py)
            self.assertIn("render.tiled", res["passed"])
            self.assertIn("render.empty_frames", res["failed"])            # 5 s of one plain colour
            self.assertEqual(res["skipped"], ["render.text_on_word", "audio.speech_present"])


class SpeechGate(unittest.TestCase):
    """Contract 24 (§3.15): planned narration must be heard in the final mix; it is never skipped by accident."""
    AUDIO = {"gates": [{"name": "loudness", "ok": True, "detail": "-14.0"}, {"name": "true_peak", "ok": True, "detail": "-1.2"}]}

    def test_planned_but_not_measured_fails(self):
        res = ref.gate_results(self.AUDIO, [], [], [], [], False, speech=None, narration=True)
        self.assertIn("audio.speech_present", res["failed"])
        self.assertIn("never save a silent sample", next(g for g in res["gates"] if g["name"] == "audio.speech_present")["detail"])
        self.assertFalse(res["speech"]["speech_present"])

    def test_planned_and_heard_passes_and_gives_the_save_qc(self):
        sp = {"speech_present": True, "lines": 4, "lines_voiced": 4, "problems": []}
        res = ref.gate_results(self.AUDIO, [], [], [], [], False, speech=sp, narration=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["speech"], {"narration": "planned", "speech_present": True, "lines": 4, "lines_voiced": 4})

    def test_planned_and_silent_fails_with_the_lines(self):
        sp = {"speech_present": False, "lines": 4, "lines_voiced": 0, "problems": ["L001 (0.3–3.0 s): the final mix does not carry the voice"]}
        res = ref.gate_results(self.AUDIO, [], [], [], [], False, speech=sp, narration=True)
        self.assertEqual(res["failed"], ["audio.speech_present"])
        self.assertIn("0 of 4 lines", next(g for g in res["gates"] if g["name"] == "audio.speech_present")["detail"])

    def test_no_voice_skips_it_and_no_audio_skips_loudness(self):
        res = ref.gate_results(None, [], [], [], [], False, narration=False, audio=False)
        self.assertTrue(res["ok"])
        self.assertIn("audio.loudness", res["skipped"])
        self.assertIn("audio.speech_present", res["skipped"])


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class SpeechGateOnARender(unittest.TestCase):
    def test_the_cli_fails_a_render_with_music_but_no_voice(self):
        import numpy as np
        import soundfile as sf
        with tempfile.TemporaryDirectory() as d:
            sr, n = 44100, 44100 * 6
            t = np.arange(n) / sr
            f0 = 140 + 30 * np.sin(2 * np.pi * 0.7 * t)
            vo = 0.25 * sum(np.sin(k * 2 * np.pi * np.cumsum(f0) / sr) / k for k in range(1, 8)) * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t))
            mus = 0.08 * sum(np.sin(2 * np.pi * f * t) for f in (220.0, 277.18, 329.63))
            vo_p, mix_p = os.path.join(d, "vo.wav"), os.path.join(d, "mix.wav")
            sf.write(vo_p, np.stack([vo, vo], 1).astype(np.float32), sr)
            sf.write(mix_p, np.stack([mus, mus], 1).astype(np.float32), sr)
            mp4 = os.path.join(d, "s.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=6", "-i", mix_p,
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", mp4], check=True)
            files = {}
            for name, obj in (("ep.json", {"mode": "reference", "guide": {**SNAP, "style": {"Subtitles": "no"}, "rules": []}}),
                              ("audio.json", {"gates": [{"name": "loudness", "ok": True}, {"name": "true_peak", "ok": True}]}),
                              ("tl.json", {"lines": [{"line_id": "L001", "start_s": 0.2, "end_s": 5.5}], "words": []})):
                files[name] = os.path.join(d, name)
                with open(files[name], "w") as f:
                    json.dump(obj, f)
            out = os.path.join(d, "safety.json")
            p = subprocess.run([sys.executable, os.path.join(REPO, "tools", "reference.py"), "qc", mp4, "--episode", files["ep.json"],
                                "--audio", files["audio.json"], "--words", files["tl.json"], "--vo-stem", vo_p, "--json", out],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            with open(out) as f:
                res = json.load(f)
            self.assertIn("audio.speech_present", res["failed"])
            self.assertEqual(res["speech"]["narration"], "planned")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class AssembleWav(unittest.TestCase):
    """Contract 24: assemble --wav joins the TTS clips into the VO stem; a silent clip is never left out quietly."""

    def _run(self, argv):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ref.main(argv)
        return code, buf.getvalue()

    def _clip(self, path, seconds, amp=0.3):
        import numpy as np
        import soundfile as sf
        t = np.arange(int(seconds * 44100)) / 44100
        sf.write(path, (amp * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))).astype("float32"), 44100)

    def test_join_and_refuse_a_silent_clip(self):
        import soundfile as sf
        with tempfile.TemporaryDirectory() as d:
            self._clip(os.path.join(d, "L001.wav"), 1.0)
            self._clip(os.path.join(d, "L002.wav"), 0.8)
            clips = {"clips": [{"line_id": "L001", "speaker": "narrator", "duration_s": 1.0, "file": "L001.wav", "words": []},
                               {"line_id": "L002", "speaker": "narrator", "duration_s": 0.8, "file": "L002.wav", "words": []}]}
            cj = os.path.join(d, "clips.json")
            with open(cj, "w") as f:
                json.dump(clips, f)
            out = os.path.join(d, "vo", "vo.wav")
            code, txt = self._run( ["assemble", cj, "--gap", "0.25", "--wav", out])
            self.assertEqual(code, 0, txt)
            x, sr = sf.read(out)
            self.assertEqual(sr, 44100)
            self.assertAlmostEqual(len(x) / sr, 2.05, delta=0.01)
            self.assertLess(abs(x[int(1.1 * sr)]).max(), 1e-6)          # the gap is quiet
            self.assertGreater(abs(x[int(1.3 * sr):int(1.9 * sr)]).max(), 0.1)   # L002 is there
            self._clip(os.path.join(d, "L002.wav"), 0.8, amp=0.0)
            code, txt = self._run( ["assemble", cj, "--wav", out])
            self.assertEqual(code, 1)
            self.assertIn("L002: the clip L002.wav is silent", txt)
