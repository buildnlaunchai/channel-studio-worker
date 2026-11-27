"""Contract 24 (§3.15, fast and controllable samples): bin/hub knows the new
tools (and which are writes), and tools/sample_timings.py merges every
tool's timing file into the `timings` sample_save takes.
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
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import sample_timings  # noqa: E402

NEW_TOOLS = ("el_voices_sync", "asset_cache_get", "asset_cache_put", "render_job_create", "render_job_poll")
WRITES = ("el_voices_sync", "render_job_create", "sample_claim", "sample_save", "sample_fail")
# hub batch 5: asset_cache_put is an upsert by hash, repeat-safe by itself: no request_id (never a 409 "still running")
REPEAT_SAFE = ("asset_cache_put",)
READS = ("asset_cache_get", "render_job_poll", "sample_progress")


class BinHub(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(REPO, "bin", "hub")) as f:
            self.h = f.read()
        self.writes = self.h.split("WRITE_TOOLS = {", 1)[1].split("}", 1)[0]

    def test_the_new_tools_are_known(self):
        for t in NEW_TOOLS:
            self.assertIn(f'"{t}":', self.h, t)

    def test_writes_and_reads(self):
        for t in WRITES:
            self.assertIn(f'"{t}"', self.writes, t)
        for t in READS + REPEAT_SAFE:
            self.assertNotIn(f'"{t}"', self.writes, t)

    def test_the_new_kinds_and_arguments_are_documented(self):
        for s in ("asset_cache", "render_bundle", "suggestion", "qc=", "timings=", "render_job_id", "options"):
            self.assertIn(s, self.h, s)


class Timings(unittest.TestCase):
    def test_collect_and_mark(self):
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "tts.json"), "w") as f:
                json.dump({"lines": 6, "cached": 2, "made": 4, "chars": 300, "seconds": 7.94}, f)
            with open(os.path.join(d, "sfx.json"), "w") as f:
                json.dump({"cues": 5, "cached": 5, "made": 0, "library": 0, "seconds": 1.2, "credits": 0}, f)
            with open(os.path.join(d, "wait.json"), "w") as f:
                json.dump({"wait_s": 52.0, "where": "agent", "moved": False}, f)
            with open(os.path.join(d, "broken.json"), "w") as f:
                f.write("{not json")
            with redirect_stdout(io.StringIO()):
                sample_timings.main(["mark", d, "Script writing", "--seconds", "41.3", "--note", "reused the script"])
                sample_timings.main(["collect", d, "--json", os.path.join(d, "..", os.path.basename(d) + "-t.json")])
            out = sample_timings.collect(d)
            self.assertEqual(sorted(out["detail"]), ["script_writing", "sfx", "tts", "wait"])
            self.assertIn("tts 7.9 s (2 of 6 lines cached)", out["summary"])
            self.assertIn("sfx 1.2 s (5 of 5 cues cached)", out["summary"])
            self.assertIn("wait 52.0 s (agent)", out["summary"])
            self.assertEqual(out["detail"]["script_writing"], {"seconds": 41.3, "note": "reused the script"})
        finally:
            shutil.rmtree(d)
            p = d + "-t.json"
            if os.path.exists(p):
                os.remove(p)

    def test_a_missing_folder_is_empty_not_an_error(self):
        self.assertEqual(sample_timings.collect("/nonexistent/stats"), {"detail": {}, "summary": ""})


if __name__ == "__main__":
    unittest.main()
