"""Hub batch 3, phase 2: an expressive voice model per cast member, directions as audio tags, and lines that
end cleanly. From the QC of DIT "The Case of the Lost Hour" V1: the voice sounded flat (eleven_multilingual_v2)
and several lines ended with a cut-off breath or a sudden cut (1:23, 7:04, 7:33, 8:03).

Saved fixtures (tools/tests/fixtures/vo/): el_models.json (GET /v1/models), line_breath.json and
line_sudden.json (/with-timestamps answers; make_line_fixtures.py rebuilds them). Needs numpy, scipy,
soundfile and ffmpeg for the audio tests.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import eleven_tts as tts  # noqa: E402
import reference  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "vo")
try:
    import numpy as np
    import soundfile as sf
    import vo_tidy
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False


def fixture(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


def models_get(path, query=None):
    return (200, fixture("el_models.json")) if path == tts.MODELS_PATH else (404, b"{}")


class Models(unittest.TestCase):
    def test_the_accounts_tts_models_newest_first_and_the_default(self):
        models = tts.list_models(models_get)
        self.assertEqual([m["model_id"] for m in models], ["eleven_v4", "eleven_v3", "eleven_multilingual_v2"])
        self.assertEqual(tts.pick_default(models), "eleven_v4")                # the newest expressive one
        self.assertEqual(tts.resolve_model("auto", models_get), "eleven_v4")
        self.assertEqual(tts.resolve_model("eleven_v3", models_get), "eleven_v3")
        self.assertEqual(tts.resolve_model("auto", lambda p, q=None: (401, b'{"detail": {"code": "invalid_api_key"}}')),
                         "eleven_v3")                                           # cannot ask: eleven_v3
        rows = [r for r in json.loads(fixture("el_models.json")) if r["model_id"] != "eleven_v4"]
        self.assertEqual(tts.pick_default(tts.models_from(rows)), "eleven_v3")

    def test_settings_follow_the_model(self):
        s = {"stability": 0.4, "similarity_boost": 0.8, "style": 0.3, "speed": 1.1, "use_speaker_boost": True}
        self.assertEqual(tts.settings_for("eleven_v4", s), {"stability": 0.4, "similarity_boost": 0.8, "use_speaker_boost": True})
        self.assertNotIn("style", tts.settings_for("eleven_v3", s))
        self.assertEqual(tts.settings_for("eleven_multilingual_v2", s), s)


class Directions(unittest.TestCase):
    def test_script_directions_become_audio_tags_on_an_expressive_model(self):
        raw = "[quietly] It was here. [beat] All along… [Mira picks up the watch] [whispering] Ten forty-two."
        self.assertEqual(tts.direct(raw, "eleven_v3"),
                         "[quietly] It was here. [short pause] All along… [whispers] Ten forty-two.")
        self.assertEqual(tts.direct("[pause] Then [sighs] nothing.", "eleven_v4"), "[pause] Then [sighs] nothing.")
        self.assertEqual(tts.direct("(nervously) I— I don't know.", "eleven_v3"), "[nervously] I— I don't know.")
        # an older model never hears a tag: the plain line, as before
        self.assertEqual(tts.direct(raw, "eleven_multilingual_v2"), "It was here. All along… Ten forty-two.")

    def test_tags_are_never_word_times(self):
        text = "[whispers] Ten forty."
        chars = list(text)
        st = [round(0.05 * i, 2) for i in range(len(chars))]
        al = {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": [x + 0.05 for x in st]}
        self.assertEqual([w["word"] for w in tts.words_from_alignment(al)], ["Ten", "forty."])

    def test_the_script_keeps_its_directions_and_each_line_gets_its_speakers_model(self):
        snap = {"basics": {"voice_model": "eleven_multilingual_v2"},
                "cast": [{"key": "mira", "name": "Mira", "voice": {"voice_id": "vMira", "model_id": "eleven_v3"}},
                         {"key": "gus", "name": "Gus", "voice": {"voice_id": "vGus"}}]}
        cast = reference.cast_of(snap)
        lines = reference.parse_script("L001 MIRA: [quietly] It was here.\nL002 GUS: [beat] Here?", cast)
        self.assertEqual(lines[0]["text"], "It was here.")
        self.assertEqual(lines[0]["raw"], "[quietly] It was here.")
        jobs = reference.tts_jobs(lines, cast, reference.voice_model_of(snap))
        self.assertEqual([j["model_id"] for j in jobs], ["eleven_v3", "eleven_multilingual_v2"])
        self.assertEqual(jobs[1]["previous_text"], "It was here.")           # the context stays plain
        self.assertIsNone(reference.voice_model_of({"basics": {}}))            # none: eleven_tts's auto
        self.assertEqual(reference.voice_model_of({"basics": {"Voice model": "eleven_v4"}}), "eleven_v4")


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class LineEnds(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_lines(self, answers, jobs):
        sent = []

        def post(path, q, body):
            sent.append(body)
            return 200, answers[body["text"]]
        res = tts.run(jobs, self.d, use_cache=False, post_fn=post, get_fn=models_get,
                      clip_check=lambda p: {"ok": True, "duration_s": 2.0})
        self.assertEqual(res["failed"], [])
        return res, sent

    def level(self, x, a, b):
        seg = x[int(a * 44100):int(b * 44100)]
        return 20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12) if len(seg) else -120.0

    def test_a_trailing_breath_and_a_cut_off_sound_are_removed_never_the_last_word(self):
        jobs = [{"line_id": "L004", "speaker": "mira", "voice_id": "vMira", "text": "It was here all along.",
                 "raw": "[quietly] It was here all along.", "model_id": "eleven_v3"}]
        res, sent = self.run_lines({"[quietly] It was here all along.": fixture("line_breath.json")}, jobs)
        self.assertEqual(sent[0]["model_id"], "eleven_v3")
        clip = res["clips"][0]
        self.assertTrue(clip["file"].endswith(".wav"))
        y = sf.read(clip["file"])[0].mean(axis=1)
        src = vo_tidy.mixdown.load(os.path.join(self.d, "L004.mp3")).mean(axis=1)
        last = clip["words"][-1]
        self.assertEqual(last["word"], "along.")
        # the last word is whole: the same level as in ElevenLabs' clip
        self.assertAlmostEqual(self.level(y, last["start"], last["end"] - 0.02), self.level(src, last["start"], last["end"] - 0.02), delta=0.5)
        speech = self.level(src, 0.2, 1.9)
        self.assertGreater(self.level(src, 2.15, 2.55), speech - 30)            # the fixture really has a breath …
        cut = clip["tidy"]["cut_s"]
        self.assertTrue(last["end"] + 0.04 <= cut <= 2.1, cut)                # … and the clip ends before it
        self.assertLess(self.level(y, cut, len(y) / 44100), speech - 35)       # after the cut: only the soft tail
        self.assertLess(np.abs(y[-int(0.005 * 44100):]).max(), 1e-3)          # no hard stop
        self.assertGreater(np.abs(y[int((cut + 0.05) * 44100):int((cut + 0.15) * 44100)]).max(), 0)   # a room-tone tail
        self.assertEqual(clip["tidy"]["reason"], "removed a breath or partial sound after the last word")

    def test_a_line_that_stops_on_its_word_is_faded_and_gets_a_tail(self):
        jobs = [{"line_id": "L009", "speaker": "mira", "voice_id": "vMira", "text": "Then it was gone.", "model_id": "eleven_v4"}]
        res, _ = self.run_lines({"Then it was gone.": fixture("line_sudden.json")}, jobs)
        clip = res["clips"][0]
        y = sf.read(clip["file"])[0].mean(axis=1)
        self.assertGreaterEqual(clip["tidy"]["cut_s"], 1.62 - 0.01)            # never inside "gone."
        self.assertAlmostEqual(clip["duration_s"], 1.62 + 0.35, delta=0.02)
        self.assertLess(np.abs(y[-int(0.005 * 44100):]).max(), 1e-3)
        self.assertEqual(np.abs(y[:5]).max() < 0.05, True)                       # eases in

    def test_assembled_lines_have_no_hard_cuts(self):
        import reference as ref
        jobs = [{"line_id": "L001", "speaker": "mira", "voice_id": "vMira", "text": "It was here all along.", "model_id": "eleven_v3"},
                {"line_id": "L002", "speaker": "mira", "voice_id": "vMira", "text": "Then it was gone.", "model_id": "eleven_v3",
                 "previous_text": "It was here all along."}]
        res, _ = self.run_lines({"It was here all along.": fixture("line_breath.json"), "Then it was gone.": fixture("line_sudden.json")}, jobs)
        tl = ref.assemble(res["clips"], order=res["order"])
        out = ref.join_wav(tl, os.path.join(self.d, "vo.wav"))
        x = sf.read(out["file"])[0].mean(axis=1)
        for ln in tl["lines"]:
            i = int(ln["end_s"] * 44100)
            self.assertLess(np.abs(x[max(0, i - 220):i]).max(), 2e-3, ln["line_id"])   # each line ends at near silence


if __name__ == "__main__":
    unittest.main()
