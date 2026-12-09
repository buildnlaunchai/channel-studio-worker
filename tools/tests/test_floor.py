"""073: the floor (an approved sample) and a long build kept between runs."""
import json
import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import floor  # noqa: E402


def runner(calls):
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == "curl" and "-o" in cmd:
            open(cmd[cmd.index("-o") + 1], "w").write("x")
        if cmd[0] == "tar" and "-czf" in cmd:
            open(cmd[cmd.index("-czf") + 1], "w").write("t")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


class Floor(unittest.TestCase):
    def test_floor_of_any_doc(self):
        fl = {"sample_id": "s1", "url": "https://pub/f.mp4"}
        self.assertEqual(floor.floor_of({"snapshot": {"golden": {"floor": fl}}}), fl)
        self.assertEqual(floor.floor_of({"guide": {"golden": {"floor": fl}}}), fl)
        self.assertIsNone(floor.floor_of({"guide": {"golden": {"recipe": {}}}}))

    def test_fetch_without_a_project_asks_to_rebuild_its_look(self):
        d = tempfile.mkdtemp()
        out = floor.fetch({"sample_id": "s1", "url": "https://pub/f.mp4"}, d, run=runner([]), hub_fn=lambda t, a: {})
        self.assertIsNone(out["project"])
        self.assertIn("rebuild its look", out["do"])

    def test_restore_takes_the_newest_progress_of_this_stage(self):
        d = tempfile.mkdtemp()
        ep = {"card": {"id": "e1", "stage_entered_at": "2026-12-09T01:00:00Z"}, "notes": [
            {"body": "Build in progress: https://pub/old.tgz (chapters 1–2 of 8)", "created_at": "2026-12-09T00:30:00Z"},
            {"body": "Build in progress: https://pub/a.tgz (chapters 1–3 of 8)", "created_at": "2026-12-09T01:10:00Z"},
            {"body": "Build in progress: https://pub/b.tgz (chapters 1–5 of 8)", "created_at": "2026-12-09T01:40:00Z"}]}
        p = os.path.join(d, "episode.json")
        json.dump(ep, open(p, "w"))
        calls = []
        got = floor.restore(p, os.path.join(d, "project"), run=runner(calls))
        self.assertEqual((got["done"], got["of"]), (5, 8))
        self.assertIn("https://pub/b.tgz", calls[0])
        ep["card"]["stage_entered_at"] = "2026-12-09T02:00:00Z"
        json.dump(ep, open(p, "w"))
        self.assertEqual(floor.restore(p, os.path.join(d, "project"), run=runner([])), {})
