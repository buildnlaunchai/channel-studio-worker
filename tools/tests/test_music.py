"""Tests for tools/music.py: the music order (a request, else the composed bed;
never library music by itself, never Freesound), the trim / loop / fade math, the log_music_use list, the
mood map, and (with numpy, scipy, soundfile and ffmpeg) fitting, tempo,
composing and building a bed.

    python3 -m unittest discover -s tools/tests -v
"""
import json
import math
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import music  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
    import soundfile as sf
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

PLAN = os.path.join(HERE, "fixtures", "lamplighter", "plan.json")


class MusicOrder(unittest.TestCase):
    """Contract 17: a person's request first, else the composed bed; never library music by itself, never Freesound."""

    REQ = {"file": "work/music/request-1.mp3", "start_s": 72.0, "end_s": None, "mode": "replace",
           "sound_id": "snd-req", "request_id": "req-1", "fade_in_s": 2.0}

    def test_without_a_request_the_composed_bed_carries_the_whole_video(self):
        spec = music.bed_map(300.0, "work/music/composed.wav")
        self.assertEqual(spec["base"], {"file": "work/music/composed.wav", "composed": True})
        self.assertEqual(spec["parts"], [])
        self.assertEqual(music.music_used(300.0, spec["base"], spec["parts"]), [])   # nothing to log_music_use

    def test_a_request_goes_over_its_range_on_the_composed_bed(self):
        spec = music.bed_map(300.0, "work/music/composed.wav", [self.REQ])
        self.assertTrue(spec["base"]["composed"])
        self.assertEqual(spec["parts"][0]["request_id"], "req-1")
        used = music.music_used(300.0, spec["base"], spec["parts"])
        self.assertEqual(used, [{"sound_id": "snd-req", "ranges": [{"start_s": 72.0, "end_s": 300.0}],
                                 "request_id": "req-1"}])

    def test_never_library_music_by_itself(self):
        self.assertFalse(hasattr(music, "pick") or hasattr(music, "choose_music"))
        lib = {"length_s": 300, "base": {"file": "lib.mp3", "sound_id": "snd-lib"}, "parts": []}
        self.assertTrue(music.map_problems(lib))
        part = {"length_s": 300, "base": {"file": "bed.wav"},
                "parts": [{"start_s": 0, "end_s": 50, "file": "lib.mp3", "sound_id": "snd-lib"}]}
        self.assertTrue(music.map_problems(part))
        with self.assertRaises(SystemExit):
            music.build(part, "/nonexistent/out.wav")
        with self.assertRaises(ValueError):
            music.bed_map(300.0, "bed.wav", [{"file": "lib.mp3", "start_s": 0, "sound_id": "snd-lib"}])

    def test_never_freesound_music(self):
        fs = {"length_s": 300, "base": {"file": "bed.wav"},
              "parts": [{"start_s": 0, "end_s": 50, "file": "work/fs/freesound-123.mp3", "request_id": "r", "source": "freesound"}]}
        self.assertTrue(any("Freesound" in p for p in music.map_problems(fs)))
        self.assertEqual(music.map_problems({"length_s": 1, "base": {"file": "bed.wav"},
                                             "parts": [dict(self.REQ)]}), [])


