"""Tests for tools/progress.py (worker contract 22, docs/WORKER_CONTRACT.md
§3.13): the whole-analysis percent of each step, stop (exit 3) when the Hub
says so, a failed Hub call never stops the work, the download streams with
progress, stops on a cancel (and deletes the partial file) and resumes a
broken connection; the task files use it.
"""
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import progress  # noqa: E402

REF = "0b6f2f8e-3c1a-4d2e-9f7a-5b1c2d3e4f50"
CLAIM = "11111111-2222-4333-8444-555555555555"
BODY = bytes(range(256)) * 400          # 102,400 bytes


class Server:
    """A local file server: Range support (206) and, optionally, one dropped connection."""

    def __init__(self, drop_once_at=None, ranges=True):
        state = {"drop": drop_once_at, "requests": []}
        self.state = state

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                rng = self.headers.get("Range")
                state["requests"].append(rng)
                start = int(rng.split("=")[1].split("-")[0]) if (rng and ranges) else 0
                data = BODY[start:]
                self.send_response(206 if start else 200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if state["drop"] is not None:
                    cut, state["drop"] = state["drop"], None
                    self.wfile.write(data[:cut])
                    self.wfile.flush()
                    self.connection.shutdown(2)
                    return
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/video.mp4"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = fn(*a, **k)
    return code, buf.getvalue()


class Percent(unittest.TestCase):
    def test_each_step_starts_where_the_last_ended(self):
        self.assertEqual([progress.percent_of(s) for s, _, _ in progress.STEPS], [0, 30, 55, 70, 80, 90])
        self.assertEqual(progress.percent_of("downloading", 0.5), 15)
        self.assertEqual(progress.percent_of("downloading", 1), 30)
        self.assertEqual(progress.percent_of("writing_analysis", 1), 100)
        self.assertEqual(progress.percent_of("measuring_cuts", 7), 55)   # clamped
        with self.assertRaises(ValueError):
            progress.percent_of("thinking")

    def test_the_steps_are_the_contract_ones(self):
        self.assertEqual([s for s, _, _ in progress.STEPS],
                         ["downloading", "measuring_cuts", "sampling_frames", "measuring_hook", "measuring_sound", "writing_analysis"])
        self.assertEqual(progress.SESSION_STEPS, ("reading", "looking", "checking_guide", "searching_voices", "writing_reply"))

    def test_sizes(self):
        self.assertEqual([progress.fmt_size(n) for n in (3_400_000_000, 820_000_000, 5000, 12)], ["3.4 GB", "820 MB", "5 KB", "12 B"])


class Commands(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.answers = []
        self._hub = progress.hub

        def fake(tool, args):
            self.calls.append((tool, args))
            return self.answers.pop(0) if self.answers else {"stop": False}
        progress.hub = fake

    def tearDown(self):
        progress.hub = self._hub

    def test_ref_sends_the_whole_analysis_percent_and_goes_on(self):
        code, out = quiet(progress.main, ["ref", REF, CLAIM, "measuring_cuts", "--part", "0.4", "--detail", "12 of 30 shots"])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, [("reference_progress", {"reference_id": REF, "claim_id": CLAIM, "step": "measuring_cuts",
                                                              "percent": 40, "detail": "12 of 30 shots"})])

    def test_ref_stop_is_exit_3(self):
        self.answers = [{"stop": True, "reason": "cancelled", "message": "A person cancelled this analysis."}]
        code, out = quiet(progress.main, ["ref", REF, CLAIM, "sampling_frames"])
        self.assertEqual(code, progress.STOP)
        self.assertEqual(json.loads(out)["reason"], "cancelled")

    def test_a_failed_hub_call_never_stops_the_work(self):
        self.answers = [None]
        progress.hub = lambda tool, args: None
        code, out = quiet(progress.main, ["ref", REF, CLAIM, "measuring_sound"])
        self.assertEqual(code, 0)
        self.assertIn("going on", out)

    def test_no_claim_id_skips_the_report(self):
        code, out = quiet(progress.main, ["ref", REF, "", "downloading"])
        self.assertEqual((code, self.calls), (0, []))
        self.assertIn("before v23", out)

    def test_session_step_and_stop(self):
        code, _ = quiet(progress.main, ["session", "sid-1", "searching_voices", "--percent", "40", "--detail", "Rosa"])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls[-1], ("studio_progress", {"session_id": "sid-1", "step": "searching_voices", "percent": 40.0, "detail": "Rosa"}))
        self.answers = [{"status": "ended", "stop": True}]
        code, _ = quiet(progress.main, ["session", "sid-1", "writing_reply"])
        self.assertEqual(code, progress.STOP)

    def test_a_detail_that_looks_like_a_number_stays_text(self):
        # hub() sends one JSON object, so bin/hub never turns "42" into a number.
        seen = {}

        def run(cmd, **kw):
            seen["arg"] = cmd[2]

            class P:
                returncode = 0
                stdout = '{"stop": false}'
            return P()
        real = progress.subprocess.run
        progress.subprocess.run = run
        progress.hub = self._hub
        try:
            progress.report_ref(REF, CLAIM, "measuring_cuts", 0, "42")
        finally:
            progress.subprocess.run = real
        self.assertEqual(json.loads(seen["arg"])["detail"], "42")


