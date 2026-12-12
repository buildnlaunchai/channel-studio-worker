import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


class UploadFailureTest(unittest.TestCase):
    def test_only_an_upload_error_moves_the_render_to_the_cloud(self):
        import sample_run as sr
        self.assertTrue(sr._upload_failure({"message": "The computer could not render this sample: Render on this Mac failed: upload refused: HTTP 500."}))
        self.assertFalse(sr._upload_failure({"message": "The computer could not render this sample: Remotion crashed."}))


if __name__ == "__main__":
    unittest.main()


class ShareTest(unittest.TestCase):
    """3 Dec 2026: what is ready goes up while the sample is made (smp-<id>-<part>), and sharing never fails it."""
    def test_share_uploads_and_never_raises(self):
        import tempfile, types
        root = tempfile.mkdtemp()
        calls = []
        def hub(tool, args):
            calls.append((tool, args))
            if tool == "upload_url":
                return {"signedUrl": "https://r2/put", "publicUrl": "https://pub/x.txt", "contentType": "text/plain"}
            return {}
        def run(cmd, **kw):
            calls.append(("run", cmd[0]))
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        import sample_run
        r = sample_run.Runner("s1", root=root, run=run, hub=hub, log=lambda m: None)
        os.makedirs(r.path(), exist_ok=True)
        r.save_state({"channel": "ch1"})
        with open(r.path("script.md"), "w") as fh:
            fh.write("L001 MARK: Hi.")
        self.assertEqual(r.share("script", r.path("script.md"), "txt"), "https://pub/x.txt")
        up = [a for t, a in calls if t == "upload_url"][0]
        self.assertEqual((up["file_name"], up["kind"], up["channel_id"]), ("smp-s1-script.txt", "sample", "ch1"))
        self.assertIsNone(r.share("voice", r.path("missing.wav")))
        def bad_hub(tool, args):
            raise RuntimeError("Hub down")
        r.hub_fn = bad_hub
        self.assertIsNone(r.share("script", r.path("script.md"), "txt"))


class TiledSampleTest(unittest.TestCase):
    """4 Dec 2026: a render agent older than 1.2.0 draws a 2.5D Depth sample in several tabs of one browser; the frames
    come out as a repeated grid. A tiled sample from the computer renders again in the cloud."""

    def runner(self, tiled):
        import json, tempfile, types
        import sample_run
        root = tempfile.mkdtemp()
        cmds = []

        def run(cmd, **kw):
            cmds.append(cmd)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        r = sample_run.Runner("s1", root=root, run=run, hub=lambda t, a: {}, log=lambda m: None)
        for d in ("review/pass1", "build", "stats"):
            os.makedirs(r.path(d), exist_ok=True)
        with open(r.path("review", "pass1", "pass1.md"), "w") as fh:
            fh.write("- Weak: the hand is late\n")
        for f in ("sets.json", "shots.json"):
            with open(r.path("build", f), "w") as fh:
                fh.write("{}")
        with open(r.path("job.json"), "w") as fh:
            json.dump({"job_id": "j1"}, fh)
        r.save_state({"quality": "final", "reviews": [1], "channel": "ch1", "guide_version": 1, "claim": "c1", "silent": True})
        r._depth = lambda project, st: None
        r.window = lambda: (0, 89)
        r.progress = lambda *a, **k: None
        r.sh = lambda cmd, what=None: None
        r.tiled_fn = lambda p: tiled
        return r, cmds

    def test_a_tiled_sample_from_the_computer_renders_in_the_cloud(self):
        r, cmds = self.runner([{"t": 0.5, "repeat": "41% x 35% of the frame"}])
        out = r.render("proj")
        self.assertEqual((out["where"], out["moved"]), ("cloud", True))
        self.assertTrue(any("render-here" in c for c in cmds))
        self.assertEqual(r.state()["tiled_on_computer"], 1)

    def test_a_clean_sample_from_the_computer_stays(self):
        r, cmds = self.runner([])
        out = r.render("proj")
        self.assertEqual(out["where"], "agent")
        self.assertFalse(any("render-here" in c for c in cmds))


class SamplePeopleTest(unittest.TestCase):
    """13 Dec 2026: a sample casts like a video (cast, then the Repertory, then Claude draws them)."""

    def _runner(self, rep, cast):
        import json
        import tempfile
        import sample_run
        root = tempfile.mkdtemp()
        r = sample_run.Runner("s1", root=root, run=lambda *a, **k: None, hub=lambda t, a: {}, log=lambda m: None)
        import os
        os.makedirs(r.path(), exist_ok=True)
        with open(r.path("repertory.json"), "w") as fh:
            json.dump(rep, fh)
        with open(r.path("characters.json"), "w") as fh:
            json.dump(cast, fh)
        return r

    def test_the_brief_names_the_repertory(self):
        r = self._runner({"supporting_repertory": True, "repertory": [{"name": "Vince", "roles": ["scam caller"]}]},
                         {"characters": []})
        text = r._people_brief()
        self.assertIn("Vince", text)
        self.assertIn("repertory.py people", text)

    def test_switch_off_means_claude_draws(self):
        r = self._runner({"supporting_repertory": False, "repertory": []}, {"characters": [{"key": "a"}]})
        self.assertIn("drawn by you", r._people_brief())
