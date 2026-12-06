"""Tests for tools/render_job.py (worker contract 24, §3.15 and §7): the
render bundle (render.json for draft / final / vertical, the tar layout, the
content hash), create (a cached bundle is not uploaded again; no agent →
render here), THE HANDOFF (wait: an agent finishes; an agent goes offline
and the Hub moves the job to the cloud; a cancel stops), and render-here
relaying the renderer's progress and stopping on a cancel.
"""
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import render_job as rj  # noqa: E402

SAMPLE, CLAIM, JOB = "s-1", "c-1", "j-1"


def quiet(fn, *a, **kw):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = fn(*a, **kw)
    return code, buf.getvalue()


def fake_project(d):
    proj = os.path.join(d, "kit")
    os.makedirs(os.path.join(proj, "src"))
    os.makedirs(os.path.join(proj, "node_modules", "remotion"))
    with open(os.path.join(proj, "src", "index.ts"), "w") as f:
        f.write("registerRoot(Root);\n")
    with open(os.path.join(proj, "node_modules", "remotion", "package.json"), "w") as f:
        json.dump({"name": "remotion", "version": "4.0.543"}, f)
    return proj


def fake_bundler(calls):
    def run(cmd, cwd):
        calls.append((cmd, cwd))
        site = cmd[cmd.index("--out-dir") + 1]
        os.makedirs(os.path.join(site, "public"), exist_ok=True)
        with open(os.path.join(site, "index.html"), "w") as f:
            f.write("<html></html>")
        with open(os.path.join(site, "bundle.js"), "w") as f:
            f.write("console.log(1)")
        return 0, "Bundled"
    return run


class Spec(unittest.TestCase):
    def test_draft_final_and_vertical(self):
        d = rj.render_spec("Sample", [0, 899], 30, "draft")
        self.assertEqual((d["width"], d["height"], d["out_width"], d["out_height"], d["scale"]), (1920, 1080, 1280, 720, 0.6667))
        self.assertEqual((d["codec"], d["video_bitrate"], d["schema"], d["audio"]), ("h264", "6M", "ytch.render/1", "audio.wav"))
        f = rj.render_spec("Sample", [0, 899], 30, "final")
        self.assertEqual((f["out_width"], f["out_height"], f["scale"]), (1920, 1080, 1.0))
        v = rj.render_spec("Sample", [0, 899], 30, "draft", vertical=True, audio=False)
        self.assertEqual((v["width"], v["height"], v["out_width"], v["out_height"], v["audio"]), (1080, 1920, 720, 1280, None))

    def test_only_the_window_is_rendered(self):
        self.assertEqual(rj.parse_frames("0-899"), [0, 899])
        self.assertEqual(rj.render_spec("Sample", [0, 1799], 30)["frames"], [0, 1799])   # 60 s: a sample (Hub 063)
        with self.assertRaises(ValueError):
            rj.render_spec("Sample", [0, 2699], 30)                  # 90 s: not a sample
        with self.assertRaises(ValueError):
            rj.parse_frames("900-10")


class Bundle(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.proj = fake_project(self.d)
        self.audio = os.path.join(self.d, "master.wav")
        with open(self.audio, "wb") as f:
            f.write(b"RIFF....WAVE")

    def tearDown(self):
        shutil.rmtree(self.d)

    def bundle(self, out="bundle.tgz", **kw):
        calls = []
        out = os.path.join(self.d, out)
        code, _ = quiet(rj.main, ["bundle", "--project", self.proj, "--frames", "0-899", "--audio", self.audio, "--out", out,
                                  "--json", os.path.join(self.d, "render.json")] + kw.get("extra", []), run_fn=fake_bundler(calls))
        return code, out, calls

    def test_the_tar_layout_and_the_version(self):
        code, out, calls = self.bundle()
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0][:4], ["npx", "remotion", "bundle", "src/index.ts"])
        self.assertEqual(calls[0][1], self.proj)
        with tarfile.open(out) as tar:
            names = sorted(m.name for m in tar.getmembers() if m.isfile())
            spec = json.load(tar.extractfile("render.json"))
        self.assertEqual(names, ["audio.wav", "render.json", "site/bundle.js", "site/index.html"])
        self.assertEqual((spec["remotion_version"], spec["frames"], spec["quality"]), ("4.0.543", [0, 899], "draft"))

    def test_the_content_hash_ignores_tar_dates(self):
        _, a, _ = self.bundle("a.tgz")
        _, b, _ = self.bundle("b.tgz")
        self.assertEqual(rj.bundle_hash(a), rj.bundle_hash(b))
        _, c, _ = self.bundle("c.tgz", extra=["--quality", "final"])
        self.assertNotEqual(rj.bundle_hash(a), rj.bundle_hash(c))

    def test_a_failed_bundle_is_a_plain_error(self):
        code, out = quiet(rj.main, ["bundle", "--project", self.proj, "--frames", "0-899", "--out", os.path.join(self.d, "x.tgz")],
                          run_fn=lambda cmd, cwd: (1, "TypeError: Root is not defined"))
        self.assertEqual(code, 1)
        self.assertIn("remotion bundle failed", json.loads(out)["error"])


