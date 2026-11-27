"""Tests for the SFX cut and the curved fades in tools/mixdown.py process.

Hub batch 3: a one-shot is never cut mid-sound (it ends where its own tail
has died away), a riser keeps its peak at the end, a bed loops with
crossfades to cover its scene (or keeps its steadiest stretch); every sound
gets raised-cosine fades at both ends (no step, no click), beds 0.5–1.5 s;
harshness is softened and peaks limited. Skipped
without numpy, scipy, soundfile and ffmpeg.
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, sosfilt
    import mixdown
    import sfx
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

SR = 44100


def noise(seconds, lo, hi, seed):
    rng = np.random.default_rng(seed)
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), rng.standard_normal(int(seconds * SR)))


def frames_rms(m, win=0.05):
    h = int(win * SR)
    n = len(m) // h
    return np.sqrt(np.mean(m[: n * h].reshape(n, h) ** 2, axis=1))


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Fades(unittest.TestCase):
    def test_the_curves_are_smooth_no_step_or_jump_at_either_end(self):
        for n in (133, 441, 6615, 17640):                 # 3 ms, 10 ms, 150 ms, 400 ms
            up, down = mixdown.curve(n, True), mixdown.curve(n, False)
            self.assertEqual((up[0], up[-1]), (0.0, 1.0))
            self.assertEqual((down[0], down[-1]), (1.0, 0.0))
            self.assertTrue(np.all(np.diff(up) >= 0) and np.all(np.diff(down) <= 0))
            linear = 1.0 / (n - 1)
            steps = np.abs(np.diff(up))
            self.assertLess(steps[0], 0.1 * linear)                   # zero slope where it starts: no step
            self.assertLess(steps[-1], 0.1 * linear)                  # and where it ends: no kink
            self.assertLessEqual(steps.max(), np.pi / 2 * linear * 1.001)   # no jump anywhere
            self.assertGreater(steps.max(), 1.4 * linear)             # a curve, not a straight line
            np.testing.assert_allclose(down, up[::-1])

    def test_fade_lengths_follow_the_kind(self):
        for kind in ("hit", None):
            fi, fo = mixdown.fade_lengths(kind, 1.0, 0.3)
            self.assertTrue(0.006 <= fi <= 0.015, kind)               # keeps the punch, never a click
            self.assertTrue(0.15 <= fo <= 0.8, kind)                  # batch 3: a real ease out
        fi, _ = mixdown.fade_lengths("hit", 1.0, 0.3, cut_start=True)
        self.assertGreaterEqual(fi, 0.015)                            # a cut start always fades in
        for kind in ("whoosh", "riser"):
            for dur in (0.5, 1.0, 3.0, 10.0):
                fi, fo = mixdown.fade_lengths(kind, dur, 0.2)
                self.assertTrue(0.03 <= fi <= 0.15, (kind, dur, fi))
                self.assertTrue(0.08 <= fo <= 0.8, (kind, dur, fo))
        for dur in (4.0, 10.0, 60.0):                                 # a bed eases in and out over 0.5–1.5 s
            fi, fo = mixdown.fade_lengths("ambience", dur)
            self.assertTrue(0.5 <= fi <= 1.5 and 0.5 <= fo <= 1.5, (dur, fi, fo))
        self.assertGreater(mixdown.fade_lengths("ambience", 4.0)[1], mixdown.fade_lengths("hit", 0.5, 0.05)[1])
        self.assertGreater(mixdown.fade_lengths("hit", 2.0, 0.6)[1], mixdown.fade_lengths("hit", 0.5, 0.05)[1])


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Cuts(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_process(self, name, x, length_s, kind, **kw):
        src = os.path.join(self.d, name + ".wav")
        sf.write(src, np.stack([x, x], axis=1).astype(np.float32), SR, subtype="FLOAT")
        res = mixdown.process(src, os.path.join(self.d, name + "-out.wav"), length_s=length_s, kind=kind, **kw)
        y, _ = sf.read(res["file"])
        return res, y.mean(axis=1)

    def assert_smooth(self, res, m, fade_in_min_ms, fade_out=(80, 800)):
        peak = np.abs(m).max()
        self.assertEqual((m[0], m[-1]), (0.0, 0.0))                                  # starts and ends at silence
        self.assertLess(np.sqrt(np.mean(m[: int(0.001 * SR)] ** 2)), 0.05 * peak)    # no click in
        self.assertLess(np.sqrt(np.mean(m[-int(0.005 * SR):] ** 2)), 0.02 * peak)    # no click out
        self.assertLess(np.abs(np.diff(m)).max(), 0.6 * peak)                        # no hard edge anywhere
        self.assertGreaterEqual(res["fade_in_ms"], fade_in_min_ms)
        self.assertTrue(fade_out[0] <= res["fade_out_ms"] <= fade_out[1], res["fade_out_ms"])

    def test_a_long_whoosh_plays_its_natural_tail_never_cut_at_the_cue(self):
        # batch 3: "cut off abruptly mid-sound" — a one-shot ends only where its own tail has died away
        t = np.arange(int(6 * SR)) / SR
        x = 0.5 * noise(6, 400, 3000, 1) * np.exp(-((t - 2.0) / 1.0) ** 2)
        res, m = self.run_process("whoosh", x, 0.8, "whoosh")
        self.assertIsNone(res["cut"])
        self.assertGreaterEqual(res["end_s"], 3.9)                                   # -40 dB is ~2.15 s after the peak
        self.assertGreaterEqual(res["duration_s"], res["end_s"] - res["start_s"] - 0.01)   # + the room's tail
        self.assertTrue(30 <= res["fade_in_ms"] <= 150)
        r = frames_rms(m)
        self.assertLess(20 * np.log10(r[-3:].max() / r.max()), -30)                 # already quiet at its end
        self.assert_smooth(res, m, 30)

    def test_a_ringing_sound_is_kept_to_its_end(self):
        t = np.arange(int(3 * SR)) / SR
        x = 0.5 * np.sin(2 * np.pi * 660 * t) * np.exp(-t * 1.2)                     # rings out slowly
        res, m = self.run_process("bell", x, 0.5, "hit")
        self.assertGreaterEqual(res["duration_s"], 2.9)                              # never cut: it rings to the end
        self.assert_smooth(res, m, 6)

    def test_a_5_s_riser_keeps_its_peak_at_the_end(self):
        t = np.arange(int(5 * SR)) / SR
        n = noise(5, 300, 4000, 2)
        x = 0.5 * n * np.where(t < 4.6, (t / 4.6) ** 3, np.exp(-(t - 4.6) * 25))
        res, m = self.run_process("riser", x, 1.5, "riser")
        self.assertEqual(res["cut"], "peak_end")
        self.assertTrue(1.2 <= res["duration_s"] <= 1.8, res["duration_s"])
        self.assertGreater(res["start_s"], 2.5)                                     # cut from the start
        self.assertGreaterEqual(res["end_s"], 4.6)                                  # the peak is kept
        r = frames_rms(m)
        self.assertGreaterEqual(np.argmax(r) / len(r), 0.7)                         # and lands at the end
        self.assert_smooth(res, m, 30)

    def test_an_ambience_cut_is_steady_with_smooth_fades(self):
        t = np.arange(int(20 * SR)) / SR
        x = 0.2 * noise(20, 200, 2000, 3) * (1 + 0.1 * np.sin(2 * np.pi * 0.3 * t))
        x[: int(2 * SR)] *= np.linspace(0, 1, int(2 * SR))                          # a slow start in the file
        x[int(7 * SR): int(7.05 * SR)] += 0.8 * np.sin(2 * np.pi * 900 * t[: int(0.05 * SR)])   # a knock
        res, m = self.run_process("amb", x, 3.0, "ambience")
        self.assertEqual(res["cut"], "steady")
        self.assertAlmostEqual(res["duration_s"], 3.0, delta=0.05)
        self.assertTrue(res["start_s"] >= 2.0 and (res["start_s"] > 7.05 or res["end_s"] < 7.0), res)
        self.assertTrue(res["fade_in_ms"] >= 500 and res["fade_out_ms"] >= 500)    # a bed eases in and out
        self.assert_smooth(res, m, 500, (500, 1500))
        mid = frames_rms(m[int(0.95 * SR): -int(0.95 * SR)])
        self.assertLess(20 * np.log10(mid.max() / mid.min()), 3.0)                  # steady inside the fades

    def test_a_short_bed_loops_with_crossfades_to_cover_the_whole_scene(self):
        x = 0.2 * noise(5, 300, 2500, 5)
        res, m = self.run_process("rain", x, 17.0, "ambience", muffled=True)
        self.assertEqual(res["cut"], "loop")
        self.assertGreaterEqual(res["loops"], 3)
        self.assertAlmostEqual(res["duration_s"], 17.0, delta=0.02)                 # covers the scene
        self.assertTrue(res["muffled"])
        self.assert_smooth(res, m, 500, (500, 1500))
        mid = frames_rms(m[int(1.6 * SR): -int(1.6 * SR)], 0.4)
        self.assertLess(20 * np.log10(mid.max() / mid.min()), 3.0)                  # no gap or dip at the seams
        spec = np.abs(np.fft.rfft(m)) ** 2
        f = np.fft.rfftfreq(len(m), 1 / SR)
        self.assertLess(spec[f > 5000].sum() / spec.sum(), 0.02)                    # muffled: behind a window

    def test_harshness_is_softened_and_peaks_limited(self):
        t = np.arange(int(1.5 * SR)) / SR
        x = 0.9 * noise(1.5, 4000, 12000, 6) * np.exp(-t * 3)                       # bright and loud
        res, m = self.run_process("harsh", x, 1.0, "hit")
        self.assertLessEqual(np.abs(m).max(), 10 ** (-3 / 20) + 1e-6)               # the limiter: ≤ -3 dBFS
        self.assertTrue(any("high shelf" in s for s in res["steps"]))
        self.assertLess(mixdown.hf_share(np.stack([m, m], axis=1)), mixdown.hf_share(np.stack([x, x], axis=1)))

    def test_a_hit_keeps_its_onset_and_tail_and_ends_between_hits(self):
        t = np.arange(int(4 * SR)) / SR
        x = np.zeros_like(t)
        for at in np.arange(0.5, 4.0, 0.25):                                        # a hit every 250 ms
            k = t >= at
            x[k] += 0.6 * np.exp(-(t[k] - at) * 60) * np.sin(2 * np.pi * 180 * (t[k] - at))
        res, m = self.run_process("hits", x, 0.6, "hit")
        self.assertTrue(0.48 <= res["start_s"] <= 0.5, res["start_s"])              # just before the first onset
        self.assertTrue(6 <= res["fade_in_ms"] <= 15)                               # keeps the punch
        r = frames_rms(m, 0.01)
        self.assertGreaterEqual(r[:4].max(), 0.8 * r.max())                         # the first punch is kept whole
        phase = (res["end_s"] - 0.5) % 0.25
        self.assertTrue(0.12 <= phase <= 0.245, phase)                              # in a quiet gap, never in a hit
        self.assertGreaterEqual(res["end_s"] - res["start_s"], 0.6)
        self.assert_smooth(res, m, 6)

    def test_a_short_sound_is_not_cut_but_still_fades_both_ends(self):
        t = np.arange(int(0.5 * SR)) / SR
        x = 0.5 * np.sin(2 * np.pi * 440 * t)                                       # a hard start and end
        res, m = self.run_process("short", x, 0.6, "hit")
        self.assertIsNone(res["cut"])
        self.assertEqual(res["start_s"], 0.0)
        self.assertEqual((m[0], m[-1]), (0.0, 0.0))
        self.assertLess(np.sqrt(np.mean(m[: int(0.001 * SR)] ** 2)), 0.1 * np.abs(m).max())

    def test_sfx_process_keeps_a_long_library_sound_whole_to_its_tail(self):
        t = np.arange(int(6 * SR)) / SR
        x = 0.5 * noise(6, 400, 3000, 4) * np.exp(-((t - 2.0) / 1.0) ** 2)
        src = os.path.join(self.d, "lib.wav")
        sf.write(src, np.stack([x, x], axis=1).astype(np.float32), SR, subtype="FLOAT")
        cue = {"scene_id": "S2", "at_s": 10.0, "cue": "the receipt flies off", "name": "soft paper whoosh",
               "category": "whoosh", "length_s": 0.8, "max_s": 1.2}
        res = sfx.process(src, os.path.join(self.d, "lib-out.wav"), "library", cue=cue, sound={"tags": []})
        self.assertEqual((res["cut"], res["kind"]), (None, "whoosh"))
        self.assertGreaterEqual(res["duration_s"], 3.0)

    def test_sfx_process_loops_a_rain_bed_for_its_scene_muffled(self):
        x = 0.2 * noise(9, 300, 6000, 7)
        src = os.path.join(self.d, "rain.wav")
        sf.write(src, np.stack([x, x], axis=1).astype(np.float32), SR, subtype="FLOAT")
        cue = {"scene_id": "S3", "at_s": 20.0, "until_s": 44.0, "cue": "rain outside the window", "kind": "ambience"}
        res = sfx.process(src, os.path.join(self.d, "rain-out.wav"), "elevenlabs", cue=cue)
        self.assertEqual((res["kind"], res["cut"], res["muffled"]), ("ambience", "loop", True))
        self.assertAlmostEqual(res["duration_s"], 24.0, delta=0.02)


if __name__ == "__main__":
    unittest.main()
