"""Tests for tools/mixdown.py and tools/measure.py audio and render modes.

Skipped when numpy, scipy, soundfile or ffmpeg is missing (setup.sh installs
them in the cloud). The signals are made here: a speech-like voice (voiced
syllables with pauses), a harsh SFX (full-band noise burst) and a clean
designed SFX (a soft band-limited whoosh).
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    import numpy as np
    import scipy  # noqa: F401
    import soundfile as sf
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

SR = 44100


def voice(seconds=12.0, seed=1):
    """Syllables of a 140 Hz harmonic tone, 0.25 s each, in 2 s phrases with 0.8 s pauses."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    tone = sum(np.sin(2 * np.pi * 140 * h * t) / h for h in range(1, 12))
    syl = (np.sin(np.pi * ((t % 0.25) / 0.25)) ** 2)
    phrase = ((t % 2.8) < 2.0).astype(float)
    x = tone * syl * phrase * (0.9 + 0.1 * rng.random(len(t)))
    return 0.12 * x / np.abs(x).max()


def harsh(seconds=0.6, seed=2):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    return 0.9 * rng.uniform(-1, 1, n) * np.exp(-np.arange(n) / SR * 4)


def whoosh(seconds=0.8, seed=3):
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    x = sosfilt(butter(2, [300, 2500], "band", fs=SR, output="sos"), rng.standard_normal(n))
    return 0.3 * x * np.sin(np.pi * t / seconds) ** 2


def wav(d, name, x):
    p = os.path.join(d, name)
    sf.write(p, np.asarray(x, dtype=np.float32), SR, subtype="FLOAT")
    return p


def measure(*argv):
    import measure as m
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "r.json")
        with redirect_stdout(io.StringIO()):
            code = m.main(list(argv) + ["--json", out])
        with open(out) as f:
            return code, json.load(f)