class Hub:
    def __init__(self, polls=(), target="agent", hits=None):
        self.calls, self.polls, self.target, self.hits = [], list(polls), target, hits or {}

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "asset_cache_get":
            return {"hits": {h: self.hits[h] for h in args["hashes"] if h in self.hits}}
        if tool == "upload_url":
            return {"signedUrl": "https://r2/put", "publicUrl": "https://pub/b.tgz", "key": "ytch/render-jobs/2026-11/b.tgz",
                    "contentType": "application/gzip"}
        if tool == "asset_cache_put":
            return {"hash": args["hash"], "stored": True}
        if tool == "render_job_create":
            return {"job_id": JOB, "target": self.target, "render_here": self.target == "cloud",
                    "agent": {"name": "Studio Mac", "platform": "darwin"} if self.target == "agent" else None}
        if tool == "render_job_poll":
            p = self.polls.pop(0)
            if isinstance(p, Exception):
                raise p
            return p
        raise AssertionError(tool)


class Create(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        proj = fake_project(self.d)
        self.tgz = os.path.join(self.d, "bundle.tgz")
        quiet(rj.main, ["bundle", "--project", proj, "--frames", "0-899", "--out", self.tgz], run_fn=fake_bundler([]))
        self.puts = []

    def tearDown(self):
        shutil.rmtree(self.d)

    def put(self, url, path, ctype):
        self.puts.append((url, ctype))

    def test_an_online_agent_takes_it(self):
        hub = Hub(target="agent")
        code, out = quiet(rj.main, ["create", "--bundle", self.tgz, "--sample", SAMPLE, "--claim", CLAIM, "--channel", "ch"],
                          hub_fn=hub, put_fn=self.put)
        self.assertEqual(code, 0)
        tools = [t for t, _ in hub.calls]
        self.assertEqual(tools, ["asset_cache_get", "upload_url", "asset_cache_put", "render_job_create"])
        self.assertEqual(hub.calls[1][1]["kind"], "render_bundle")
        create = hub.calls[-1][1]
        self.assertEqual((create["bundle_key"], create["spec"]["schema"]), ("ytch/render-jobs/2026-11/b.tgz", "ytch.render/1"))
        self.assertEqual(self.puts, [("https://r2/put", "application/gzip")])

    def test_no_agent_online_renders_here(self):
        code, out = quiet(rj.main, ["create", "--bundle", self.tgz, "--sample", SAMPLE, "--claim", CLAIM], hub_fn=Hub(target="cloud"),
                          put_fn=self.put)
        self.assertEqual(code, rj.RENDER_HERE)

    def test_no_computer_of_theirs_fails_the_sample(self):
        code, out = quiet(rj.main, ["create", "--bundle", self.tgz, "--sample", SAMPLE, "--claim", CLAIM], hub_fn=Hub(target="none"),
                          put_fn=self.put)
        self.assertEqual(code, rj.COMPUTER_FAILED)

    def test_a_cached_bundle_is_not_uploaded_again(self):
        h = rj.bundle_hash(self.tgz)
        hub = Hub(hits={h: {"r2_key": "ytch/render-jobs/old.tgz", "url": "https://pub/old.tgz"}})
        quiet(rj.main, ["create", "--bundle", self.tgz, "--sample", SAMPLE, "--claim", CLAIM], hub_fn=hub, put_fn=self.put)
        self.assertEqual(self.puts, [])
        self.assertEqual(hub.calls[-1][1]["bundle_key"], "ytch/render-jobs/old.tgz")


class Handoff(unittest.TestCase):
    """The cloud waits for the Mac/PC; the Hub decides the moves (render_job_poll)."""
    WAITING = {"state": "waiting", "status": "rendering", "agent": {"name": "Studio Mac", "platform": "darwin"},
               "progress": {"phase": "rendering", "percent": 40, "detail": "frame 360 of 900"}}

    def run_wait(self, polls, extra=()):
        hub, waits = Hub(polls=polls), []
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "wait.json")
            got = []
            code, _ = quiet(rj.main, ["wait", "--job", JOB, "--sample", SAMPLE, "--claim", CLAIM, "--json", out,
                                      "--download", os.path.join(d, "sample.mp4"), *extra],
                            hub_fn=hub, sleep_fn=waits.append, download_fn=lambda url, p: got.append(url))
            with open(out) as f:
                return code, json.load(f), hub, waits, got
        finally:
            shutil.rmtree(d)

    def test_the_agent_finishes(self):
        done = {"state": "done", "output_key": "ytch/samples/2026-11/x.mp4", "output_url": "https://pub/x.mp4", "seconds": 30.0,
                "where": "agent", "agent": {"name": "Studio Mac"}, "timings": {"render_s": 41.2}}
        code, ans, hub, waits, got = self.run_wait([self.WAITING, self.WAITING, done])
        self.assertEqual(code, 0)
        self.assertEqual(ans["output_key"], "ytch/samples/2026-11/x.mp4")
        self.assertEqual(got, ["https://pub/x.mp4"])
        self.assertEqual(waits, [5.0, 5.0])
        self.assertEqual(hub.calls[0], ("render_job_poll", {"job_id": JOB, "claim_id": CLAIM}))

    def test_the_agent_goes_offline_and_the_job_moves_to_the_cloud(self):
        moved = {"state": "render_here", "moved": True, "reason": "agent_offline",
                 "message": "No heartbeat from Studio Mac for 60 s: render it here from the same bundle."}
        code, ans, _, _, got = self.run_wait([self.WAITING, moved])
        self.assertEqual(code, rj.RENDER_HERE)
        self.assertEqual((ans["moved"], ans["reason"]), (True, "agent_offline"))
        self.assertEqual(got, [])

    def test_never_picked_up_also_moves(self):
        code, ans, _, _, _ = self.run_wait([{"state": "waiting", "status": "queued", "agent": None, "progress": None},
                                            {"state": "render_here", "moved": True, "reason": "not_picked_up", "message": "…"}])
        self.assertEqual((code, ans["reason"]), (rj.RENDER_HERE, "not_picked_up"))

    def test_a_cancel_stops(self):
        code, ans, _, _, _ = self.run_wait([self.WAITING, {"state": "stop", "reason": "cancelled", "message": "A person cancelled."}])
        self.assertEqual((code, ans["reason"]), (rj.STOP, "cancelled"))

    def test_the_chosen_computer_failing_never_goes_to_the_cloud(self):
        code, ans, _, _, _ = self.run_wait([self.WAITING, {"state": "failed", "reason": "computer_offline", "message": "Your Mac is offline."}])
        self.assertEqual((code, ans["message"]), (rj.COMPUTER_FAILED, "Your Mac is offline."))

    def test_a_hub_blink_is_retried(self):
        done = {"state": "done", "output_key": "k", "output_url": "https://pub/x.mp4", "seconds": 30.0, "where": "agent"}
        code, _, _, waits, _ = self.run_wait([RuntimeError("HTTP 503"), done])
        self.assertEqual((code, waits), (0, [5.0]))

    def test_timeout(self):
        t = {"now": 0.0}

        def clock():
            t["now"] += 100
            return t["now"]
        code, ans = rj.wait(JOB, CLAIM, Hub(polls=[self.WAITING] * 50), sleep_fn=lambda s: None, clock=clock, timeout=300)
        self.assertEqual(code, 1)
        self.assertIn("did not finish", ans["message"])


