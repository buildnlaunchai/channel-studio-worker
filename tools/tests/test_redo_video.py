"""Hub batch 4, phase 2 (v41): Redo video — tools/redo_video.py reads get_episode's video_version and says what the
version keeps and makes again; the task files tell a run to use it. No network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import redo_video as rv  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


def ep(frm, n=2, mode="standard", stage=None, prev_url="https://pub/r1.mp4", note=None):
    return {"mode": mode, "card": {"stage": stage or rv.start_stage(frm, mode) if frm else "review"},
            "video_version": {"n": n, "redo": n > 1, "redo_from": frm, "audio_only": frm if frm in ("sfx", "music") else None,
                              "note": note, "guide_version": 4,
                              "previous": [{"n": n - 1, "final_render_url": prev_url, "uploaded_at": "2026-11-20T10:00:00Z",
                                            "youtube_url": "https://youtu.be/a"}] if n > 1 else []}}


class Plan(unittest.TestCase):
    def test_not_a_redo(self):
        self.assertEqual(rv.plan({"video_version": {"n": 1}}), {"redo": False, "n": 1})
        self.assertEqual(rv.plan({}), {"redo": False, "n": 1})

    def test_start_stages(self):
        self.assertEqual(rv.start_stage("build", "standard"), "animation")
        self.assertEqual(rv.start_stage("build", "reference"), "build")
        for frm in ("render", "sfx", "music"):
            self.assertEqual(rv.start_stage(frm, "standard"), "render")
        self.assertEqual(rv.start_stage("voice", "reference"), "voice")

    def test_voice_keeps_script_and_plan(self):
        p = rv.plan(ep("voice", note="Use the new narrator"))
        self.assertTrue(p["redo"])
        self.assertEqual((p["n"], p["start_stage"], p["this_stage"], p["note"]), (2, "voice", "voice", "Use the new narrator"))
        self.assertEqual(p["keep"], ["script", "plan"])
        self.assertTrue(any(x.startswith("voice (every line") for x in p["redo_parts"]))
        self.assertIsNone(p["picture_url"])
        self.assertFalse(p["after_start"])

    def test_reference_build_has_no_plan(self):
        p = rv.plan(ep("build", mode="reference"))
        self.assertEqual(p["start_stage"], "build")
        self.assertNotIn("plan", p["keep"])
        self.assertIn("build", p["redo_parts"])

    def test_render_never_reuses_old_chunks(self):
        p = rv.plan(ep("render"))
        self.assertIn("the animation source", p["keep"])
        self.assertTrue(any("never reuse a chunk" in s for s in p["steps"]))

    def test_sfx_only_puts_new_audio_on_the_old_picture(self):
        p = rv.plan(ep("sfx", n=3, prev_url="https://pub/r2.mp4"))
        self.assertEqual(p["audio_only"], "sfx")
        self.assertEqual(p["picture_url"], "https://pub/r2.mp4")
        joined = "\n".join(p["steps"])
        self.assertIn("tools/sfx.py fill", joined)
        self.assertIn("tools/sfx.py mux work/old-render.mp4", joined)
        self.assertIn("Video V3's render", joined)
        self.assertNotIn("music_cues.py", joined)
        self.assertIn("the picture (the previous version's final render)", p["keep"])

    def test_music_only_remakes_the_cues(self):
        p = rv.plan(ep("music"))
        joined = "\n".join(p["steps"])
        for cmd in ("music_cues.py plan work/plan/final_plan.json", "music_cues.py loops work/plan/final_plan.json",
                    "music_cues.py build work/plan/final_plan.json", "music_cues.py save work/plan/final_plan.json", "sfx.py mux"):
            self.assertIn(cmd, joined)
        self.assertNotIn("sfx.py fill", joined)

    def test_audio_only_without_a_picture_is_a_problem(self):
        p = rv.plan(ep("music", prev_url=None))
        self.assertIn("problem", p)

    def test_later_stage_of_a_redo(self):
        p = rv.plan(ep("voice", stage="animation"), "animation")
        self.assertTrue(p["after_start"])
        self.assertIn("tools/characters.py fetch", p["steps"][0])

    def test_never_touches_the_old_version_or_youtube(self):
        p = rv.plan(ep("script"))
        self.assertTrue(any("YouTube" in s for s in p["never"]))
        self.assertTrue(any("earlier version" in s for s in p["never"]))

    def test_every_option_has_parts(self):
        for frm in ("script", "voice", "build", "render", "sfx", "music"):
            for mode in ("standard", "reference"):
                keep, redo = rv.parts(frm, mode)
                self.assertTrue(redo and "QC" in redo, (frm, mode))
        with self.assertRaises(ValueError):
            rv.parts("nope", "standard")

    def test_cli(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(ep("sfx"), fh)
        try:
            r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "redo_video.py"), "plan", fh.name, "--stage", "render"],
                               capture_output=True, text=True)
        finally:
            os.unlink(fh.name)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["audio_only"], "sfx")


class Docs(unittest.TestCase):
    def test_task_files_send_runs_to_the_tool(self):
        with open(os.path.join(ROOT, "tasks", "production-worker.md"), encoding="utf-8") as fh:
            prod = fh.read()
        with open(os.path.join(ROOT, "tasks", "reference-build.md"), encoding="utf-8") as fh:
            ref = fh.read()
        self.assertIn("### Redo video", prod)
        self.assertIn("tools/redo_video.py plan", prod)
        self.assertIn("tools/redo_video.py plan", ref)


if __name__ == "__main__":
    unittest.main()
