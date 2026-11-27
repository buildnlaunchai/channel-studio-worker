"""Hub batch 5, phase 4: no quiet character (tools/vo_level.py, tools/reference.py join_wav).

From DIT "The Lost Hour" V2: Director Grave's lines were about 15 dB quieter than everyone else's. Every line is now
measured (BS.1770 integrated loudness) and brought to the narrator's loudness before the mix, true-peak safe."""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mixdown  # noqa: E402
import reference  # noqa: E402
import vo_level  # noqa: E402

SR = mixdown.SR


def speechy(seconds, level_db, seed, bright=False):
    """A line of word-like bursts (band-limited noise, syllable rhythm) at about `level_db` dBFS RMS, stereo."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    hi = 5000 if bright else 3200
    x = sosfilt(butter(2, [180, hi], "band", fs=SR, output="sos"), rng.standard_normal(n))
    t = np.arange(n) / SR
    env = np.clip(np.sin(2 * np.pi * 3.3 * t + rng.uniform(0, 6)), 0, None) ** 0.7     # words and gaps
    x *= env
    x *= 10 ** (level_db / 20) / max(1e-9, float(np.sqrt(np.mean(x * x))))
    return np.stack([x, x], axis=1)


class Loudness(unittest.TestCase):
    def test_bs1770_reads_a_sine_right(self):
        t = np.arange(SR * 3) / SR
        x = 0.1 * np.sin(2 * np.pi * 997 * t)                   # -20 dBFS peak, one channel: -23.01 LUFS
        self.assertAlmostEqual(vo_level.lufs(x, SR), -23.01, delta=0.15)
        st = np.stack([x, x], axis=1)                          # the same in both channels: +3 dB
        self.assertAlmostEqual(vo_level.lufs(st, SR), -20.0, delta=0.15)
        self.assertEqual(vo_level.lufs(np.zeros(SR), SR), float("-inf"))
        short = vo_level.lufs(x[: int(0.2 * SR)], SR)             # shorter than a 400 ms block: measured whole
        self.assertAlmostEqual(short, -23.01, delta=0.3)

    def test_true_peak_sees_between_the_samples(self):
        t = np.arange(SR) / SR
        x = 0.9 * np.sin(2 * np.pi * (SR / 4) * t + np.pi / 4)  # samples at ±0.636, the wave peaks at 0.9
        self.assertLess(20 * math.log10(np.max(np.abs(x))), -3.5)
        self.assertGreater(vo_level.true_peak_db(x, SR), -1.5)


class QuietCharacter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def lines(self, quiet_db=-15.0):
        """Narrator lines and Director Grave's lines (a different voice model: 15 dB down), as the V2 render had them."""
        spec = [("L1", "Narrator", -20, 2.4), ("L2", "Grave", -20 + quiet_db, 1.8), ("L3", "Narrator", -20.5, 2.0),
                ("L4", "Maya", -18, 1.6), ("L5", "Grave", -20 + quiet_db, 2.2), ("L6", "Narrator", -19.5, 2.6)]
        clips, t = [], 0.0
        for i, (lid, who, lev, dur) in enumerate(spec):
            path = os.path.join(self.tmp, f"{lid}.wav")
            sf.write(path, speechy(dur, lev, seed=i, bright=who == "Maya").astype(np.float32), SR, subtype="FLOAT")
            clips.append({"line_id": lid, "speaker": who, "duration_s": dur, "file": path, "words": []})
        return clips

    def test_a_quiet_voice_is_brought_up_to_the_narrator(self):
        clips = self.lines()
        tl = reference.assemble(clips, gap_s=0.25)
        raw = {c["line_id"]: vo_level.lufs(mixdown.load(c["file"]), SR) for c in clips}
        self.assertLess(raw["L2"], raw["L1"] - 12)                       # the input really is ~15 dB quiet
        res = reference.join_wav(tl, os.path.join(self.tmp, "vo.wav"))
        rep = res["levels"]
        self.assertEqual(rep["narrator"], "Narrator")
        stem = mixdown.load(res["file"])
        got = {}
        for ln in tl["lines"]:
            a, b = int(ln["start_s"] * SR), int(ln["end_s"] * SR)
            got[ln["line_id"]] = vo_level.lufs(stem[a:b], SR)
        target = rep["target_lufs"]
        for lid, v in got.items():
            self.assertAlmostEqual(v, target, delta=0.6, msg=f"{lid}: {v:.2f} LUFS vs the narrator's {target}")
        med, gap = vo_level.speaker_spread(rep)
        self.assertLessEqual(gap, 0.6, med)
        grave = [x for x in rep["lines"] if x["speaker"] == "Grave"]
        self.assertTrue(all(12 < x["gain_db"] < 18 for x in grave), grave)
        # every line true-peak safe
        for x in rep["lines"]:
            self.assertLessEqual(x["true_peak_db"], vo_level.TP_CEIL + 1e-6)
        self.assertLessEqual(vo_level.true_peak_db(stem, SR), vo_level.TP_CEIL + 0.05)

    def test_a_boost_that_would_clip_is_limited_never_clipped(self):
        # a narrator mastered hot and a very quiet character with sharp peaks: its boost is limited, not clipped
        x = speechy(2.0, -40, seed=9)
        x[SR // 2] = 0.2                                       # a click 14 dB above everything else
        y, info = vo_level.gain_line(x, SR, 30.0)
        self.assertTrue(info["limited"])
        self.assertLessEqual(vo_level.true_peak_db(y, SR), vo_level.TP_CEIL + 1e-6)
        self.assertLess(float(np.max(np.abs(y))), 1.0)

    def test_gains_stay_in_bounds_and_silence_is_left_alone(self):
        target, gains = vo_level.plan([{"line_id": "a", "speaker": "N", "lufs": -20.0}, {"line_id": "b", "speaker": "X", "lufs": -60.0},
                                       {"line_id": "c", "speaker": "X", "lufs": float("-inf")}], narrator="N")
        self.assertEqual(target, -20.0)
        self.assertEqual(gains["b"], vo_level.MAX_BOOST)
        self.assertEqual(gains["c"], 0.0)

    def test_the_narrator_is_named_or_the_longest_speaker(self):
        self.assertEqual(vo_level.narrator_of([{"speaker": "Grave", "duration_s": 9}, {"speaker": "Narrator", "duration_s": 1}]), "Narrator")
        self.assertEqual(vo_level.narrator_of([{"speaker": "Grave", "duration_s": 2}, {"speaker": "Mira", "duration_s": 7}, {"speaker": "Grave", "duration_s": 3}]), "Mira")

    def test_no_level_joins_as_before(self):
        clips = self.lines()
        tl = reference.assemble(clips, gap_s=0.25)
        res = reference.join_wav(tl, os.path.join(self.tmp, "raw.wav"), level=False)
        self.assertNotIn("levels", res)
        stem = mixdown.load(res["file"])
        ln = tl["lines"][1]
        seg = stem[int(ln["start_s"] * SR):int(ln["end_s"] * SR)]
        self.assertLess(vo_level.lufs(seg, SR), vo_level.lufs(stem[: int(tl["lines"][0]["end_s"] * SR)], SR) - 12)

    def test_the_cli_checks_a_timeline(self):
        clips = self.lines()
        tl = reference.assemble(clips, gap_s=0.25)
        p = os.path.join(self.tmp, "tl.json")
        with open(p, "w") as f:
            json.dump(tl, f)
        tool = os.path.join(os.path.dirname(HERE), "vo_level.py")
        r = subprocess.run([sys.executable, tool, "check", p], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
