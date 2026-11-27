"""Tests for tools/sfx_cache.py (worker contract 24, §3.15): one ElevenLabs
sound per planned cue, cached in R2 by its prompt hash (never paid twice),
the Sound library when ElevenLabs fails, and never a silent cue (exit 4).
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sfx_cache  # noqa: E402
import sfx_eleven as el  # noqa: E402

CUES = [{"id": "Q1", "at_s": 1.2, "name": "soft paper whoosh", "cue": "the receipt flies off", "length_s": 0.8},
        {"id": "Q2", "at_s": 4.0, "name": "coin clink", "cue": "a coin lands"},
        {"id": "Q3", "at_s": 9.5, "name": "soft paper whoosh", "cue": "the receipt flies off", "length_s": 0.8}]


class Hub:
    def __init__(self, hits=None):
        self.calls, self.hits = [], hits or {}

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "asset_cache_get":
            return {"hits": {h: self.hits[h] for h in args["hashes"] if h in self.hits}}
        if tool == "upload_url":
            return {"signedUrl": "https://r2/put", "publicUrl": "https://pub/x.wav", "key": "ytch/cache/2026-11/x.wav", "contentType": "audio/wav"}
        if tool == "asset_cache_put":
            return {"hash": args["hash"], "stored": True}
        raise AssertionError(tool)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.made, self.downloads, self.puts, self.library_asked = [], [], [], []

    def tearDown(self):
        shutil.rmtree(self.d)

    def make(self, cue):
        self.made.append(cue["name"])
        p = os.path.join(self.d, f"made-{len(self.made)}.wav")
        with open(p, "wb") as f:
            f.write(b"RIFF")
        return {"file": p, "prompt": "p", "model": el.MODEL, "duration_s": cue.get("length_s") or 1.0, "format": "wav_48000",
                "credits": 40, "tags": []}

    def fail_make(self, cue):
        raise el.explain(402, b'{"detail": {"code": "insufficient_credits", "message": "no credits"}}')

    def download(self, url, path):
        self.downloads.append(url)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(b"RIFF")
        return path

    def process(self, raw, out, source, cue=None, sound=None):
        shutil.copy(raw, out)
        return {"start_s": 0.0, "end_s": cue.get("length_s") or 1.0}

    def put(self, url, path, ctype):
        self.puts.append(ctype)

    def library(self, found=True):
        def fn(cue, min_similarity=0.08):
            self.library_asked.append(cue["id"])
            if found:
                return {"id": "snd-9", "name": "paper swish", "r2_url": "https://pub/lib.mp3", "similarity": 0.3}, None
            return None, "no ElevenLabs sound in the library matched"
        return fn

    def fill(self, hub, **kw):
        kw.setdefault("make_fn", self.make)
        return sfx_cache.fill(CUES, self.d, None, hub_fn=hub, download_fn=self.download, process_fn=self.process,
                              put_fn=self.put, **kw)


class Cache(Base):
    def test_the_hash_is_stable_and_follows_the_prompt(self):
        a = sfx_cache.plan(CUES[0])
        self.assertEqual(a, sfx_cache.plan(dict(CUES[0])))
        self.assertEqual(a[3], sfx_cache.plan(CUES[2])[3])                    # same cue words: same sound
        self.assertNotEqual(a[3], sfx_cache.plan(CUES[0], feel="dark synth world")[3])
        self.assertNotEqual(a[3], sfx_cache.plan(dict(CUES[0], length_s=3.0))[3])
        bed = sfx_cache.plan({"cue": "rain outside the window", "at_s": 0, "until_s": 12})
        self.assertEqual((bed[0], bed[1]), ("ambience", 13.0))                # a bed: its span + 1 s, as a loop
        self.assertRegex(a[3], r"^[0-9a-f]{64}$")

    def test_a_miss_is_made_once_and_kept_then_processed_for_every_cue(self):
        hub = Hub()
        res = self.fill(hub)
        self.assertEqual(len(self.made), 2)                                    # Q1 and Q3 share one sound
        self.assertEqual([c["id"] for c in res["cues"]], ["Q1", "Q2", "Q3"])
        self.assertEqual({c["source"] for c in res["cues"]}, {"elevenlabs"})
        puts = [a for t, a in hub.calls if t == "asset_cache_put"]
        self.assertEqual((len(puts), puts[0]["kind"]), (2, "sfx"))
        self.assertEqual([a["kind"] for t, a in hub.calls if t == "upload_url"], ["asset_cache", "asset_cache"])
        self.assertEqual(res["stats"]["sounds_made"], 2)
        self.assertEqual(res["stats"]["credits"], 80)
        for c in res["cues"]:
            self.assertTrue(os.path.exists(c["file"]))
            self.assertIn(c["at_s"], (1.2, 4.0, 9.5))

    def test_a_hit_costs_no_elevenlabs_call(self):
        hits = {sfx_cache.plan(c)[3]: {"r2_key": "ytch/cache/a.wav", "url": "https://pub/a.wav", "meta": {}} for c in CUES}
        res = self.fill(Hub(hits))
        self.assertEqual(self.made, [])
        self.assertEqual({c["source"] for c in res["cues"]}, {"cached"})
        self.assertEqual(res["stats"]["credits"], 0)
        self.assertEqual(len(self.downloads), 2)


class Fallback(Base):
    def test_elevenlabs_fails_then_the_library_fills_the_cue(self):
        res = self.fill(Hub(), make_fn=self.fail_make, library_fn=self.library(True))
        self.assertEqual(res["failed"], [])
        self.assertEqual({c["source"] for c in res["cues"]}, {"library"})
        self.assertEqual(res["cues"][0]["sound_id"], "snd-9")
        self.assertEqual(res["errors"][0], "not enough credits")

    def test_nothing_at_all_is_exit_4_never_silence(self):
        cues = os.path.join(self.d, "cues.json")
        with open(cues, "w") as f:
            json.dump(CUES, f)
        out, fail = io.StringIO(), os.path.join(self.d, "fail.json")
        with redirect_stdout(out):
            code = sfx_cache.main(["fill", cues, "--out-dir", self.d, "--cues-out", os.path.join(self.d, "sfx_cues.json"),
                                   "--fail-json", fail], hub_fn=Hub(), make_fn=self.fail_make, library_fn=self.library(False),
                                  download_fn=self.download, process_fn=self.process, put_fn=self.put)
        self.assertEqual(code, 4)
        with open(fail) as f:
            msg = json.load(f)
        self.assertIn("not enough credits", msg["error"])
        self.assertIn("3 cue(s)", msg["error"])
        self.assertIn("turn SFX off", msg["suggestion"])
        self.assertFalse(os.path.exists(os.path.join(self.d, "sfx_cues.json")))

    def test_the_cli_writes_the_mixer_cues_and_new_sounds(self):
        cues = os.path.join(self.d, "cues.json")
        with open(cues, "w") as f:
            json.dump({"cues": CUES}, f)
        out_cues, fill_out = os.path.join(self.d, "sfx_cues.json"), os.path.join(self.d, "fill.json")
        with redirect_stdout(io.StringIO()):
            code = sfx_cache.main(["fill", cues, "--out-dir", self.d, "--cues-out", out_cues, "--out", fill_out, "--no-cache"],
                                  hub_fn=Hub(), make_fn=self.make, download_fn=self.download, process_fn=self.process, put_fn=self.put)
        self.assertEqual(code, 0)
        with open(out_cues) as f:
            mixer = json.load(f)
        self.assertEqual([set(("id", "file", "at_s")) <= set(c) for c in mixer], [True] * 3)
        with open(fill_out) as f:
            self.assertEqual(len(json.load(f)["new_sounds"]), 2)
        import reference
        self.assertEqual(reference.silent_cues([{"id": c["id"], "at_s": c["at_s"]} for c in CUES], mixer), [])

    def test_a_cancel_stops_at_exit_3(self):
        cues = os.path.join(self.d, "cues.json")
        with open(cues, "w") as f:
            json.dump(CUES, f)

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                assert step == "sound"
                return {"stop": True, "reason": "cancelled"}
        with redirect_stdout(io.StringIO()):
            code = sfx_cache.main(["fill", cues, "--out-dir", self.d, "--cues-out", os.path.join(self.d, "c.json"), "--no-cache",
                                   "--sample", "s", "--claim", "c"], hub_fn=Hub(), make_fn=self.make, download_fn=self.download,
                                  process_fn=self.process, put_fn=self.put, progress=P)
        self.assertEqual(code, 3)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class RealProcessing(Base):
    def test_a_made_sound_is_processed_by_mixdown(self):
        import numpy as np
        import soundfile as sf

        def make(cue):
            p = os.path.join(self.d, "whoosh.wav")
            t = np.arange(int(0.9 * 44100)) / 44100
            sf.write(p, (0.3 * np.random.default_rng(1).standard_normal(len(t)) * np.sin(np.pi * t / 0.9) ** 2).astype(np.float32), 44100)
            return {"file": p, "prompt": "p", "model": el.MODEL, "duration_s": 0.9, "credits": 36}
        res = sfx_cache.fill(CUES[:1], self.d, hub_fn=Hub(), make_fn=make, put_fn=self.put, download_fn=self.download)
        x, sr = sf.read(res["cues"][0]["file"])
        self.assertLess(len(x) / sr, 1.5)                                      # cut to the cue (plus the short room tail)
        self.assertEqual(float(abs(x[0]).max()), 0.0)                         # curved fade-in: starts at 0


if __name__ == "__main__":
    unittest.main()
