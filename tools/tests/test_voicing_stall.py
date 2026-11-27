"""The voicing stall (fix/sample-voicing-stall): after the last voice line, a Best sample sat at
"Voicing · 30% · Mira Hale · 10 of 10 lines" with no news, and a retry did the same. Rhubarb ran
there line after line, silent, up to 180 s each (ffmpeg up to 180 s more), cached nothing, and the
voice step could outlast the run's command timeout and die without a word to the Hub.

Now: lines run side by side (tools/lipsync.py annotate), each at most LINE_TIMEOUT_S, all of them at
most BUDGET_S (a line that does not fit keeps its word-time mouth), the panel gets "Lip sync · n of N
lines" and a heartbeat, a Stop kills the Rhubarbs, ffmpeg never reads stdin, and every mouth is
cached (next to the clip and in the Hub's cache), so a retry is instant.
"""
import functools
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import eleven_tts as tts  # noqa: E402
import lipsync  # noqa: E402

CUES = {"metadata": {"duration": 0.4}, "mouthCues": [{"start": 0, "end": 0.2, "value": "C"}, {"start": 0.2, "end": 0.4, "value": "X"}]}


class Completed:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def fake_rhubarb(slow=None, delay=0.0, seen=None):
    """A run() for lipsync: ffmpeg makes the wav, Rhubarb writes CUES after `delay` s (or `slow[name]` s),
    honouring the timeout it is given, like subprocess.run."""
    slow = slow or {}
    lock = threading.Lock()

    def run(cmd, timeout=None, **kw):
        if seen is not None:
            with lock:
                seen.append(cmd)
        if cmd[0] == "ffmpeg":
            open(cmd[-1], "wb").close()
            return Completed()
        name = os.path.basename(os.path.dirname(cmd[-1]))     # tmp dir; the line is found by the dialog text instead
        wait = delay
        if "--dialogFile" in cmd:
            with open(cmd[cmd.index("--dialogFile") + 1]) as fh:
                name = fh.read().strip()
        wait = slow.get(name, delay)
        if timeout is not None and wait > timeout:
            time.sleep(timeout)
            raise subprocess.TimeoutExpired(cmd, timeout)
        time.sleep(wait)
        with open(cmd[cmd.index("-o") + 1], "w") as fh:
            json.dump(CUES, fh)
        return Completed()
    return run


def clips(n):
    return [{"line_id": f"L{i:03d}", "file": f"/v/L{i:03d}.mp3", "words": [{"word": "hi", "start": 0, "end": 0.3}]} for i in range(1, n + 1)]


def texts(n):
    return {f"L{i:03d}": f"line {i}" for i in range(1, n + 1)}