class Download(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.out = os.path.join(self.dir, "video")
        self.reports = []

    def tearDown(self):
        for f in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, f))
        os.rmdir(self.dir)

    def report(self, answers=None):
        answers = list(answers or [])

        def r(part, detail):
            self.reports.append((round(part, 3), detail))
            return answers.pop(0) if answers else {"stop": False}
        return r

    def test_streams_the_file_with_progress(self):
        srv = Server()
        try:
            code, _ = quiet(progress.download, srv.url, self.out, report=self.report(), every=0, chunk=25_600)
        finally:
            srv.close()
        self.assertEqual(code, 0)
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(), BODY)
        parts = [p for p, _ in self.reports]
        self.assertEqual(parts[0], 0.0)
        self.assertEqual(parts[-1], 1.0)
        self.assertEqual(parts, sorted(parts), "the bar only moves forward")
        self.assertIn((0.5, "51 KB of 102 KB"), self.reports)

    def test_a_cancel_stops_it_and_deletes_the_partial_file(self):
        srv = Server()
        try:
            code, out = quiet(progress.download, srv.url, self.out, every=0, chunk=10_240,
                              report=self.report([{"stop": False}, {"stop": False}, {"stop": True, "reason": "cancelled"}]))
        finally:
            srv.close()
        self.assertEqual(code, progress.STOP)
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual(json.loads(out.strip().splitlines()[-1])["reason"], "cancelled")
        self.assertEqual(len(self.reports), 3, "no more reports after the stop")

    def test_a_cancel_before_it_starts(self):
        code, _ = quiet(progress.download, "http://127.0.0.1:9/never", self.out, report=self.report([{"stop": True, "reason": "removed"}]))
        self.assertEqual(code, progress.STOP)
        self.assertEqual(len(self.reports), 1)

    def test_a_broken_connection_resumes_where_it_stopped(self):
        srv = Server(drop_once_at=40_000)
        try:
            code, _ = quiet(progress.download, srv.url, self.out, report=self.report(), every=1e9, chunk=8_192, sleep=lambda s: None)
        finally:
            srv.close()
        self.assertEqual(code, 0)
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(), BODY)
        self.assertEqual(srv.state["requests"][0], None)
        self.assertTrue(srv.state["requests"][1].startswith("bytes="), srv.state["requests"])

    def test_a_server_without_ranges_starts_over(self):
        srv = Server(drop_once_at=30_000, ranges=False)
        try:
            code, _ = quiet(progress.download, srv.url, self.out, report=self.report(), every=1e9, chunk=8_192, sleep=lambda s: None)
        finally:
            srv.close()
        self.assertEqual(code, 0)
        with open(self.out, "rb") as f:
            self.assertEqual(f.read(), BODY)

    def test_three_failures_delete_the_partial_file(self):
        code, out = quiet(progress.download, "http://127.0.0.1:9/never", self.out, report=self.report(), sleep=lambda s: None)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.out))
        self.assertIn("failed 3 times", out)


class TaskFiles(unittest.TestCase):
    def read(self, *p):
        with open(os.path.join(REPO, *p)) as f:
            return f.read()

    def test_the_analysis_reports_every_step_and_stops_cleanly(self):
        t = self.read("tasks", "reference-analyze.md")
        self.assertIn("tools/progress.py download", t)
        for step, _, _ in progress.STEPS[1:]:
            self.assertIn(f"tools/progress.py ref $REF $CLAIM {step}", t, step)
        self.assertIn("exit code 3", t)
        self.assertIn('"claim_id"', t)
        self.assertIn("never call `reference_save_analysis`", t)

    def test_the_chat_says_what_claude_does_and_stops_on_end_chat(self):
        t = self.read("tasks", "studio-session.md")
        self.assertIn("tools/progress.py session $SID", t)
        self.assertIn("exit code 3", t)

    def test_bin_hub_knows_the_new_tools_and_they_are_not_writes(self):
        h = self.read("bin", "hub")
        for tool in ("reference_progress", "studio_progress"):
            self.assertIn(f'"{tool}":', h)
            self.assertNotIn(f'"{tool}", ', h.split("WRITE_TOOLS = {", 1)[1].split("}", 1)[0])

    def test_the_contract_copy_has_section_3_13(self):
        self.assertIn("### 3.13 New in contract 22: cancel and progress in the Studio", self.read("docs", "WORKER_CONTRACT.md"))


if __name__ == "__main__":
    unittest.main()
