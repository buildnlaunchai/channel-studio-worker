"""110 (18 Dec 2026): a stopped sample carries on from its last finished step. A run keeps a checkpoint on the Hub
after the voice, the sound and each look at the frames; Retry from this step brings it back."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sample_run  # noqa: E402


class FakeHub:
    """upload_url + a bucket on disk; curl PUT / GET copy files; sample_source answers what sample_source_save kept."""

    def __init__(self, root):
        self.bucket = os.path.join(root, "bucket")
        os.makedirs(self.bucket)
        self.sources = {}
        self.calls = []

    def hub(self, tool, args):
        self.calls.append((tool, args))
        if tool == "upload_url":
            return {"signedUrl": "put://" + args["file_name"], "publicUrl": "get://" + args["file_name"], "key": "ytch/" + args["file_name"],
                    "contentType": "application/gzip"}
        if tool == "sample_source_save":
            self.sources[args["sample_id"]] = args["r2_url"]
            return {"ok": True}
        if tool == "sample_source":
            return {"id": args["sample_id"], "source_url": self.sources.get(args["sample_id"]), "stopped_at_step": "building"}
        return {}

    def run(self, cmd, **kw):
        if cmd[0] == "curl":
            if "--upload-file" in cmd:
                src, url = cmd[cmd.index("--upload-file") + 1], cmd[-1]
                shutil.copy2(src, os.path.join(self.bucket, url.split("://", 1)[1]))
                return types.SimpleNamespace(returncode=0, stdout="", stderr="")
            dst, url = cmd[cmd.index("-o") + 1], cmd[-1]
            p = os.path.join(self.bucket, url.split("://", 1)[1])
            if not os.path.exists(p):
                return types.SimpleNamespace(returncode=22, stdout="", stderr="404")
            shutil.copy2(p, dst)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[0] == "tar":
            return subprocess.run(cmd, capture_output=True, text=True)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")


def write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


class ResumeTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.fake = FakeHub(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def runner(self, sid):
        r = sample_run.Runner(sid, root=os.path.join(self.root, "work"), run=self.fake.run, hub=self.fake.hub, log=lambda m: None)
        os.makedirs(r.path(), exist_ok=True)
        return r

    def stopped_run(self):
        """The first run: script, voice, sound, the subjects and one look at the frames, then it went quiet."""
        a = self.runner("a")
        a.save_state({"sample": "a", "channel": "ch", "claim": "c1", "voice_mode": "voice", "quality": "best", "options": {}})
        write(a.path("script.md"), "L001 NARRATOR: Nouns and verbs!")
        write(a.path("vo", "vo.wav"), "wav")
        write(a.path("vo", "timeline.json"), "{}")
        write(a.path("build", "recipe.json"), json.dumps({"schema": "ytch.recipe/1", "shots": []}))
        a.checkpoint("voicing")
        write(a.path("master.wav"), "master")
        a.checkpoint("sound")
        proj = os.path.join(self.root, "proj")
        write(os.path.join(proj, "src", "this-video", "Shot1.tsx"), "export const Shot1 = () => null;")
        write(os.path.join(proj, "node_modules", "big", "index.js"), "huge")
        st = a.state()
        st.update({"project": proj, "asset_passes": [1, 2, 3], "reviews": [1]})
        a.save_state(st)
        for n in (1, 2, 3):
            write(a.path("assets", f"pass{n}", f"pass{n}.md"), "## orca\n\n- Weak: fin\n- Change: bigger\n")
        write(a.path("review", "pass1", "pass1.md"), "## S1\n\n- caption too small, made it bigger\n")
        a.checkpoint("building")
        return a

    def test_checkpoint_keeps_script_audio_project_and_notes(self):
        self.stopped_run()
        self.assertIn("a", self.fake.sources)
        b = self.runner("b")
        st = {"sample": "b", "channel": "ch", "claim": "c2", "voice_mode": "voice", "quality": "best", "options": {}}
        res = b._resume_setup({"of": "a", "step": "building"}, st)
        self.assertEqual(res["from"], "a")
        self.assertTrue(res["script_kept"] and res["voice_kept"] and res["sound_kept"])
        self.assertEqual(open(b.path("script.md")).read(), "L001 NARRATOR: Nouns and verbs!")
        self.assertTrue(os.path.isfile(b.path("master.wav")))
        self.assertTrue(os.path.isfile(b.path("build", "recipe.json")))
        self.assertTrue(os.path.isfile(os.path.join(res["project"], "src", "this-video", "Shot1.tsx")))
        self.assertFalse(os.path.exists(os.path.join(res["project"], "node_modules")))
        self.assertFalse(os.path.exists(os.path.join(res["project"], "_resume")))
        self.assertEqual(st["asset_passes"], [1, 2, 3])
        self.assertEqual(st["reviews"], [1])
        self.assertTrue(os.path.isfile(b.path("review", "pass1", "pass1.md")))
        self.assertFalse(res["reviewed"])          # it had not reached the render: Best still looks twice
        self.assertIn("carry on", res["do"])

    def test_voice_and_sound_return_at_once_and_the_asset_gate_opens(self):
        self.stopped_run()
        b = self.runner("b")
        st = {"sample": "b", "channel": "ch", "claim": "c2", "voice_mode": "voice", "quality": "best", "options": {}}
        st["resume"] = b._resume_setup({"of": "a"}, st)
        b.save_state(st)
        steps = []
        b.progress = lambda step, part=None, detail=None: steps.append((step, detail))
        self.assertTrue(b.voice()["kept"])
        self.assertTrue(b.sound()["kept"])
        self.assertIn(("voicing", "Voice kept from the stopped run"), steps)
        b._asset_gate(b.state())             # no Exit: the stopped run drew and compared the subjects

    def test_nothing_kept_makes_it_as_new(self):
        b = self.runner("b")
        st = {"sample": "b", "channel": "ch", "claim": "c2", "voice_mode": "voice", "quality": "draft", "options": {}}
        res = b._resume_setup({"of": "nothing-here"}, st)
        self.assertFalse(res["project"] or res["voice_kept"] or res["sound_kept"])
        self.assertIn("as new", res["do"])
        with self.assertRaises(sample_run.Exit):
            b.save_state(st)
            b._asset_gate(b.state())

    def test_a_chain_of_retries_falls_back_to_the_first(self):
        self.stopped_run()
        b = self.runner("c")
        st = {"sample": "c", "channel": "ch", "claim": "c3", "voice_mode": "voice", "quality": "draft", "options": {}}
        res = b._resume_setup({"of": "b-made-nothing", "first": "a"}, st)
        self.assertEqual(res["from"], "a")
        self.assertTrue(res["voice_kept"])

    def test_a_checkpoint_that_cannot_go_up_never_fails(self):
        a = self.runner("a")
        a.save_state({"sample": "a", "channel": "ch", "claim": "c1", "voice_mode": "voice", "quality": "best", "options": {}})
        a.hub_fn = lambda tool, args: (_ for _ in ()).throw(RuntimeError("Hub down"))
        self.assertIsNone(a.checkpoint("voicing"))
        self.assertEqual(a.state()["done"], ["voicing"])


if __name__ == "__main__":
    unittest.main()


class ScriptKeptTest(unittest.TestCase):
    """19 Dec 2026: an improve or a retry that kept the script says so at once (Script done), never 'writing'."""

    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_kept_script_is_reported(self):
        r = sample_run.Runner("x", root=os.path.join(self.root, "work"), run=lambda *a, **k: None, hub=lambda *a: {}, log=lambda m: None)
        os.makedirs(r.path(), exist_ok=True)
        self.assertIsNone(r._script_kept_detail({}))
        self.assertIsNone(r._script_kept_detail({"improve": {"of": "p"}}))        # the parent had no script: one is written
        write(r.path("script.md"), "L001 NARRATOR: hi")
        self.assertEqual(r._script_kept_detail({"improve": {"of": "p"}}), "Script kept from the sample being improved")
        self.assertEqual(r._script_kept_detail({"resume": {"script_kept": True}}), "Script kept from the stopped run")
        self.assertIsNone(r._script_kept_detail({"resume": {"script_kept": False}}))
