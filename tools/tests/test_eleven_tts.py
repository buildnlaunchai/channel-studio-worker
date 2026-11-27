"""Tests for tools/eleven_tts.py (worker contract 24, §3.15): the ElevenLabs
voice calls as the official API reference documents them — the
with-timestamps path and its JSON answer (audio_base64 + alignment), the
output_format query, the body, /v2/voices paging, GET /v1/voices/{id} —
the documented errors with a suggestion a person can act on, retries when
busy, the R2 cache, and a line with no audio never passing (exit 5).
"""
import base64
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
import eleven_tts as tts  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
    import soundfile as sf
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

SR = 44100


def make_mp3(d, name, seconds=1.2, silent=False):
    t = np.arange(int(seconds * SR)) / SR
    f0 = 140 + 25 * np.sin(2 * np.pi * 0.8 * t)
    x = 0.0 * t if silent else 0.25 * sum(np.sin(k * 2 * np.pi * np.cumsum(f0) / SR) / k for k in range(1, 8)) * (0.55 + 0.45 * np.sin(2 * np.pi * 4 * t))
    wav = os.path.join(d, name + ".wav")
    sf.write(wav, x.astype(np.float32), SR)
    mp3 = os.path.join(d, name + ".mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-c:a", "libmp3lame", "-b:a", "128k", mp3], check=True)
    with open(mp3, "rb") as f:
        return f.read()


ALIGN = {"characters": list("Why  shelves?"),
         "character_start_times_seconds": [0.0, 0.1, 0.2, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.05],
         "character_end_times_seconds": [0.1, 0.2, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.05, 1.1]}

JOBS = [{"n": 1, "line_id": "L001", "speaker": "rosa", "voice_id": "voiceRosa01", "text": "Why are the shelves empty?",
         "previous_text": None, "next_text": "Blame the hens."},
        {"n": 2, "line_id": "L002", "speaker": "rosa", "voice_id": "voiceRosa01", "text": "Blame the hens.",
         "previous_text": "Why are the shelves empty?", "next_text": None}]


def answer(audio, align=ALIGN):
    return 200, json.dumps({"audio_base64": base64.b64encode(audio).decode(), "alignment": align,
                            "normalized_alignment": align}).encode()


def err(status, code, message=""):
    return status, json.dumps({"detail": {"type": "x", "code": code, "message": message, "status": code}}).encode()



# hub batch 3: --model auto reads GET /v1/models; the suite answers it from the saved fixture (never the network)
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "vo")


def _models_get(path, query=None):
    if path == tts.MODELS_PATH:
        with open(os.path.join(FIXTURES, "el_models.json"), "rb") as f:
            return 200, f.read()
    return 404, b'{"detail": {"code": "not_found"}}'


tts.get = _models_get

class FakeHub:
    def __init__(self, hits=None):
        self.calls, self.hits = [], hits or {}

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "asset_cache_get":
            return {"hits": {h: self.hits[h] for h in args["hashes"] if h in self.hits}}
        if tool == "upload_url":
            return {"signedUrl": "https://r2.example/put", "publicUrl": "https://pub.example/x.mp3", "key": "ytch/cache/2026-11/x.mp3",
                    "contentType": "audio/mpeg"}
        if tool == "asset_cache_put":
            return {"hash": args["hash"], "stored": True}
        if tool == "el_voices_sync":
            return {"count": len(args["voices"]), "gone": 0}
        raise AssertionError(tool)


