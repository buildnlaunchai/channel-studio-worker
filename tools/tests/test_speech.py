"""Tests for tools/speech.py (worker contract 24, §3.15): a sample with planned
narration must have speech in every line of the FINAL mix — the check that
would have caught the silent sample (music and SFX, no voice-over).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    import numpy as np
    import scipy  # noqa: F401
    import soundfile as sf
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

if HAVE:
    import speech  # noqa: E402

SR = 44100


def speechy(seconds, seed=1, sr=SR):
    """Speech-like: a gliding voiced tone (harmonics of 110–170 Hz) in syllables of ~4 Hz, with short gaps."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    f0 = 140 + 30 * np.sin(2 * np.pi * 0.7 * t + rng.uniform(0, 6)) + 8 * np.sin(2 * np.pi * 5.3 * t)
    ph = 2 * np.pi * np.cumsum(f0) / sr
    x = sum(np.sin(k * ph) / k for k in range(1, 9))
    syl = 0.5 + 0.5 * np.sin(2 * np.pi * 4.1 * t + rng.uniform(0, 6))
    gaps = (np.sin(2 * np.pi * 0.45 * t) > -0.85).astype(float)       # a short pause now and then
    return 0.25 * x * syl * gaps


def music(seconds, sr=SR):
    t = np.arange(int(seconds * sr)) / sr
    chord = sum(np.sin(2 * np.pi * f * t) for f in (220.0, 277.18, 329.63, 440.0))
    return 0.08 * chord * (0.8 + 0.2 * np.sin(2 * np.pi * 0.1 * t))


def timeline(lines):
    return {"lines": [{"line_id": f"L{i + 1:03d}", "start_s": s, "end_s": e} for i, (s, e) in enumerate(lines)]}


LINES = [(0.3, 3.0), (3.3, 6.2), (6.5, 9.4)]


def place(lines, total):
    vo = np.zeros(int(total * SR))
    for i, (s, e) in enumerate(lines):
        seg = speechy(e - s, seed=i + 3)
        vo[int(s * SR):int(s * SR) + len(seg)] = seg
    return vo


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class SpeechInTheFinalMix(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.total = 10.0
        self.vo = place(LINES, self.total)
        self.music = music(self.total)
        self.tl = timeline(LINES)

    def tearDown(self):
        shutil.rmtree(self.d)

    def wav(self, name, x):
        p = os.path.join(self.d, name)
        sf.write(p, np.stack([x, x], axis=1).astype(np.float32), SR, subtype="FLOAT")
        return p

    def test_a_mix_with_its_voice_passes(self):
        mix = self.wav("mix.wav", self.vo + self.music)
        res = speech.check(mix, self.wav("vo.wav", self.vo), self.tl)
        self.assertTrue(res["ok"], res["problems"])
        self.assertEqual((res["lines"], res["lines_voiced"], res["speech_present"], res["narration"]), (3, 3, True, "planned"))
        self.assertTrue(all(r["match"] > 0.6 for r in res["results"]), res["results"])

    def test_the_silent_sample_music_and_sfx_but_no_voice_fails(self):
        clicks = np.zeros_like(self.music)
        for at in (1.0, 4.0, 7.5):
            i = int(at * SR)
            clicks[i:i + 2000] = 0.3 * np.random.default_rng(int(at)).standard_normal(2000) * np.hanning(2000)
        mix = self.wav("mix.wav", self.music + clicks)
        res = speech.check(mix, self.wav("vo.wav", self.vo), self.tl)
        self.assertFalse(res["ok"])
        self.assertEqual(res["lines_voiced"], 0)
        self.assertIn("does not carry the voice", res["problems"][0])

    def test_a_silent_vo_stem_fails_even_if_the_mix_is_loud(self):
        mix = self.wav("mix.wav", self.vo + self.music)
        res = speech.check(mix, self.wav("vo.wav", np.zeros_like(self.vo)), self.tl)
        self.assertFalse(res["speech_present"])
        self.assertIn("no speech there", res["problems"][0])

    def test_one_missing_line_is_named(self):
        vo = self.vo.copy()
        mixed_vo = vo.copy()
        mixed_vo[int(3.3 * SR):int(6.2 * SR)] = 0                      # L002 never reached the mix
        res = speech.check(self.wav("mix.wav", mixed_vo + self.music), self.wav("vo.wav", vo), self.tl)
        self.assertEqual(res["lines_voiced"], 2)
        self.assertTrue(res["problems"][0].startswith("L002"), res["problems"])

    def test_a_small_delay_like_aac_priming_still_passes(self):
        for ms in (40, -40):
            shift = int(abs(ms) / 1000 * SR)
            vo_d = np.concatenate([np.zeros(shift), self.vo])[:len(self.vo)] if ms > 0 else np.concatenate([self.vo[shift:], np.zeros(shift)])
            res = speech.check(self.wav("mix.wav", vo_d + self.music), self.wav("vo.wav", self.vo), self.tl)
            self.assertTrue(res["ok"], (ms, res["problems"]))

    def test_a_real_mp4_with_aac_passes_and_without_voice_fails(self):
        ff = ["ffmpeg", "-v", "error", "-y"]
        for name, audio, want in (("with.mp4", self.vo + self.music, True), ("without.mp4", self.music, False)):
            src = self.wav(name + ".wav", audio)
            out = os.path.join(self.d, name)
            subprocess.run(ff + ["-f", "lavfi", "-i", f"color=c=black:size=160x90:rate=10:duration={self.total}", "-i", src,
                                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
            res = speech.check(out, self.wav("vo.wav", self.vo), self.tl)
            self.assertEqual(res["ok"], want, (name, res["results"]))

    def test_lines_after_the_window_are_not_counted(self):
        tl = timeline(LINES + [(31.0, 34.0)])
        res = speech.check(self.wav("mix.wav", self.vo + self.music), self.wav("vo.wav", self.vo), tl)
        self.assertEqual(res["lines"], 3)
        self.assertTrue(res["ok"])

    def test_the_cli_writes_the_qc_and_exits_1_on_silence(self):
        tlp = os.path.join(self.d, "timeline.json")
        with open(tlp, "w") as f:
            json.dump(self.tl, f)
        out = os.path.join(self.d, "speech.json")
        args = ["check", self.wav("mix.wav", self.music), "--vo", self.wav("vo.wav", self.vo), "--timeline", tlp, "--json", out]
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            code = speech.main(args)
        self.assertEqual(code, 1)
        with open(out) as f:
            self.assertFalse(json.load(f)["speech_present"])

    def test_clip_check(self):
        good = speech.clip(self.wav("line.wav", speechy(1.5)))
        self.assertTrue(good["ok"], good)
        self.assertFalse(speech.clip(self.wav("silent.wav", np.zeros(SR)))["ok"])
        short = speech.clip(self.wav("short.wav", speechy(0.2)))
        self.assertIn("only", short["problem"])

    def test_vo_has_speech(self):
        self.assertTrue(speech.vo_has_speech(np.stack([self.vo, self.vo], 1), SR)[0])
        ok, why = speech.vo_has_speech(np.zeros((SR * 3, 2)), SR)
        self.assertFalse(ok)
        self.assertIn("silent", why)


if __name__ == "__main__":
    unittest.main()