def gate(rep, name):
    return next(g for g in rep["gates"] if g["name"] == name)


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Sound(unittest.TestCase):
    def test_process_tames_a_harsh_sound(self):
        import mixdown
        with tempfile.TemporaryDirectory() as d:
            src = wav(d, "raw.wav", np.concatenate([np.zeros(SR // 2), harsh(), np.zeros(SR // 2)]))
            r = mixdown.process(src, os.path.join(d, "clean.wav"))
            x, _ = sf.read(os.path.join(d, "clean.wav"))
            after = mixdown.hf_share(np.atleast_2d(x.T).T if x.ndim == 1 else x)
        steps = " ".join(r["steps"])
        self.assertIn("trimmed", steps)
        self.assertIn("high-pass 100 Hz", steps)
        self.assertIn("low-pass", steps)
        self.assertLess(after, r["hf_share_before"] / 2)
        self.assertLess(r["duration_s"], 1.2)        # the half seconds of silence are gone

    def test_raw_harsh_sfx_on_top_of_the_voice_fails(self):
        with tempfile.TemporaryDirectory() as d:
            vo = voice()
            sfx = np.zeros_like(vo)
            for at in (1.0, 4.0, 7.0):
                i = int(at * SR)
                h = harsh()
                sfx[i:i + len(h)] += h
            mix = vo + sfx
            mix *= 10 ** (-1.5 / 20) / np.abs(mix).max()
            code, rep = measure("audio", wav(d, "mix.wav", mix), "--vo", wav(d, "vo.wav", vo), "--sfx", wav(d, "sfx.wav", sfx))
        self.assertEqual(code, 1)
        self.assertFalse(gate(rep, "sfx_under_voice")["ok"])
        self.assertFalse(gate(rep, "harsh_highs")["ok"])
        self.assertFalse(gate(rep, "loudness")["ok"])     # not mastered

    def test_processed_mixed_and_mastered_passes(self):
        import mixdown
        with tempfile.TemporaryDirectory() as d:
            vo = wav(d, "vo.wav", voice())
            raw = wav(d, "whoosh_raw.wav", whoosh())
            clean = os.path.join(d, "whoosh.wav")
            mixdown.process(raw, clean)
            cues = os.path.join(d, "cues.json")
            with open(cues, "w") as f:
                json.dump([{"file": clean, "at_s": 2.1}, {"file": clean, "at_s": 6.0}, {"file": clean, "at_s": 9.5}], f)
            music = wav(d, "music.wav", 0.2 * np.sin(2 * np.pi * 220 * np.arange(12 * SR) / SR))
            stems = os.path.join(d, "stems")
            rep_mix = mixdown.mix(vo, music, cues, os.path.join(d, "mix.wav"), stems)
            mixdown.master(os.path.join(d, "mix.wav"), os.path.join(d, "master.wav"))
            code, rep = measure("audio", os.path.join(d, "master.wav"), "--vo", os.path.join(stems, "vo.wav"),
                                "--sfx", os.path.join(stems, "sfx.wav"), "--sfx-cues", cues)
        self.assertEqual(code, 0, rep["gates"])
        for s in rep_mix["sfx"]:
            self.assertGreaterEqual(s["under_voice_db"], 6.0)

    def test_a_silent_voice_over_is_never_mixed(self):
        """Contract 24: the silent sample — music and SFX, no voice — is refused at the mix (exit 5)."""
        import mixdown
        with tempfile.TemporaryDirectory() as d:
            vo = wav(d, "vo.wav", np.zeros(SR * 6))
            music = wav(d, "music.wav", 0.2 * np.sin(2 * np.pi * 220 * np.arange(6 * SR) / SR))
            with self.assertRaises(mixdown.SilentVoice):
                mixdown.mix(vo, music, None, os.path.join(d, "mix.wav"), os.path.join(d, "stems"))
            with redirect_stdout(io.StringIO()) as out:
                code = mixdown.main(["mix", "--vo", vo, "--music", music, "--out", os.path.join(d, "mix.wav"),
                                     "--stems", os.path.join(d, "stems")])
            self.assertEqual(code, 5)
            msg = json.loads(out.getvalue())
            self.assertIn("silent", msg["error"])
            self.assertIn("No voice", msg["suggestion"])
            self.assertFalse(os.path.exists(os.path.join(d, "mix.wav")))

    def test_no_voice_mixes_music_and_sfx_only(self):
        import mixdown
        with tempfile.TemporaryDirectory() as d:
            raw = wav(d, "whoosh_raw.wav", whoosh())
            clean = os.path.join(d, "whoosh.wav")
            mixdown.process(raw, clean)
            cues = os.path.join(d, "cues.json")
            with open(cues, "w") as f:
                json.dump([{"file": clean, "at_s": 1.0}], f)
            music = wav(d, "music.wav", 0.2 * np.sin(2 * np.pi * 220 * np.arange(5 * SR) / SR))
            with redirect_stdout(io.StringIO()):
                code = mixdown.main(["mix", "--narration", "none", "--music", music, "--cues", cues,
                                     "--out", os.path.join(d, "mix.wav"), "--stems", os.path.join(d, "stems")])
            self.assertEqual(code, 0)
            x, sr = sf.read(os.path.join(d, "mix.wav"))
            self.assertAlmostEqual(len(x) / sr, 5.0, places=1)
            self.assertGreater(np.abs(x).max(), 0.01)
            vo_stem, _ = sf.read(os.path.join(d, "stems", "vo.wav"))
            self.assertEqual(float(np.abs(vo_stem).max()), 0.0)
            with self.assertRaises(SystemExit):                     # planned without --vo: a usage error
                with redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    mixdown.main(["mix", "--music", music, "--out", os.path.join(d, "m2.wav"), "--stems", os.path.join(d, "s2")])

    def test_the_elevenlabs_check_marks_field_recordings_unclean(self):
        import sfx_eleven
        rng = np.random.default_rng(4)
        field = 0.05 * rng.standard_normal(3 * SR)              # steady street noise
        field[SR:SR + len(whoosh())] += 3 * whoosh()
        designed = np.concatenate([np.zeros(SR // 2), whoosh(), np.zeros(SR)])
        self.assertFalse(sfx_eleven.cleanliness(field, SR)["clean"])
        self.assertTrue(sfx_eleven.cleanliness(designed, SR)["clean"])
        self.assertFalse(sfx_eleven.cleanliness(harsh(), SR)["clean"])

    def test_too_many_sfx_fail_density(self):
        with tempfile.TemporaryDirectory() as d:
            vo = voice()
            cues = os.path.join(d, "cues.json")
            with open(cues, "w") as f:
                json.dump([{"at_s": 0.5 + i * 0.4} for i in range(25)], f)
            code, rep = measure("audio", wav(d, "mix.wav", vo), "--sfx-cues", cues)
        self.assertFalse(gate(rep, "sfx_density")["ok"])
        self.assertEqual(rep["measures"]["sfx_count"], 25)
        self.assertAlmostEqual(rep["measures"]["sfx_per_min"], 125.0, delta=0.5)   # 25 in a 12 s mix

    def stereo(self, d, left, right):
        p = os.path.join(d, "stereo.wav")
        sf.write(p, np.stack([left, right], axis=1).astype(np.float32), SR, subtype="FLOAT")
        return p

    def test_clean_stereo_master_near_minus_1_dbtp_is_not_clipping(self):
        # The same voice in both channels (centered), peaks at -1.2 dBFS, true peak just under -1 dBTP.
        # ffmpeg's own "-ac 1" sums the channels at -3 dB, which read this as +1.8 dBFS: thousands of false runs.
        x = voice()
        x *= 10 ** (-1.2 / 20) / np.abs(x).max()
        with tempfile.TemporaryDirectory() as d:
            code, rep = measure("audio", self.stereo(d, x, x), "--lufs", "-24")
        self.assertTrue(gate(rep, "true_peak")["ok"], gate(rep, "true_peak"))
        self.assertTrue(gate(rep, "clipping")["ok"], gate(rep, "clipping"))
        self.assertEqual(gate(rep, "clipping")["detail"], "no clipping")

    def test_truly_clipped_stereo_fails(self):
        x = np.clip(4 * voice() / np.abs(voice()).max(), -1.0, 1.0)  # driven 12 dB past full scale: flat tops
        with tempfile.TemporaryDirectory() as d:
            code, rep = measure("audio", self.stereo(d, x, x))
        self.assertEqual(code, 1)
        self.assertFalse(gate(rep, "clipping")["ok"])
        self.assertIn("runs of 3+ samples at full scale", gate(rep, "clipping")["detail"])

    def test_clipping_in_one_channel_fails(self):
        # Left clips, right is silent: the channel average peaks at 0.5, the check is per channel.
        x = np.clip(4 * voice() / np.abs(voice()).max(), -1.0, 1.0)
        with tempfile.TemporaryDirectory() as d:
            code, rep = measure("audio", self.stereo(d, x, np.zeros_like(x)))
        self.assertFalse(gate(rep, "clipping")["ok"])

    def test_stereo_is_read_as_the_channel_average(self):
        import measure as m
        x = voice(2.0)
        with tempfile.TemporaryDirectory() as d:
            p = self.stereo(d, x, 0.5 * x)
            mono = m.load_audio(p, SR)
            both = m.load_audio(p, SR, channels=True)
        self.assertEqual(both.shape, (len(x), 2))
        np.testing.assert_allclose(mono, 0.75 * x, atol=1e-6)

    def test_without_ffprobe_audio_still_reads_right(self):
        # setup.sh's fallback: imageio's ffmpeg linked alone, no ffprobe beside it.
        import measure as m
        from unittest import mock
        x = voice(2.0)
        x *= 10 ** (-1.2 / 20) / np.abs(x).max()
        with tempfile.TemporaryDirectory() as d:
            os.symlink(shutil.which("ffmpeg"), os.path.join(d, "ffmpeg"))
            lone = {"ffmpeg": os.path.join(d, "ffmpeg")}
            p = self.stereo(d, x, 0.5 * x)
            q = wav(d, "mono.wav", x)
            with mock.patch.object(m.shutil, "which", lambda name: lone.get(name)):
                np.testing.assert_allclose(m.load_audio(p, SR), 0.75 * x, atol=1e-6)
                np.testing.assert_allclose(m.load_audio(q, SR), x, atol=1e-6)
                self.assertEqual(m.load_audio(q, SR, channels=True).shape, (len(x), 1))

    def test_dead_air_at_the_end_fails(self):
        with tempfile.TemporaryDirectory() as d:
            x = np.concatenate([voice(6.0), np.zeros(4 * SR)])
            code, rep = measure("audio", wav(d, "mix.wav", x))
        self.assertFalse(gate(rep, "dead_air")["ok"])


@unittest.skipUnless(HAVE, "needs numpy and ffmpeg")
class Render(unittest.TestCase):
    def make_video(self, d):
        """6 s frozen gray, then 6 s of moving noise (320x180, 30 fps)."""
        out = os.path.join(d, "v.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y",
                        "-f", "lavfi", "-i", "color=c=gray:s=320x180:r=30:d=6",
                        "-f", "lavfi", "-i", "nullsrc=s=320x180:r=30:d=6,geq=lum='random(1)*255':cb=128:cr=128",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-pix_fmt", "yuv420p", out],
                       check=True)
        return out

    def plan(self, d, first_curve, first_energy=4):
        cam = lambda c: {"start_framing": "wide", "end_framing": "close", "move": "push in", "speed_curve": c}
        p = {"scenes": [
            {"id": "S1", "start_s": 0, "end_s": 6, "energy": first_energy, "camera": cam(first_curve), "script_line_ids": ["L001"],
             "continuity": {"from_previous": "none"}},
            {"id": "S2", "start_s": 6, "end_s": 12, "energy": 4, "camera": cam("linear"), "script_line_ids": ["L002"],
             "continuity": {"from_previous": "camera_travel"}}]}
        path = os.path.join(d, "plan.json")
        with open(path, "w") as f:
            json.dump(p, f)
        return path

    def test_frozen_shot_the_plan_did_not_ask_for(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.make_video(d)
            code, rep = measure("render", v, "--plan", self.plan(d, "ease_in_out"))
            self.assertFalse(gate(rep, "frozen")["ok"])
            self.assertIn("S1", gate(rep, "frozen")["detail"])
            code, rep = measure("render", v, "--plan", self.plan(d, "hold"))
            self.assertTrue(gate(rep, "frozen")["ok"])

    def test_cue_sheet_places_the_scenes(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.make_video(d)
            cues = os.path.join(d, "cues.csv")
            with open(cues, "w") as f:
                f.write("ID,Character,Start (s),End (s),Line\nL001,N,0.0,5.5,a\nL002,N,6.0,11.5,b\n")
            code, rep = measure("render", v, "--plan", self.plan(d, "linear"), "--cues", cues)
        self.assertEqual(rep["measures"]["scene_times_from"], "the VO cue sheet")
        self.assertIn("S2 0:06.0", " ".join(rep["measures"]["scenes"]))

    def test_energy_match_and_frozen_count(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.make_video(d)
            code, rep = measure("render", v, "--plan", self.plan(d, "ease_in_out"))   # S1: energy 4, frozen
            self.assertEqual(rep["measures"]["frozen"], 1)
            self.assertEqual(rep["measures"]["energy_match_pct"], 50.0)
            self.assertEqual(rep["measures"]["scenes_off_energy"], ["S1"])
            code, rep = measure("render", v, "--plan", self.plan(d, "hold", first_energy=1))   # a planned calm hold
            self.assertEqual(rep["measures"]["frozen"], 0)
            self.assertEqual(rep["measures"]["energy_match_pct"], 100.0)
            self.assertIsNone(rep["measures"]["text_off_word"])          # no --shots / --words: not measured


@unittest.skipUnless(HAVE, "needs numpy and ffmpeg")
class Pops(unittest.TestCase):
    """8 s at 30 fps: a box pops in at 2 s, another fades in (8 frames, eased) at 4 s, a hard cut at 6 s."""

    def video(self, d, pop=True):
        w, h, fps = 320, 180, 30
        out = os.path.join(d, "pops.mp4")
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}",
                              "-r", str(fps), "-i", "-", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "12", out],
                             stdin=subprocess.PIPE)
        for i in range(8 * fps):
            t = i / fps
            f = np.full((h, w), 60, np.uint8)
            if t >= 6:
                f[:] = 150
                f[40:140, 100:220] = 30
            else:
                if pop and t >= 2:
                    f[10:60, 10:80] = 230                         # pops in one frame
                k = min(1.0, max(0.0, (i - 4 * fps) / 8))
                k = k * k * (3 - 2 * k)                           # eased fade over 8 frames
                f[120:170, 230:310] = int(60 + k * 170)
            p.stdin.write(f.tobytes())
        p.stdin.close()
        p.wait()
        return out

    def files(self, d, cut_type):
        plan = {"scenes": [
            {"id": "S1", "start_s": 0, "end_s": 6, "energy": 2, "script_line_ids": ["L001"],
             "continuity": {"from_previous": "none"},
             "camera": {"start_framing": "wide", "end_framing": "wide", "move": "hold", "speed_curve": "hold"}},
            {"id": "S2", "start_s": 6, "end_s": 8, "energy": 3, "script_line_ids": ["L002"],
             "continuity": {"from_previous": "hard_cut", "reason": "shock"},
             "camera": {"start_framing": "wide", "end_framing": "wide", "move": "hold", "speed_curve": "hold"}}]}
        shots = {"schema": "ytch.shots/1", "chapter_id": "C1", "shots": [
            {"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 6, "transition_in": {"type": "none"}},
            {"id": "C1-02", "scene_id": "S2", "start_s": 6, "end_s": 8, "transition_in": {"type": cut_type, "frames": 0}}]}
        pp, sp = os.path.join(d, "plan.json"), os.path.join(d, "shots.json")
        for path, obj in ((pp, plan), (sp, shots)):
            with open(path, "w") as f:
                json.dump(obj, f)
        return pp, sp

    def test_a_pop_is_found_with_its_time_and_region(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d)
            pp, sp = self.files(d, "hard_cut")
            code, rep = measure("render", v, "--plan", pp, "--shots", sp)
        g = gate(rep, "pops")
        self.assertFalse(g["ok"])
        self.assertIn("1 pop(s)", g["detail"])
        self.assertIn("0:02.0", g["detail"])
        self.assertIn("top left", g["detail"])

    def test_eased_fade_and_planned_cut_are_not_pops(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d, pop=False)
            pp, sp = self.files(d, "hard_cut")
            code, rep = measure("render", v, "--plan", pp, "--shots", sp)
            self.assertTrue(gate(rep, "pops")["ok"], gate(rep, "pops")["detail"])
            code, rep = measure("render", v, "--plan", pp)              # the plan's hard cut, no shots
            self.assertTrue(gate(rep, "pops")["ok"], gate(rep, "pops")["detail"])

    def test_a_change_inside_a_planned_transition_is_not_a_pop(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d)                                           # the box at 2 s ...
            pp, _ = self.files(d, "hard_cut")
            sp = os.path.join(d, "shots_push.json")
            with open(sp, "w") as f:                                    # ... lands inside a planned 12-frame push
                json.dump({"schema": "ytch.shots/1", "chapter_id": "C1", "shots": [
                    {"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 2, "transition_in": {"type": "none"}},
                    {"id": "C1-02", "scene_id": "S1", "start_s": 2, "end_s": 6, "transition_in": {"type": "push", "frames": 12}},
                    {"id": "C1-03", "scene_id": "S2", "start_s": 6, "end_s": 8, "transition_in": {"type": "hard_cut", "frames": 0}}]}, f)
            code, rep = measure("render", v, "--plan", pp, "--shots", sp)
        self.assertTrue(gate(rep, "pops")["ok"], gate(rep, "pops")["detail"])

    def test_a_count_up_or_a_speed_ramp_window_is_not_a_pop(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d)
            pp, _ = self.files(d, "hard_cut")
            for extra in ({"texts": [{"text": "70", "at_s": 1.9, "enter": {"type": "count_up", "frames": 36}}]},
                          {"camera": {"move": "push in", "moves": [{"type": "push", "at_s": 1.5, "end_s": 2.5, "speed_curve": "ramp"}]}}):
                sp = os.path.join(d, "shots_x.json")
                shot1 = {"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 6, "transition_in": {"type": "none"}, **extra}
                with open(sp, "w") as f:
                    json.dump({"schema": "ytch.shots/1", "chapter_id": "C1", "shots": [shot1,
                        {"id": "C1-02", "scene_id": "S2", "start_s": 6, "end_s": 8, "transition_in": {"type": "hard_cut", "frames": 0}}]}, f)
                code, rep = measure("render", v, "--plan", pp, "--shots", sp)
                self.assertTrue(gate(rep, "pops")["ok"], gate(rep, "pops")["detail"])

    def test_a_thin_object_moving_steadily_is_not_a_pop(self):
        """A tracking shot: a thin dark post slides across a light wall, 9 px a frame."""
        with tempfile.TemporaryDirectory() as d:
            w, h, fps = 320, 180, 30
            v = os.path.join(d, "track.mp4")
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}",
                                  "-r", str(fps), "-i", "-", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "12", v],
                                 stdin=subprocess.PIPE)
            for i in range(4 * fps):
                f = np.full((h, w), 200, np.uint8)
                x = 300 - (i * 9) % 340
                f[:, max(0, x):max(0, x + 6)] = 20
                p.stdin.write(f.tobytes())
            p.stdin.close()
            p.wait()
            import measure as measure_mod
            self.assertEqual(measure_mod.find_pops(v, w=192, h=108), [])

    def test_text_on_its_spoken_word(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d, pop=False)
            pp, _ = self.files(d, "hard_cut")
            words = os.path.join(d, "words.json")
            with open(words, "w") as f:
                json.dump({"L001": {"at": 1.0, "words": [{"text": "Seventy", "start": 1.0, "end": 1.4},
                                                         {"text": "lamps", "start": 1.4, "end": 1.8}]}}, f)
            for at, ok in ((1.1, True), (1.6, False)):
                sp = os.path.join(d, "shots_t.json")
                with open(sp, "w") as f:
                    json.dump({"schema": "ytch.shots/1", "chapter_id": "C1", "shots": [
                        {"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 6, "transition_in": {"type": "none"},
                         "texts": [{"text": "SEVENTY LAMPS", "at_s": at, "enter": {"type": "fade", "frames": 8, "easing": "ease_out"}}]},
                        {"id": "C1-02", "scene_id": "S2", "start_s": 6, "end_s": 8, "transition_in": {"type": "hard_cut", "frames": 0}}]}, f)
                code, rep = measure("render", v, "--plan", pp, "--shots", sp, "--words", words)
                self.assertEqual(gate(rep, "text_on_word")["ok"], ok, gate(rep, "text_on_word")["detail"])
                self.assertEqual(rep["measures"]["text_off_word"], 0 if ok else 1)

    def test_a_cut_no_shot_plans_is_a_pop(self):
        with tempfile.TemporaryDirectory() as d:
            v = self.video(d, pop=False)
            pp, sp = self.files(d, "camera_travel")
            code, rep = measure("render", v, "--plan", pp, "--shots", sp)
        self.assertFalse(gate(rep, "pops")["ok"])
        self.assertIn("whole frame", gate(rep, "pops")["detail"])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE, "needs numpy and ffmpeg")
class Photosensitivity(unittest.TestCase):
    """The render gate: more than 3 large or saturated-red flashes in any second fails (WCAG 2.3.1)."""

    def clip(self, d, name, frame, secs=4, w=320, h=180, fps=30):
        out = os.path.join(d, name)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                              "-r", str(fps), "-i", "-", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "14", out],
                             stdin=subprocess.PIPE)
        for i in range(secs * fps):
            p.stdin.write(np.asarray(frame(i, i / fps, w, h), dtype=np.uint8).tobytes())
        p.stdin.close()
        p.wait()
        return out

    @staticmethod
    def strobe(i, t, w, h):                       # the whole frame white / dark at 5 Hz: 5 flashes a second
        return np.full((h, w, 3), 255 if (i // 3) % 2 else 20)

    @staticmethod
    def normal(i, t, w, h):                       # a bright box slides across, a slow brightness pulse, a cut at 2 s
        f = np.full((h, w, 3), 40.0 if t < 2 else 150.0)
        x = int((t / 4) * (w - 60))
        f[60:120, x:x + 60] = 230
        return f + 20 * np.sin(t)

    @staticmethod
    def red(i, t, w, h):                          # saturated red / gray of the same brightness, ~4 times a second
        f = np.full((h, w, 3), 100.0)
        if (i // 4) % 2:
            f[:] = (200, 0, 0)
        return f

    @staticmethod
    def corner(i, t, w, h):                       # a strobing patch on 1 % of the frame: not a large flash
        f = np.full((h, w, 3), 40.0)
        if (i // 3) % 2:
            f[0:18, 0:32] = 255
        return f

    def plan(self, d):
        p = {"scenes": [{"id": "S1", "start_s": 0, "end_s": 4, "energy": 3, "script_line_ids": ["L001"],
                         "camera": {"start_framing": "wide", "end_framing": "wide", "move": "hold", "speed_curve": "hold"},
                         "continuity": {"from_previous": "none"}}]}
        path = os.path.join(d, "plan.json")
        with open(path, "w") as f:
            json.dump(p, f)
        return path

    def test_a_strobing_clip_fails_and_a_normal_one_passes(self):
        with tempfile.TemporaryDirectory() as d:
            code, rep = measure("render", self.clip(d, "strobe.mp4", self.strobe), "--plan", self.plan(d))
            g = gate(rep, "photosensitivity")
            self.assertFalse(g["ok"])
            self.assertEqual(code, 1)
            self.assertIn("large flashes in a second", g["detail"])
            self.assertIn("soft pulse", g["detail"])
            self.assertGreaterEqual(rep["measures"]["flashes_max_per_s"], 4)
            code, rep = measure("render", self.clip(d, "normal.mp4", self.normal), "--plan", self.plan(d))
            self.assertTrue(gate(rep, "photosensitivity")["ok"], gate(rep, "photosensitivity"))
            self.assertLessEqual(rep["measures"]["flashes_max_per_s"], 3)

    def test_saturated_red_flashes_count_even_at_the_same_brightness(self):
        import measure as m
        with tempfile.TemporaryDirectory() as d:
            r = m.find_flashes(self.clip(d, "red.mp4", self.red))
        self.assertGreater(r["max"], 3)
        self.assertEqual({w[2] for w in r["windows"]}, {"red"})               # not a luminance flash

    def test_a_small_flashing_patch_is_not_a_large_flash(self):
        import measure as m
        with tempfile.TemporaryDirectory() as d:
            r = m.find_flashes(self.clip(d, "corner.mp4", self.corner))
        self.assertEqual((r["max"], r["windows"]), (0, []))