class Shapes(unittest.TestCase):
    def test_the_documented_request(self):
        sent = []

        def post(path, q, body):
            sent.append((path, q, body))
            return answer(b"ID3fake")
        audio, fmt, al = tts.speak(JOBS[0], "eleven_multilingual_v2", None, post)
        path, q, body = sent[0]
        self.assertEqual(path, "/v1/text-to-speech/voiceRosa01/with-timestamps")
        self.assertEqual(q, {"output_format": "mp3_44100_192"})
        self.assertEqual(body, {"text": "Why are the shelves empty?", "model_id": "eleven_multilingual_v2", "next_text": "Blame the hens."})
        self.assertNotIn("voice_settings", body)                       # only when given
        self.assertEqual((audio, fmt), (b"ID3fake", "mp3_44100_192"))   # decoded from base64, not the raw answer
        body = tts.request_body(JOBS[1], "eleven_v3", {"stability": 0.4})
        self.assertEqual(body["voice_settings"], {"stability": 0.4})
        self.assertEqual(body["previous_text"], "Why are the shelves empty?")
        self.assertNotIn("next_text", body)

    def test_alignment_to_words(self):
        self.assertEqual(tts.words_from_alignment(ALIGN), [{"word": "Why", "start": 0.0, "end": 0.3},
                                                           {"word": "shelves?", "start": 0.4, "end": 1.1}])
        self.assertEqual(tts.words_from_alignment(None), [])

    def test_a_plan_without_192k_falls_back_to_128k_and_remembers(self):
        sent, state = [], {}

        def post(path, q, body):
            sent.append(q["output_format"])
            return err(403, "invalid_output_format", "mp3_44100_192 needs the Creator tier") if q["output_format"] == "mp3_44100_192" else answer(b"ok")
        tts.speak(JOBS[0], "eleven_multilingual_v2", None, post, state=state)
        tts.speak(JOBS[1], "eleven_multilingual_v2", None, post, state=state)
        self.assertEqual(sent, ["mp3_44100_192", "mp3_44100_128", "mp3_44100_128"])

    def test_busy_is_retried_twice_then_fails(self):
        waits, n = [], {"i": 0}

        def post(path, q, body):
            n["i"] += 1
            return err(429, "concurrent_limit_exceeded") if n["i"] < 3 else answer(b"ok")
        tts.speak(JOBS[0], "eleven_multilingual_v2", None, post, sleep_fn=waits.append)
        self.assertEqual(waits, [2.0, 6.0])
        with self.assertRaises(tts.TtsError) as cm:
            tts.speak(JOBS[0], "eleven_multilingual_v2", None, lambda *a: err(429, "system_busy"), sleep_fn=lambda s: None)
        self.assertIn("busy", cm.exception.error)

    def test_a_non_json_answer_is_not_audio(self):
        with self.assertRaises(tts.TtsError) as cm:
            tts.speak(JOBS[0], "eleven_multilingual_v2", None, lambda *a: (200, b"ID3\x00raw mp3 bytes"))
        self.assertIn("documented JSON", cm.exception.error)

    def test_documented_errors_have_a_suggestion(self):
        cases = [(err(404, "voice_not_found"), "not in your ElevenLabs account", "Voice menu"),
                 (err(402, "insufficient_credits"), "out of credits", "No voice"),
                 (err(401, "invalid_api_key"), "did not accept the key", "Admin"),
                 (err(403, "voice_access_denied"), "may not use", "Voice menu"),
                 (err(400, "text_too_long"), "too long", "Split"),
                 (err(400, "unsupported_model"), "can't speak", "eleven_multilingual_v2"),
                 ((422, json.dumps({"detail": [{"loc": ["body", "text"], "msg": "field required", "type": "missing"}]}).encode()),
                  "refused the line", "Check")]
        for (status, body), want, suggest in cases:
            e = tts.explain(status, body, "Rosa")
            self.assertIn(want, e.error, (status, body))
            self.assertIn(suggest, e.suggestion, (status, body))
            self.assertNotIn("xi-api-key", e.error + e.suggestion)
        self.assertIn('"Rosa"', tts.explain(*err(404, "voice_not_found"), voice="Rosa").error)

    def test_flash_turbo_and_conversational_are_refused(self):
        for m in ("eleven_flash_v2_5", "eleven_turbo_v2_5", "eleven_v3_conversational", "gpt-4"):
            with self.assertRaises(tts.TtsError):
                tts.check_model(m)
        self.assertEqual(tts.check_model("eleven_v3"), "eleven_v3")

    def test_voices_paging_and_check(self):
        pages = [{"voices": [{"voice_id": "a1", "name": "Rachel", "category": "premade", "labels": {"accent": "american"},
                              "preview_url": "https://storage.example/a1.mp3"}], "has_more": True, "next_page_token": "tok/2=",
                  "total_count": 2},
                 {"voices": [{"voice_id": "b2", "name": "Mine", "category": "cloned", "labels": None, "description": "Warm"}],
                  "has_more": False, "next_page_token": None, "total_count": 2}]
        seen = []

        def get(path, q):
            seen.append((path, q))
            return 200, json.dumps(pages[len(seen) - 1]).encode()
        voices = tts.list_voices(get)
        self.assertEqual([v["voice_id"] for v in voices], ["a1", "b2"])
        self.assertEqual(seen[0], ("/v2/voices", {"page_size": "100", "include_total_count": "false"}))
        self.assertEqual(seen[1][1]["next_page_token"], "tok%2F2%3D")
        self.assertEqual(voices[0]["preview_url"], "https://storage.example/a1.mp3")
        self.assertEqual(voices[1]["labels"], {})
        ok = tts.check_voice("a1", lambda p, q: (200, b'{"voice_id": "a1", "name": "Rachel", "category": "premade"}'))
        self.assertEqual((ok["ok"], ok["name"]), (True, "Rachel"))
        miss = tts.check_voice("libVoice", lambda p, q: err(404, "voice_not_found"))
        self.assertEqual((miss["ok"], miss["missing"]), (False, True))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(tts.main(["check-voice", "libVoice"], get_fn=lambda p, q: err(404, "voice_not_found")), 1)
            hub = FakeHub()
            seen.clear()
            self.assertEqual(tts.main(["voices", "--sync"], hub_fn=hub, get_fn=get), 0)
        self.assertEqual(hub.calls[0][0], "el_voices_sync")
        self.assertEqual(len(hub.calls[0][1]["voices"]), 2)


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Run(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.mp3 = make_mp3(cls.tmp, "speech")
        cls.silent = make_mp3(cls.tmp, "silent", silent=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.puts = []

    def tearDown(self):
        shutil.rmtree(self.d)

    def put(self, url, path, ctype):
        self.puts.append((url, os.path.basename(path), ctype))

    def test_every_line_made_checked_cached_and_written_for_assemble(self):
        hub, sent = FakeHub(), []

        def post(path, q, body):
            sent.append(body["text"])
            return answer(self.mp3)
        res = tts.run(JOBS, self.d, hub_fn=hub, put_fn=self.put, post_fn=post, names={"voiceRosa01": "Rosa"})
        self.assertEqual(res["failed"], [])
        self.assertEqual(sorted(sent), sorted(j["text"] for j in JOBS))
        self.assertEqual([c["line_id"] for c in res["clips"]], ["L001", "L002"])
        self.assertTrue(1.1 <= res["clips"][0]["duration_s"] <= 1.65, res["clips"][0]["duration_s"])   # + the room-tone tail
        self.assertTrue(res["clips"][0]["file"].endswith(".wav"))                  # the tidied clip
        self.assertEqual(res["clips"][0]["model"], "eleven_v4")                    # auto: the newest expressive model
        self.assertEqual(res["clips"][0]["words"][0]["word"], "Why")
        self.assertEqual(res["stats"]["made"], 2)
        puts = [a for t, a in hub.calls if t == "asset_cache_put"]
        self.assertEqual(len(puts), 2)
        self.assertEqual(puts[0]["kind"], "tts")
        self.assertIn("words", puts[0]["meta"])
        self.assertEqual({p[2] for p in self.puts}, {"audio/mpeg"})
        import reference
        tl = reference.assemble(res["clips"], order=res["order"])
        self.assertEqual([ln["line_id"] for ln in tl["lines"]], ["L001", "L002"])

    def test_a_cached_line_costs_nothing(self):
        key = tts.tts_key(JOBS[0], "eleven_v4", None)
        src = os.path.join(self.tmp, "speech.mp3")
        hub = FakeHub(hits={key: {"r2_key": "ytch/cache/x.mp3", "url": "https://pub.example/x.mp3", "bytes": 1,
                                  "meta": {"duration_s": 1.2, "words": [{"word": "Why", "start": 0, "end": 0.3}]}}})
        sent = []
        res = tts.run(JOBS, self.d, hub_fn=hub, put_fn=self.put, post_fn=lambda p, q, b: (sent.append(b["text"]), answer(self.mp3))[1],
                      download_fn=lambda url, path: shutil.copy(src, path))
        self.assertEqual(sent, ["Blame the hens."])                    # only the line that was not cached
        self.assertEqual((res["stats"]["cached"], res["stats"]["made"]), (1, 1))
        self.assertEqual(res["clips"][0]["words"], [{"word": "Why", "start": 0, "end": 0.3}])

    def test_a_silent_clip_is_a_line_without_audio_exit_5(self):
        jobs = os.path.join(self.d, "jobs.json")
        with open(jobs, "w") as f:
            json.dump({"jobs": JOBS}, f)
        fail = os.path.join(self.d, "fail.json")
        with redirect_stdout(io.StringIO()):
            code = tts.main(["run", jobs, "--out-dir", self.d, "--clips-out", os.path.join(self.d, "clips.json"), "--no-lipsync", "--no-cache",
                             "--fail-json", fail], hub_fn=FakeHub(), post_fn=lambda p, q, b: answer(self.silent))
        self.assertEqual(code, 5)
        with open(fail) as f:
            msg = json.load(f)
        self.assertIn("No voice-over", msg["error"])
        self.assertIn("2 of 2 lines have no audio", msg["error"])
        self.assertTrue(msg["suggestion"])
        self.assertFalse(os.path.exists(os.path.join(self.d, "clips.json")))

    def test_the_wrong_voice_fails_loudly_with_the_suggestion(self):
        jobs = os.path.join(self.d, "jobs.json")
        with open(jobs, "w") as f:
            json.dump({"jobs": JOBS}, f)
        out = io.StringIO()
        with redirect_stdout(out):
            code = tts.main(["run", jobs, "--out-dir", self.d, "--clips-out", os.path.join(self.d, "clips.json"), "--no-lipsync", "--no-cache",
                             "--names", '{"voiceRosa01": "Library Narrator"}'],
                            hub_fn=FakeHub(), post_fn=lambda p, q, b: err(404, "voice_not_found"))
        self.assertEqual(code, 5)
        msg = json.loads(out.getvalue())
        self.assertIn('"Library Narrator" is not in your ElevenLabs account', msg["error"])
        self.assertIn("Voice menu", msg["suggestion"])

    def test_progress_reports_lines_and_a_cancel_stops(self):
        reports = []

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                reports.append((step, round(part, 2), detail))
                return {"stop": True, "reason": "cancelled"} if len(reports) == 1 else {"stop": False}
        jobs = os.path.join(self.d, "jobs.json")
        with open(jobs, "w") as f:
            json.dump({"jobs": JOBS}, f)
        with redirect_stdout(io.StringIO()):
            code = tts.main(["run", jobs, "--out-dir", self.d, "--clips-out", os.path.join(self.d, "c.json"), "--no-lipsync", "--no-cache",
                             "--sample", "s", "--claim", "c", "--concurrency", "1", "--names", '{"voiceRosa01": "Rosa"}'],
                            hub_fn=FakeHub(), post_fn=lambda p, q, b: answer(self.mp3), progress=P)
        self.assertEqual(code, 3)
        self.assertEqual(reports[0], ("voicing", 0.4, "Rosa · 1 of 2 lines"))     # the lines are the first 80 % of voicing

    def test_a_flash_model_is_refused_before_any_call(self):
        jobs = os.path.join(self.d, "jobs.json")
        with open(jobs, "w") as f:
            json.dump({"jobs": JOBS}, f)
        sent = []
        with redirect_stdout(io.StringIO()):
            code = tts.main(["run", jobs, "--out-dir", self.d, "--clips-out", os.path.join(self.d, "c.json"), "--no-lipsync",
                             "--model", "eleven_flash_v2_5"], hub_fn=FakeHub(), post_fn=lambda *a: sent.append(a))
        self.assertEqual((code, sent), (2, []))


if __name__ == "__main__":
    unittest.main()