class FakeProc:
    def __init__(self, lines, code=0, err=""):
        self.stdout = iter(lines)
        self.code, self.killed = code, False
        self.stderr = io.StringIO(err)

    def kill(self):
        self.killed = True

    def wait(self):
        return -9 if self.killed else self.code


class RenderHere(unittest.TestCase):
    LINES = [json.dumps({"phase": "preparing", "percent": 0, "detail": "Unpacking the bundle"}) + "\n",
             "some remotion log line\n",
             json.dumps({"phase": "rendering", "percent": 30, "detail": "frame 270 of 900"}) + "\n",
             json.dumps({"phase": "rendering", "percent": 31, "detail": "frame 280 of 900"}) + "\n",
             json.dumps({"phase": "encoding", "percent": 96, "detail": "muxing the audio"}) + "\n",
             json.dumps({"done": True, "out": "/w/sample.mp4", "seconds": 30.0, "timings": {"render_s": 50.1}}) + "\n"]

    def test_progress_is_relayed_and_the_cmd_is_the_agents(self):
        reports, cmds = [], []

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                reports.append((step, round(part, 2), detail))
                return {"stop": False}

        def popen(cmd):
            cmds.append(cmd)
            return FakeProc(self.LINES)
        code, out = quiet(rj.main, ["render-here", "--bundle", "/w/bundle.tgz", "--out", "/w/sample.mp4", "--sample", SAMPLE,
                                    "--claim", CLAIM, "--remotion-dir", "kits/lost-jobs"], popen_fn=popen, progress=P)
        self.assertEqual(code, 0)
        self.assertEqual(cmds[0][1:], [rj.AGENT, "render", "/w/bundle.tgz", "--out", "/w/sample.mp4", "--json-progress",
                                       "--remotion-dir", "kits/lost-jobs"])
        self.assertEqual(reports[0], ("rendering", 0.0, "Rendering in the cloud · starting"))
        self.assertIn(("rendering", 0.3, "Rendering in the cloud · frame 270 of 900"), reports)
        self.assertNotIn(("rendering", 0.31, "Rendering in the cloud · frame 280 of 900"), reports)   # throttled
        self.assertEqual(reports[-1], ("rendering", 1.0, "Rendering in the cloud · done"))
        self.assertEqual(json.loads(out)["where"], "cloud")

    def test_a_moved_job_says_so(self):
        reports = []

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                reports.append(detail)
                return {}
        quiet(rj.main, ["render-here", "--bundle", "b.tgz", "--out", "o.mp4", "--sample", SAMPLE, "--claim", CLAIM, "--moved"],
              popen_fn=lambda cmd: FakeProc(self.LINES), progress=P)
        self.assertTrue(reports[0].startswith("Moved to cloud"))

    def test_a_cancel_stops_the_render(self):
        procs = []

        class P:
            @staticmethod
            def report_sample(sample, claim, step, part, detail):
                return {"stop": True, "reason": "cancelled"} if "frame" in detail else {}

        def popen(cmd):
            procs.append(FakeProc(self.LINES))
            return procs[-1]
        code, _ = quiet(rj.main, ["render-here", "--bundle", "b.tgz", "--out", "o.mp4", "--sample", SAMPLE, "--claim", CLAIM],
                        popen_fn=popen, progress=P)
        self.assertEqual(code, rj.STOP)
        self.assertTrue(procs[0].killed)

    def test_a_failed_render_is_exit_1_with_the_reason(self):
        code, out = quiet(rj.main, ["render-here", "--bundle", "b.tgz", "--out", "o.mp4"],
                          popen_fn=lambda cmd: FakeProc(self.LINES[:2], code=1, err="Error: Could not find Chrome"))
        self.assertEqual(code, 1)
        self.assertIn("Could not find Chrome", json.loads(out)["error"])


if __name__ == "__main__":
    unittest.main()
