"""Hub batch 3, phase 5: music cues — at most 3 moods per video, one 60 s ElevenLabs loop per mood (the library's
first), looped with crossfaded seams, mood crossfades, a 2 s fade to silence at the end, under the voice and the SFX
hits; tools/music.py when ElevenLabs fails; a music comment redoes only its mood. ElevenLabs and the Hub are faked.
The audio tests need numpy, scipy, soundfile and ffmpeg."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import music_cues as mc  # noqa: E402

try:
    import numpy as np
    import soundfile as sf
    import mixdown
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False
SR = 44100


def sc(i, a, b, cue, energy=2, reason=""):
    return {"id": f"S{i}", "start_s": a, "end_s": b, "music_cue": cue, "energy": energy, "story_reason": reason, "script_line_ids": [f"L{i}"]}


class Plan(unittest.TestCase):
    def test_suspense_then_a_heart_touching_reveal_is_two_tracks(self):
        plan = {"scenes": [sc(1, 0, 60, "eerie, mysterious"), sc(2, 60, 200, None), sc(3, 200, 214, "none"),
                           sc(4, 214, 330, "warm, tender reveal", 2), sc(5, 330, 360, None)]}
        m = mc.plan_cues(plan)
        self.assertEqual([t["mood"] for t in m["tracks"]], ["suspense", "heart_touching"])
        self.assertEqual([(c["start_s"], c["end_s"], c["track"]) for c in m["cues"]],
                         [(0.0, 200.0, "T1"), (200.0, 214.0, None), (214.0, 360.0, "T2")])
        self.assertEqual(mc.check(m, 360), [])

    def test_one_mood_covers_the_story_one_track(self):
        plan = {"scenes": [sc(1, 0, 100, "eerie"), sc(2, 100, 110, "playful clue"), sc(3, 110, 300, "dark, uneasy")]}
        m = mc.plan_cues(plan)
        self.assertEqual(len(m["tracks"]), 1)                       # a 10 s playful moment joins the suspense
        self.assertEqual(len(m["cues"]), 1)

    def test_never_more_than_three_tracks(self):
        cues = ["eerie", "playful", "warm tender", "sad loss", "triumphant payoff"]
        plan = {"scenes": [sc(i, i * 100, i * 100 + 100, c) for i, c in enumerate(cues)]}
        m = mc.plan_cues(plan)
        self.assertLessEqual(len(m["tracks"]), 3)
        self.assertEqual(mc.check(m), [])
        bad = {"tracks": [{"id": f"T{i}", "mood": "calm"} for i in range(4)], "cues": [{"start_s": 0, "end_s": 5, "track": "T0"}, {"start_s": 6, "end_s": 9, "track": "T1"}]}
        probs = " ".join(mc.check(bad))
        self.assertIn("at most 3", probs)
        self.assertIn("starts at 6", probs)

    def test_a_music_comment_finds_its_mood(self):
        m = mc.plan_cues({"scenes": [sc(1, 0, 200, "eerie"), sc(2, 200, 400, "warm tender reveal")]})
        cue, tr = mc.cue_at(m, 312.4)
        self.assertEqual(tr["mood"], "heart_touching")
        prompt = mc.loop_prompt(tr, note="less sugary, more piano")
        for words in ("seamless, loopable", "No vocals", "no intro, no outro", "less sugary, more piano", "BPM"):
            self.assertIn(words, prompt)


def tone_loop(path, seconds=60.0, f0=220.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    x = 0.2 * (np.sin(2 * np.pi * f0 * t) + 0.5 * np.sin(2 * np.pi * f0 * 1.5 * t)) + 0.01 * rng.standard_normal(len(t))
    x *= 1 + 0.05 * np.sin(2 * np.pi * t / 7)
    sf.write(path, np.stack([x, x], 1).astype(np.float32), SR, subtype="FLOAT")
    return path


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Build(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_loop_seams_are_crossfaded_no_jump_no_dip(self):
        x = mixdown.load(tone_loop(os.path.join(self.d, "a.wav"), 20.0))
        y, seams = mc.loop_to(x, int(70 * SR), start=12345)
        self.assertGreaterEqual(len(seams), 3)
        mono = y.mean(axis=1)
        typical = np.percentile(np.abs(np.diff(mono)), 99.9)
        for s in seams:
            self.assertLess(np.abs(np.diff(mono[s - 50:s + 50])).max(), 1.5 * typical, "no click at a seam")
            w = int(0.5 * SR)
            r = lambda a: 20 * np.log10(np.sqrt(np.mean(mono[a:a + w] ** 2)))
            self.assertLess(abs(r(s - w) - r(s)), 1.5, "no level dip across a seam")

    def test_build_fades_in_crossfades_moods_keeps_silences_and_fades_out(self):
        loops = {"T1": {"file": tone_loop(os.path.join(self.d, "s.wav"), 60, 110), "source": "library", "mood": "suspense"},
                 "T2": {"file": tone_loop(os.path.join(self.d, "h.wav"), 60, 330), "source": "elevenlabs", "mood": "heart_touching"}}
        music = {"tracks": [{"id": "T1", "mood": "suspense"}, {"id": "T2", "mood": "heart_touching"}],
                 "cues": [{"start_s": 0, "end_s": 40, "track": "T1"}, {"start_s": 40, "end_s": 90, "track": "T2"},
                          {"start_s": 90, "end_s": 100, "track": None}, {"start_s": 100, "end_s": 130, "track": "T1"}]}
        rep = mc.build(music, loops, 130, os.path.join(self.d, "m.wav"), report=os.path.join(self.d, "r.json"))
        y = sf.read(rep["out"])[0].mean(axis=1)
        rms = lambda a, b: np.sqrt(np.mean(y[int(a * SR):int(b * SR)] ** 2))
        self.assertLess(rms(0, 0.1), 0.2 * rms(5, 6), "fades in")
        self.assertLess(rms(92, 98), 1e-4, "the planned silence is silent")
        self.assertLess(np.abs(y[-int(0.02 * SR):]).max(), 1e-3, "the last 2 s fade to silence")
        self.assertLess(rms(129.5, 130), 0.3 * rms(120, 126))
        spec = lambda a, b: np.abs(np.fft.rfft(y[int(a * SR):int(b * SR)]))
        f = np.fft.rfftfreq(int(1 * SR), 1 / SR)
        mid = spec(39.5, 40.5)                                         # both moods sound in the crossfade
        self.assertGreater(mid[np.argmin(abs(f - 110))], 0.1 * mid.max())
        self.assertGreater(mid[np.argmin(abs(f - 330))], 0.1 * mid.max())
        self.assertGreater(len(rep["seams"]), 0)

    def test_music_sits_under_the_voice_and_dips_under_hits(self):
        rng = np.random.default_rng(2)
        t = np.arange(int(30 * SR)) / SR
        from scipy.signal import butter, sosfilt
        vo = 0.2 * sosfilt(butter(2, [200, 3000], "band", fs=SR, output="sos"), rng.standard_normal(len(t)))
        vo *= ((t % 3) < 2).astype(float) * (0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 2 * t)))
        vo[int(26 * SR):] = 0
        sf.write(os.path.join(self.d, "vo.wav"), np.stack([vo, vo], 1).astype(np.float32), SR, subtype="FLOAT")
        loops = {"T1": {"file": tone_loop(os.path.join(self.d, "s.wav"), 60, 110), "source": "library", "mood": "suspense"}}
        mc.build({"tracks": [{"id": "T1", "mood": "suspense"}], "cues": [{"start_s": 0, "end_s": 30, "track": "T1"}]}, loops, 30,
                 os.path.join(self.d, "music.wav"))
        hit = 0.8 * np.sin(2 * np.pi * 900 * t[: SR]) * np.exp(-t[: SR] * 5)
        sf.write(os.path.join(self.d, "hit.wav"), np.stack([hit, hit], 1).astype(np.float32), SR, subtype="FLOAT")
        with open(os.path.join(self.d, "cues.json"), "w") as fh:
            json.dump([{"file": os.path.join(self.d, "hit.wav"), "at_s": 2.2}], fh)
        st = os.path.join(self.d, "stems")
        rep = mixdown.mix(os.path.join(self.d, "vo.wav"), os.path.join(self.d, "music.wav"), os.path.join(self.d, "cues.json"),
                          os.path.join(self.d, "mix.wav"), st)
        v = sf.read(os.path.join(st, "vo.wav"))[0].mean(axis=1)
        m = sf.read(os.path.join(st, "music.wav"))[0].mean(axis=1)
        import measure
        vdb, _ = measure.short_db(v, SR)
        mdb, _ = measure.short_db(m, SR)
        speech = float(np.median(vdb[vdb > -40]))
        speaking = vdb > speech - 15
        live = mdb > -60
        self.assertTrue(np.all(mdb[live & speaking] <= vdb[live & speaking] - 6), "never louder than the voice")
        self.assertTrue(np.all(mdb[live & ~speaking] <= speech - 6), "nor than the speech level between lines")
        self.assertEqual(rep["music"]["under_hits_db"], 6.0)
        self.assertLess(np.abs(m[-int(0.02 * SR):]).max(), 1e-3, "the end is silent")
        import types
        r = measure.Report("audio")
        args = types.SimpleNamespace(lufs=-14.0, vo=os.path.join(st, "vo.wav"), sfx=None, sfx_cues=None, music=os.path.join(st, "music.wav"))
        mixdown.master(os.path.join(self.d, "mix.wav"), os.path.join(self.d, "master.wav"))
        r = measure.measure_audio(os.path.join(self.d, "master.wav"), args)
        self.assertTrue(next(g for g in r.gates if g["name"] == "music_under_voice")["ok"])


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Loops(unittest.TestCase):
    TRACKS = {"tracks": [{"id": "T1", "mood": "suspense", "tempo": 70}, {"id": "T2", "mood": "heart_touching", "tempo": 76}]}

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.calls = []
        buf = io.BytesIO()
        t = np.arange(int(60 * SR)) / SR
        x = 0.2 * np.sin(2 * np.pi * 220 * t)
        sf.write(buf, np.stack([x, x], 1).astype(np.float32), SR, format="WAV", subtype="PCM_16")
        self.audio = buf.getvalue()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def hub(self, library=None):
        def fn(tool, args):
            self.calls.append((tool, args))
            if tool == "music_loops":
                return {"loops": (library or {}).get(args["mood"], [])}
            if tool == "add_music_loop":
                return {"id": f"snd-{args['mood']}", "created": True}
            return {}
        return fn

    def run_loops(self, library=None, post=None, redo=None, note=None, fail=False):
        lib_file = tone_loop(os.path.join(self.d, "lib.wav"), 60)
        import sfx
        orig = sfx.download
        sfx.download = lambda url, path: shutil.copy(lib_file, path) or path
        credits = iter([10_000, 8_200, 8_200, 6_400])
        sent = []

        def post_fn(q, body):
            sent.append(body)
            if fail:
                return 402, b'{"detail": {"code": "insufficient_credits"}}'
            return 200, self.audio
        try:
            res = mc.make_loops(self.TRACKS, "ch-1", self.d, hub_fn=self.hub(library), post_fn=post or post_fn, credits_fn=lambda: next(credits),
                                upload_fn=lambda p, n, e: (f"ytch/sounds/{os.path.basename(p)}", f"https://pub.example/{os.path.basename(p)}"),
                                fallback_fn=lambda t, out, length: tone_loop(out, 60), redo=redo, note=note, episode_id="ep-1")
        finally:
            sfx.download = orig
        return res, sent

    def test_another_videos_loop_of_the_same_mood_is_never_used(self):
        # 13 Dec 2026: every horror video got the first "suspense" loop ever made
        lib = {"suspense": [{"id": "snd-other", "r2_url": "https://pub.example/o.mp3", "here": True, "prompt": "another video's prompt"}]}
        res, sent = self.run_loops(lib)
        self.assertEqual(res["T1"]["source"], "elevenlabs")
        self.assertEqual(len(sent), 2)

    def test_the_library_first_then_a_new_loop_with_its_cost(self):
        same = mc.loop_prompt(self.TRACKS["tracks"][0], seed="ep-1")           # this video's own loop, from an earlier round
        lib = {"suspense": [{"id": "snd-old", "r2_url": "https://pub.example/old.mp3", "here": True, "prompt": same}]}
        res, sent = self.run_loops(lib)
        self.assertEqual((res["T1"]["source"], res["T1"]["sound_id"]), ("library", "snd-old"))
        self.assertEqual(res["T2"]["source"], "elevenlabs")
        self.assertEqual(res["T2"]["credits"], 1800)                     # the account's credits before and after
        self.assertTrue(res["T2"]["credits_measured"])
        self.assertEqual(len(sent), 1)                                    # one ElevenLabs call: only the mood without a loop
        self.assertEqual((sent[0]["model_id"], sent[0]["music_length_ms"], sent[0]["force_instrumental"]), ("music_v2_5", 60000, True))
        adds = [a for t, a in self.calls if t == "add_music_loop"]
        self.assertEqual([(a["mood"], a["channel_id"], a["credits"]) for a in adds], [("heart_touching", "ch-1", 1800)])

    def test_elevenlabs_fails_the_mood_is_composed_with_code_never_silent(self):
        res, _ = self.run_loops({}, fail=True)
        self.assertEqual({v["source"] for v in res.values()}, {"fallback"})
        self.assertIn("not enough credits", res["T1"]["why"])
        self.assertTrue(all(os.path.exists(v["file"]) for v in res.values()))

    def test_a_music_comment_redoes_only_its_mood(self):
        lib = {"suspense": [{"id": "snd-s", "r2_url": "https://x/s.mp3"}], "heart_touching": [{"id": "snd-h", "r2_url": "https://x/h.mp3"}]}
        only = {"tracks": [self.TRACKS["tracks"][1]]}
        import sfx
        orig = sfx.download
        sfx.download = lambda url, path: path
        sent = []
        try:
            res = mc.make_loops(only, "ch-1", self.d, hub_fn=self.hub(lib), post_fn=lambda q, b: (sent.append(b), (200, self.audio))[1],
                                credits_fn=lambda: 0, upload_fn=lambda p, n, e: ("ytch/sounds/x.mp3", "https://x/x.mp3"), redo="T2",
                                note="softer, more piano")
        finally:
            sfx.download = orig
        self.assertEqual(list(res), ["T2"])
        self.assertEqual(res["T2"]["source"], "elevenlabs")                # a NEW loop, not the library's
        self.assertIn("softer, more piano", sent[0]["prompt"])
        self.assertNotIn(("music_loops", {"channel_id": "ch-1", "mood": "heart_touching"}), self.calls)

    def test_notes_and_the_cue_list_for_review(self):
        music = mc.plan_cues({"scenes": [sc(1, 0, 200, "eerie"), sc(2, 200, 400, "warm tender reveal")]})
        loops = {"T1": {"source": "library", "here": True, "sound_id": "a", "credits": 0}, "T2": {"source": "elevenlabs", "credits": 1800, "credits_measured": True, "sound_id": "b"}}
        n = mc.notes(music, loops)
        # 13 Dec 2026 (Variety): a track's tempo moves a little with its story, around the mood's 70 bpm
        tempo = music["tracks"][0]["tempo"]
        self.assertTrue(62 <= tempo <= 78, tempo)
        self.assertEqual(n[0], f"Music: 0:00–3:20 suspense ({tempo} bpm, low) · the channel's loop")
        self.assertIn("new ElevenLabs loop, 1800 credits", n[1])
        cl = mc.cue_list(music, loops)
        self.assertEqual([t["source"] for t in cl["tracks"]], ["library", "elevenlabs"])
        self.assertEqual(cl["cues"][1]["track"], "T2")


if __name__ == "__main__":
    unittest.main()


class Variety(unittest.TestCase):
    """13 Dec 2026: two videos of the same mood are not scored alike."""

    def plan(self, words):
        return {"scenes": [{"id": "S1", "start_s": 0, "end_s": 120, "energy": 3, "music_cue": "eerie suspense", "story_reason": words}]}

    def test_different_stories_pick_different_palettes(self):
        picks = {mc.plan_cues(self.plan(f"story {i}"))["tracks"][0]["instruments"] for i in range(12)}
        self.assertGreater(len(picks), 1)

    def test_the_same_story_always_gets_the_same_palette(self):
        a = mc.plan_cues(self.plan("a farm at night"))["tracks"][0]
        b = mc.plan_cues(self.plan("a farm at night"))["tracks"][0]
        self.assertEqual(a, b)

    def test_a_tracks_style_leads_the_prompt(self):
        tr = {"id": "T1", "mood": "suspense", "tempo": 70, "style": "a lonely 1950s farm at night: harmonica and bowed saw"}
        p = mc.loop_prompt(tr, seed="x")
        self.assertIn("harmonica and bowed saw", p)

    def test_a_sample_bed_is_one_piece_not_a_loop(self):
        sent = []
        res = mc.story_bed("tense, eerie", os.devnull, 31.5, style="corn field at dusk", feel="low drone",
                           seed="s1", post_fn=lambda q, b: (sent.append(b), (200, b"x"))[1])
        self.assertEqual(sent[0]["music_length_ms"], 31500)
        self.assertNotIn("loopable", sent[0]["prompt"])
        self.assertIn("corn field at dusk", sent[0]["prompt"])
        self.assertEqual(res["mood"], "suspense")