class FitMath(unittest.TestCase):
    def covers(self, segs, target):
        self.assertAlmostEqual(segs[0][2], 0.0)
        for (a, b, d), (_, _, d2) in zip(segs, segs[1:]):
            self.assertAlmostEqual(d + (b - a), d2)
        a, b, d = segs[-1]
        self.assertAlmostEqual(d + (b - a), target)

    def test_a_long_enough_source_is_trimmed_from_its_start(self):
        self.assertEqual(music.fit_segments(180.0, 42.5, bpm=96), [(0.0, 42.5, 0.0)])

    def test_a_short_source_loops_on_bar_lines(self):
        segs = music.fit_segments(10.0, 25.0, bpm=120, offset=0.5)     # bar = 2 s, downbeat at 0.5 s
        self.covers(segs, 25.0)
        self.assertEqual(segs[0], (0.0, 8.5, 0.0))                     # the head ends on its last whole bar
        for a, b, d in segs[1:]:
            self.assertAlmostEqual(a, 0.5)                             # every loop starts on the first downbeat
            self.assertAlmostEqual((d - 0.5) / 2.0, round((d - 0.5) / 2.0))   # and lands on the video's bar grid

    def test_offset_beyond_one_bar_is_folded(self):
        self.assertEqual(music.fit_segments(10.0, 25.0, bpm=120, offset=2.5),
                         music.fit_segments(10.0, 25.0, bpm=120, offset=0.5))

    def test_without_a_tempo_the_whole_file_loops(self):
        segs = music.fit_segments(10.0, 25.0)
        self.covers(segs, 25.0)
        self.assertEqual([s[:2] for s in segs], [(0.0, 10.0), (0.0, 10.0), (0.0, 5.0)])

    def test_bad_lengths_are_refused(self):
        with self.assertRaises(ValueError):
            music.fit_segments(10.0, 0)

    def test_the_fade_out_starts_on_a_bar_line(self):
        start = music.fade_out_start(60.0, bpm=100, offset=0.3, min_fade=1.5)   # bar 2.4 s
        bars = (start - 0.3) / 2.4
        self.assertAlmostEqual(bars, round(bars))
        self.assertTrue(1.5 <= 60.0 - start < 1.5 + 2.4)
        self.assertAlmostEqual(music.fade_out_start(60.0, min_fade=2.0), 58.0)
        self.assertEqual(music.fade_out_start(1.0, bpm=100, min_fade=1.5), 0.0)

    def test_equal_power_fades(self):
        for u in (0, 0.1, 0.25, 0.5, 0.9, 1):
            self.assertAlmostEqual(music.equal_power(u) ** 2 + music.equal_power(u, False) ** 2, 1.0)
        self.assertEqual((music.equal_power(0), music.equal_power(1, False)), (0.0, math.cos(math.pi / 2)))
        self.assertEqual(music.equal_power(2), 1.0)

    def test_bar_grid(self):
        self.assertAlmostEqual(music.bar_seconds(120), 2.0)
        self.assertAlmostEqual(music.bar_seconds(90, 3), 2.0)
        self.assertAlmostEqual(music.snap_down(7.9, 2.0, 0.5), 6.5)
        self.assertAlmostEqual(music.snap_down(8.5, 2.0, 0.5), 8.5)


class MusicUsed(unittest.TestCase):
    def test_replace_takes_the_range_from_the_music_under_it(self):
        used = music.music_used(300, {"sound_id": "A"},
                                [{"start_s": 42.1, "end_s": None, "sound_id": "B", "request_id": "R1", "mode": "replace"}])
        self.assertEqual(used, [{"sound_id": "A", "ranges": [{"start_s": 0.0, "end_s": 42.1}]},
                                {"sound_id": "B", "ranges": [{"start_s": 42.1, "end_s": 300.0}], "request_id": "R1"}])

    def test_add_leaves_the_music_under_it(self):
        used = music.music_used(300, {"sound_id": "A"}, [{"start_s": 60, "end_s": 90, "sound_id": "B", "mode": "add"}])
        self.assertEqual(used[0]["ranges"], [{"start_s": 0.0, "end_s": 300.0}])

    def test_one_item_per_sound_and_composed_music_is_not_logged(self):
        used = music.music_used(200, None, [
            {"start_s": 0, "end_s": 50, "sound_id": "A"}, {"start_s": 50, "end_s": 120, "file": "composed.wav"},
            {"start_s": 120, "end_s": 200, "sound_id": "A"}])
        self.assertEqual(used, [{"sound_id": "A", "ranges": [{"start_s": 0.0, "end_s": 50.0},
                                                             {"start_s": 120.0, "end_s": 200.0}]}])
        self.assertEqual(music.music_used(100, {"file": "composed.wav"}, []), [])

    def test_subtract_range(self):
        self.assertEqual(music.subtract_range([(0, 10), (20, 30)], 5, 25), [(0, 5), (25, 30)])
        self.assertEqual(music.subtract_range([(0, 10)], 0, 10), [])