class LipSyncNeverHoldsUpTheVoice(unittest.TestCase):
    def test_lines_run_side_by_side_with_progress_after_each(self):
        cs, calls = clips(8), []
        t0 = time.monotonic()
        st = lipsync.annotate(cs, texts(8), exe="/fake/rhubarb", run=fake_rhubarb(delay=0.5), workers=4,
                              progress=lambda done, total: calls.append((done, total)))
        took = time.monotonic() - t0
        self.assertEqual((st["rhubarb"], st["words"]), (8, 0))
        self.assertLess(took, 3.0, "8 lines of 0.5 s on 4 workers take about 1 s, not 4 s one after the other")
        self.assertEqual(calls[0], (0, 8))
        self.assertEqual(calls[-1], (8, 8))
        self.assertEqual([d for d, _ in calls], sorted(d for d, _ in calls), "the count only goes up")
        self.assertTrue(all(c["mouth"][0]["value"] == "C" for c in cs))

    def test_a_hanging_rhubarb_is_bounded_by_the_budget_and_keeps_the_word_mouth(self):
        cs = clips(4)
        t0 = time.monotonic()
        st = lipsync.annotate(cs, texts(4), exe="/fake/rhubarb", run=fake_rhubarb(slow={"line 2": 60, "line 3": 60}, delay=0.05),
                              workers=2, budget_s=1.2, line_timeout_s=0.6, beat_s=0.2)
        took = time.monotonic() - t0
        self.assertLess(took, 4.0, f"bounded by the budget, never the 60 s hang (took {took:.1f} s)")
        self.assertEqual(st["rhubarb"] + st["words"], 4)
        self.assertGreaterEqual(st["words"], 2)
        self.assertIsNone(cs[1]["mouth"])
        self.assertIn("took longer than", cs[1]["mouth_error"])
        self.assertEqual(cs[0]["mouth"][0]["value"], "C")

    def test_past_the_budget_the_rest_is_skipped_not_waited_for(self):
        cs = clips(6)
        st = lipsync.annotate(cs, texts(6), exe="/fake/rhubarb", run=fake_rhubarb(delay=0.5), workers=1, budget_s=1.2, line_timeout_s=5)
        self.assertGreaterEqual(st["words"], 3)
        self.assertTrue(any("budget" in (c.get("mouth_error") or "") for c in cs))
        self.assertLess(st["seconds"], 4.0)

    def test_the_panel_hears_a_heartbeat_while_a_slow_line_runs(self):
        calls = []
        lipsync.annotate(clips(1), texts(1), exe="/fake/rhubarb", run=fake_rhubarb(delay=1.2), workers=1, beat_s=0.15,
                         progress=lambda d, t: calls.append(d))
        self.assertGreaterEqual(calls.count(0), 3, f"beats while the line runs: {calls}")
        self.assertEqual(calls[-1], 1)

    def test_a_stop_kills_the_work_and_says_so(self):
        cs = clips(6)
        st = lipsync.annotate(cs, texts(6), exe="/fake/rhubarb", run=fake_rhubarb(delay=0.3), workers=2,
                              progress=lambda d, t: "stop" if d >= 1 else None)
        self.assertTrue(st.get("stopped"))
        self.assertTrue(all("mouth" in c for c in cs), "every line has a mouth or None, never missing")

    def test_cached_lines_never_run_rhubarb(self):
        cs, seen = clips(3), []
        cues = [{"start": 0, "end": 0.5, "value": "B"}]
        st = lipsync.annotate(cs, texts(3), exe="/fake/rhubarb", run=fake_rhubarb(seen=seen), cached={"L001": cues, "L002": cues})
        self.assertEqual((st["cached"], st["rhubarb"]), (2, 1))
        self.assertEqual(cs[0]["mouth"], cues)
        self.assertEqual(sum(1 for c in seen if c[0] != "ffmpeg"), 1)

    def test_ffmpeg_never_reads_stdin(self):
        seen = []
        lipsync.annotate(clips(1), texts(1), exe="/fake/rhubarb", run=fake_rhubarb(seen=seen))
        ff = [c for c in seen if c[0] == "ffmpeg"]
        self.assertTrue(ff and all("-nostdin" in c for c in ff))

    def test_the_default_runner_gives_the_child_no_stdin_and_can_be_killed(self):
        r = lipsync._run([sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"], timeout=10)
        self.assertEqual(r.stdout.strip(), "''")
        out = {}

        def slow():
            t0 = time.monotonic()
            r = lipsync._run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=60)
            out["rc"], out["s"] = r.returncode, time.monotonic() - t0
        t = threading.Thread(target=slow)
        t.start()
        time.sleep(0.5)
        lipsync.kill_all()
        t.join(10)
        self.assertNotEqual(out.get("rc"), 0)
        self.assertLess(out["s"], 5)


JOBS = [{"line_id": "L001", "speaker": "mira", "voice_id": "voiceMira001", "text": "Day one at the lab."},
        {"line_id": "L002", "speaker": "mira", "voice_id": "voiceMira001", "text": "The coffee machine knows my name."}]


class VoiceStep(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.jobs = os.path.join(self.d, "jobs.json")
        with open(self.jobs, "w") as f:
            json.dump({"jobs": JOBS}, f)

    def fake_run(self, *a, **k):
        return {"clips": [{"line_id": j["line_id"], "speaker": "mira", "duration_s": 1.0, "file": os.path.join(self.d, j["line_id"] + ".mp3"),
                           "words": []} for j in JOBS], "order": [j["line_id"] for j in JOBS], "failed": [], "stats": {"lines": 2}}

    def main(self, args, **kw):
        real = tts.run
        tts.run = self.fake_run
        try:
            with redirect_stdout(io.StringIO()):
                return tts.main(["run", self.jobs, "--out-dir", self.d, "--clips-out", os.path.join(self.d, "clips.json"), *args], **kw)
        finally:
            tts.run = real

    def progress(self, stop_at=None):
        reports = []

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                reports.append((step, round(part, 2), detail))
                return {"stop": True} if stop_at and stop_at(detail) else {"stop": False}
        return P, reports

    def test_lip_sync_shows_on_the_bar_and_the_retry_reuses_every_mouth(self):
        P, reports = self.progress()
        seen = []
        lip = functools.partial(lipsync.annotate, exe="/fake/rhubarb", run=fake_rhubarb(seen=seen, delay=0.01))
        code = self.main(["--no-cache", "--sample", "s", "--claim", "c", "--stats", os.path.join(self.d, "tts.json")],
                         progress=P, lipsync_fn=lip)
        self.assertEqual(code, 0)
        lips = [r for r in reports if r[2].startswith("Lip sync")]
        self.assertEqual(lips[0], ("voicing", 0.8, "Lip sync · 0 of 2 lines"))
        self.assertEqual(lips[-1], ("voicing", 1.0, "Lip sync · 2 of 2 lines"))
        with open(os.path.join(self.d, "tts.json")) as fh:
            self.assertEqual(json.load(fh)["lipsync"]["rhubarb"], 2, "the stats are written after lip sync")
        runs = sum(1 for c in seen if c[0] != "ffmpeg")
        # the retry (same run, same work folder): no Rhubarb at all
        code = self.main(["--no-cache", "--stats", os.path.join(self.d, "tts.json")], lipsync_fn=lip)
        self.assertEqual(code, 0)
        self.assertEqual(sum(1 for c in seen if c[0] != "ffmpeg"), runs)
        with open(os.path.join(self.d, "tts.json")) as fh:
            self.assertEqual(json.load(fh)["lipsync"]["cached"], 2)
        with open(os.path.join(self.d, "clips.json")) as fh:
            self.assertEqual(json.load(fh)["clips"][1]["mouth"][0]["value"], "C")

    def test_a_cancel_during_lip_sync_is_a_stop(self):
        P, _ = self.progress(stop_at=lambda d: d.startswith("Lip sync · 1"))
        lip = functools.partial(lipsync.annotate, exe="/fake/rhubarb", run=fake_rhubarb(delay=0.05), workers=1)
        self.assertEqual(self.main(["--no-cache", "--sample", "s", "--claim", "c"], progress=P, lipsync_fn=lip), 3)
        self.assertFalse(os.path.exists(os.path.join(self.d, "clips.json")), "nothing is written after a stop")

    def test_the_hubs_cache_carries_the_mouth_to_the_next_sample(self):
        store, puts = {}, []

        def hub(tool, args):
            if tool == "asset_cache_get":
                return {"hits": {h: store[h] for h in args["hashes"] if h in store}}
            if tool == "upload_url":
                return {"signedUrl": "https://r2.example/put", "publicUrl": "https://pub.example/m.json", "key": "ytch/cache/2026-11/m.json",
                        "contentType": "application/json"}
            if tool == "asset_cache_put":
                store[args["hash"]] = {"r2_key": args["r2_key"], "url": "https://pub.example/m.json", "bytes": args["bytes"], "meta": args["meta"]}
                return {"hash": args["hash"], "stored": True}
            raise AssertionError(tool)
        mkeys = {j["line_id"]: tts.mouth_key(j, tts.DEFAULT_MODEL, None) for j in JOBS}
        self.assertEqual(len(set(mkeys.values())), 2)
        self.assertNotEqual(mkeys["L001"], tts.tts_key(JOBS[0], tts.DEFAULT_MODEL, None), "never the voice clip's own key")
        cs = [{"line_id": "L001", "mouth": [{"start": 0, "end": 0.3, "value": "D"}]}, {"line_id": "L002", "mouth": None}]
        n = tts.mouths_store(cs, mkeys, {}, self.d, hub, put_fn=lambda url, path, ct: puts.append((os.path.basename(path), ct)))
        self.assertEqual(n, 1)
        self.assertEqual(puts, [("L001.mouth.json", "application/json")])
        other = tempfile.mkdtemp()      # the next cloud session: an empty work folder
        got = tts.mouths_cached(mkeys, other, hub)
        self.assertEqual(got, {"L001": [{"start": 0, "end": 0.3, "value": "D"}]})
        # a broken entry is a miss, never an error
        store[mkeys["L002"]] = {"meta": {"mouth": [{"start": 0, "end": 0, "value": "Q"}]}}
        self.assertNotIn("L002", tts.mouths_cached(mkeys, other, hub))

    def test_saving_the_mouths_keeps_the_panel_told_and_stops_on_cancel(self):
        """2026-11-24: each lip-sync cache write sat ~4 minutes in bin/hub's retries with no news, and the Hub's
        15-minute watchdog stopped the sample. Now a beat goes out before every Hub write, and a Stop ends them."""
        calls = []

        def hub(tool, args):
            calls.append(tool)
            if tool == "upload_url":
                return {"signedUrl": "https://r2.example/put", "publicUrl": "https://pub.example/m.json", "key": "k", "contentType": "application/json"}
            return {"stored": True}
        mkeys = {j["line_id"]: tts.mouth_key(j, tts.DEFAULT_MODEL, None) for j in JOBS}
        cs = [{"line_id": "L001", "mouth": [{"start": 0, "end": 0.3, "value": "D"}]},
              {"line_id": "L002", "mouth": [{"start": 0, "end": 0.2, "value": "B"}]}]
        beats = []

        def beat(done, total):
            beats.append((done, total, list(calls)))
            return None
        self.assertEqual(tts.mouths_store(cs, mkeys, {}, self.d, hub, put_fn=lambda *a: None, beat=beat), 2)
        self.assertEqual([(d, t) for d, t, _ in beats], [(0, 2), (1, 2)])
        self.assertEqual(beats[1][2].count("asset_cache_put"), 1, "the second beat comes after the first write, before the next")
        # a Stop from the panel: no more Hub writes, the mouths stay next to the clips
        calls.clear()
        n = tts.mouths_store(cs, mkeys, {}, self.d, hub, put_fn=lambda *a: None, beat=lambda d, t: "stop")
        self.assertEqual((n, calls), (0, []))
        self.assertTrue(os.path.exists(os.path.join(self.d, "L001.mouth.json")))

    def test_a_cache_write_never_waits_minutes(self):
        import asset_cache
        import sfx
        seen = []
        orig = sfx.hub
        sfx.hub = lambda tool, args, env=None: seen.append((tool, env)) or (
            {"signedUrl": "u", "key": "k", "contentType": "application/json"} if tool == "upload_url" else {"stored": True})
        try:
            path = os.path.join(self.d, "x.json")
            with open(path, "w") as fh:
                fh.write("{}")
            self.assertIsNotNone(asset_cache.put("tts", "ab" * 32, path, {}, put_fn=lambda *a: None))
        finally:
            sfx.hub = orig
        self.assertEqual([t for t, _ in seen], ["upload_url", "asset_cache_put"])
        self.assertTrue(all(env == {"HUB_RETRIES": "1", "HUB_TIMEOUT_S": "60"} for _, env in seen))

    def test_without_rhubarb_the_voice_is_still_ready_at_once(self):
        lip = functools.partial(lipsync.annotate, exe="")
        t0 = time.monotonic()
        self.assertEqual(self.main(["--no-cache"], lipsync_fn=lip), 0)
        self.assertLess(time.monotonic() - t0, 2)
        with open(os.path.join(self.d, "clips.json")) as fh:
            self.assertIsNone(json.load(fh)["clips"][0]["mouth"])


class SampleRunSaysTheVoiceIsReady(unittest.TestCase):
    def test_the_bar_leaves_the_last_line_once_the_voice_is_ready(self):
        sys.path.insert(0, HERE)
        from test_quality_unlock import SampleRun, _write
        case = SampleRun()
        case.setUp()
        r = case.runner()
        r.start()
        _write(os.path.join(case.w, "script.md"), "L001 MIRA: Hello.")
        _write(os.path.join(case.w, "vo", "clips.json"), json.dumps({"clips": [{"line_id": f"L{i:03d}"} for i in range(1, 11)]}))
        _write(os.path.join(case.w, "stats", "tts.json"), json.dumps({"lipsync": {"rhubarb": 8, "words": 2}}))
        r.voice()
        last = case.tools.ran("progress.py")[-1]
        self.assertEqual(last[last.index("--part") + 1], "1")
        self.assertEqual(last[last.index("--detail") + 1], "Voice ready · 10 lines · 2 with the simple mouth")


if __name__ == "__main__":
    unittest.main()