class MoodMap(unittest.TestCase):
    def test_cue_words_choose_the_mood(self):
        self.assertEqual(music.mood_for("tension rising, low pulse"), "tense")
        self.assertEqual(music.mood_for("warm theme returns, full", 4), "hopeful")
        self.assertEqual(music.mood_for("tender, a little sad"), "sad")
        self.assertEqual(music.mood_for("", 4), "curious")
        self.assertEqual(music.mood_for(None, 1), "calm")

    def test_every_mood_is_a_real_progression(self):
        for name, m in music.MOODS.items():
            self.assertEqual(len(m["prog"]), 4, name)
            for root, q in m["prog"]:
                self.assertIn(q, music.QUALITY)
                self.assertTrue(0 <= root < 12)

    def test_voice_leading_moves_little(self):
        c = music.voice_lead(None, [0, 4, 7])
        am = music.voice_lead(c, [9, 0, 4])
        self.assertTrue(all(55 <= n <= 78 for n in c + am))
        self.assertLessEqual(sum(abs(a - b) for a, b in zip(c, am)), 5)
        self.assertEqual({n % 12 for n in am}, {9, 0, 4})

    def test_plan_sections_follow_the_cues_and_skip_silence(self):
        with open(PLAN) as f:
            plan = json.load(f)
        sections, beats = music.plan_sections(plan, 184.0)
        cued = [s for s in plan["scenes"] if s.get("music_cue")]
        self.assertEqual(len(sections), len(cued))                     # a null cue continues the one before
        self.assertEqual(sections[0]["start"], 0.0)
        self.assertEqual(sections[0]["mood"], "tense")                 # "low pulse, single held note"
        self.assertEqual(sections[0]["energy"](1.0), 1)                # a held note thins it out
        self.assertEqual(len(beats), len(plan["beats"]))
        plan["scenes"][3]["music_cue"] = "none"
        sections2, _ = music.plan_sections(plan, 184.0)
        self.assertEqual(len(sections2), len(sections) - 1)


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Audio(unittest.TestCase):
    SR = music.SR

    def wav(self, d, name, x):
        p = os.path.join(d, name)
        sf.write(p, np.asarray(x, dtype=np.float32), self.SR, subtype="FLOAT")
        return p

    def clicks(self, seconds, bpm=100, offset=0.3):
        """A click on every beat, louder and lower on each downbeat."""
        n = int(seconds * self.SR)
        x = np.zeros(n)
        beat = 60 / bpm
        t = np.arange(int(0.03 * self.SR)) / self.SR
        k = 0
        while offset + k * beat < seconds - 0.05:
            i = int((offset + k * beat) * self.SR)
            down = k % 4 == 0
            c = np.sin(2 * np.pi * (300 if down else 1200) * t) * np.exp(-t * 120) * (0.9 if down else 0.4)
            x[i:i + len(c)] += c[:n - i]
            k += 1
        return x

    def test_tempo_and_downbeat_of_a_click_track(self):
        bpm, off, conf = music.estimate_tempo(self.clicks(24.0))
        self.assertAlmostEqual(bpm, 100, delta=2)
        bar = music.bar_seconds(bpm)
        self.assertLess(min(abs(off - 0.3), bar - abs(off - 0.3)), 0.06)
        self.assertGreater(conf, 0.25)

    def test_fit_gives_the_exact_length_with_fades(self):
        x = np.stack([self.clicks(10.0, 120, 0.5)] * 2, axis=1) + 0.05
        y = music.render_fit(x, 25.0, bpm=120, offset=0.5, fade_in=0.5, fade_out=1.5)
        self.assertEqual(len(y), int(25.0 * self.SR))
        self.assertLess(abs(y[0]).max(), 1e-6)
        self.assertLess(abs(y[-1]).max(), 1e-3)
        mid = y[int(12 * self.SR):int(13 * self.SR)]
        self.assertGreater(abs(mid).max(), 0.04)                       # the loop plays on

    def test_compose_a_short_bed(self):
        import mixdown
        plan = {"scenes": [
            {"id": "S1", "start_s": 0, "end_s": 8, "energy": 3, "music_cue": "curious, light pluck", "script_line_ids": ["L001"]},
            {"id": "S2", "start_s": 8, "end_s": 12, "energy": 4, "music_cue": "tension rising", "script_line_ids": ["L002"]},
            {"id": "S3", "start_s": 12, "end_s": 16, "energy": 2, "music_cue": "none", "script_line_ids": ["L003"]}],
            "beats": [{"at_s": 10, "type": "reveal"}]}
        y, rep = music.compose(plan, 16.0, seed=3)
        self.assertEqual(len(y), 16 * self.SR)
        self.assertAlmostEqual(20 * math.log10(abs(y).max()), -3.0, delta=0.1)
        self.assertLess(mixdown.hf_share(y), 0.12)                     # no harsh highs
        self.assertEqual([s["mood"] for s in rep["sections"]], ["curious", "tense"])
        loud = lambda a, b: float(np.sqrt((y[int(a * self.SR):int(b * self.SR)] ** 2).mean()))
        self.assertGreater(loud(1, 7), 0.02)
        self.assertLess(loud(14.5, 16), loud(1, 7) / 30)               # "none": the ring-out has died away

    def test_build_replace_and_add_parts(self):
        sr = self.SR
        t = np.arange(40 * sr) / sr
        with tempfile.TemporaryDirectory() as d:
            base = self.wav(d, "base.wav", np.stack([0.3 * np.sin(2 * np.pi * 220 * t)] * 2, axis=1))
            part = self.wav(d, "part.wav", np.stack([0.3 * np.sin(2 * np.pi * 660 * t[:12 * sr])] * 2, axis=1))
            used = os.path.join(d, "used.json")
            out = os.path.join(d, "music.wav")
            res = music.build({"length_s": 30, "base": {"file": base, "sound_id": "A", "request_id": "R0", "bpm": None},
                               "parts": [{"start_s": 10, "end_s": 20, "file": part, "mode": "replace", "bpm": None,
                                          "sound_id": "B", "request_id": "R"}]}, out, used, "ep-1")
            y, _ = sf.read(out)

            def tone(f, a, b):
                seg = y[int(a * sr):int(b * sr), 0]
                ref = np.sin(2 * np.pi * f * np.arange(len(seg)) / sr)
                return abs(np.dot(seg, ref)) / len(seg) + abs(np.dot(seg, np.cos(2 * np.pi * f * np.arange(len(seg)) / sr))) / len(seg)
            self.assertEqual(len(y), 30 * sr)
            self.assertLess(tone(220, 13, 17), 0.005)                  # replaced: the base is gone
            self.assertGreater(tone(660, 13, 17), 0.05)
            self.assertGreater(tone(220, 3, 7), 0.05)
            with open(used) as f:
                self.assertEqual(json.load(f), {"episode_id": "ep-1", "music": res["music_used"]})   # log_music_use @used
            self.assertEqual(res["music_used"][1]["request_id"], "R")
            music.build({"length_s": 30, "base": {"file": base, "bpm": None},
                         "parts": [{"start_s": 10, "end_s": 20, "file": part, "mode": "add", "under_db": 12, "bpm": None}]}, out)
            y, _ = sf.read(out)
            ratio = tone(220, 13, 17) / tone(220, 3, 7)
            self.assertAlmostEqual(20 * math.log10(ratio), -12, delta=1.5)   # add: the base stays, 12 dB lower


if __name__ == "__main__":
    unittest.main()
