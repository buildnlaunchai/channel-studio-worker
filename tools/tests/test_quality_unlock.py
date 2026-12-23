"""Quality unlock (Phase 1 of hub batch 1): the kits are a starting point, the pinned toolchain, Best
samples with two still-review passes, the sample's plumbing in tools/sample_run.py, and the WebGL
render path. No network, no Remotion: the tools that would run are faked."""
import glob
import json
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))

import numpy as np  # noqa: E402

import png_io  # noqa: E402
import render_job  # noqa: E402
import sample_run  # noqa: E402
import stills_review  # noqa: E402
import toolchain  # noqa: E402


def read(p):
    with open(os.path.join(REPO, p), encoding="utf-8") as fh:
        return fh.read()


class Prompts(unittest.TestCase):
    @unittest.skipUnless(os.path.isdir(os.path.join(REPO, "kits", "debtland")),
                         "Caparison's own channel kits are left out of the Snowy Studio worker (make_worker_repo.py)")
    def test_every_kit_guide_is_a_starting_point(self):
        guides = glob.glob(os.path.join(REPO, "kits", "*", "GUIDE.md"))
        self.assertGreaterEqual(len(guides), 8)
        for g in guides:
            text = open(g, encoding="utf-8").read()
            self.assertIn("A starting point, not a cage", text, g)
            self.assertIn("docs/ART_DIRECTION.md", text, g)

    def test_no_prompt_forbids_restyling_the_kit(self):
        for p in ("CLAUDE.md", "tasks/production-worker.md", "tasks/studio-sample.md", "tasks/reference-build.md"):
            t = read(p)
            self.assertNotIn("never rebuild or restyle it", t, p)
            self.assertNotIn("no stills comparison and no extra review pass", t, p)

    def test_art_direction_allows_the_rich_techniques_and_keeps_safety(self):
        t = read("docs/ART_DIRECTION.md")
        for w in ("gradients", "glow", "blur", "soft shadows", "rim light", "grain", "Guide's Look", "gsap", "three",
                  "@remotion/lottie", "2.5D", "3 flashes", "likeness"):
            self.assertIn(w, t)

    def test_animation_may_improve_visuals_not_story(self):
        t = read("tasks/production-worker.md")
        self.assertIn('"improved"', t)
        self.assertIn("follow its **story** exactly", t)

    def test_sample_prompt_is_mostly_art_and_story(self):
        t = read("tasks/studio-sample.md")
        self.assertIn("tools/sample_run.py", t)
        # 8 Dec 2026 (Snowy Studio, reference first): this file is the whole job, so it carries the art direction
        # itself (the Guide's Style is the brief, the reference at full size, the floor) instead of pointing to
        # docs/ART_DIRECTION.md; it still stays short, with the plumbing in tools/sample_run.py
        self.assertIn("The Guide's Style is your brief", t)
        self.assertLess(len(t.split()), 3500, "the sample prompt should stay short: the plumbing lives in tools/sample_run.py")
        for plumbing in ("--fail-json", "--cues-out", "render-here --bundle", "sample_timings.py collect"):
            self.assertNotIn(plumbing, t)


class Toolchain(unittest.TestCase):
    def project(self, deps, rv="4.0.543"):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "package.json"), "w") as fh:
            json.dump({"dependencies": {"remotion": rv, **deps}}, fh)
        return d

    def test_resolve_adds_companions_and_follows_remotion(self):
        got = toolchain.resolve(["three"], "4.0.543")
        self.assertEqual(got, {"three": "0.187.0", "@react-three/fiber": "8.18.0", "@remotion/three": "4.0.543"})
        self.assertEqual(toolchain.resolve(["@remotion/lottie"], "4.0.543")["lottie-web"], "5.13.0")

    def test_unknown_package_is_refused(self):
        with self.assertRaises(toolchain.ToolchainError):
            toolchain.resolve(["left-pad"], "4.0.543")

    def test_add_runs_npm_with_exact_versions(self):
        d = self.project({})
        calls = []
        res = toolchain.add(d, ["gsap"], run=lambda a, **k: calls.append(a) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
        self.assertIn("--save-exact", calls[0])
        self.assertIn("gsap@3.15.1", calls[0])
        self.assertEqual(res["added"], {"gsap": "3.15.1"})

    def test_check_finds_loose_and_unknown_versions(self):
        ok = toolchain.check(self.project({"gsap": "3.15.1", "@remotion/three": "4.0.543", "@fontsource/inter": "^5.3.0"}))
        self.assertTrue(ok["ok"], ok)
        bad = toolchain.check(self.project({"gsap": "^3.15.1", "@remotion/three": "4.0.500", "lodash": "4.0.0"}))
        self.assertFalse(bad["ok"])
        self.assertEqual(len(bad["problems"]), 3)

    def test_3d_only_with_a_gpu_agent(self):
        self.assertFalse(toolchain.can_3d({"sample": {"render": {"agent_online": False}}})["ok"])
        self.assertTrue(toolchain.can_3d({"sample": {"render": {"agent_online": True, "agent": {"platform": "darwin"}}}})["ok"])
        self.assertFalse(toolchain.can_3d({"sample": {"render": {"agent_online": True, "agent": {"platform": "linux"}}}})["ok"])

    def test_uses_3d_reads_the_imports(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "src"))
        with open(os.path.join(d, "src", "A.tsx"), "w") as fh:
            fh.write("import { ThreeCanvas } from '@remotion/three';\n")
        with open(os.path.join(d, "src", "B.tsx"), "w") as fh:
            fh.write("import gsap from 'gsap';\n")
        self.assertEqual(toolchain.uses_3d(d), [os.path.join("src", "A.tsx")])


class RenderSpec(unittest.TestCase):
    def test_best_is_1080p_with_a_low_crf(self):
        s = render_job.render_spec("Sample", [0, 899], quality="best")
        self.assertEqual((s["out_width"], s["out_height"], s["crf"], s["video_bitrate"]), (1920, 1080, 16, "20M"))
        self.assertFalse(s["webgl"])
        self.assertTrue(render_job.render_spec("Sample", [0, 899], quality="draft", webgl=True)["webgl"])
        self.assertEqual(render_job.render_spec("Sample", [0, 899], quality="draft")["out_height"], 720)

    def test_the_cloud_renders_webgl_with_swangle(self):
        src = read("ytch-render-agent/lib/render.mjs")
        self.assertIn("spec.webgl || spec.depth ? 'swangle' : 'swiftshader'", src)


class StillsReview(unittest.TestCase):
    def test_frames_are_the_middle_of_each_shot(self):
        recipe = {"shots": [{"start_s": 0, "end_s": 4}, {"start_s": 4, "end_s": 10}, {"start_s": 10, "end_s": 30}]}
        self.assertEqual(stills_review.pick_frames([0, 899], recipe, 8), [60, 210, 600])
        self.assertEqual(len(stills_review.pick_frames([0, 899], None, 6)), 6)
        many = {"shots": [{"start_s": i, "end_s": i + 1} for i in range(30)]}
        self.assertEqual(len(stills_review.pick_frames([0, 899], many, 8)), 8)

    def test_check_flags_flat_and_dark_frames(self):
        d = tempfile.mkdtemp()
        flat = np.full((90, 160, 4), 10, np.uint8)
        flat[..., 3] = 255
        png_io.write_png(os.path.join(d, "still-00001.png"), flat)
        rich = np.zeros((90, 160, 4), np.uint8)
        rich[..., 3] = 255
        rng = np.random.default_rng(1)
        rich[..., :3] = (np.linspace(40, 220, 160)[None, :, None] + rng.integers(0, 40, (90, 160, 1))).astype(np.uint8)
        png_io.write_png(os.path.join(d, "still-00002.png"), rich)
        res = stills_review.check(d)
        self.assertEqual(res["flagged"], 1)
        self.assertIn("too dark to read", res["stills"][0]["flags"])
        self.assertEqual(res["stills"][1]["flags"], [])

    def test_sheet_and_compare(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        for d, v in ((a, 40), (b, 200)):
            for f in (10, 20):
                img = np.full((108, 192, 4), v, np.uint8)
                img[..., 3] = 255
                png_io.write_png(os.path.join(d, f"still-{f:05d}.png"), img)
        out = os.path.join(a, "sheet.png")
        stills_review.sheet(stills_review._stills(a), out, cols=2, width=96)
        self.assertEqual(png_io.read_rgba(out).shape[1], 2 * 96 + 3 * 8)
        res = stills_review.compare(a, b, os.path.join(b, "cmp.png"), width=96)
        self.assertEqual(res["frames"], ["00010", "00020"])


def _write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


class FakeTools:
    """Plays the tools sample_run calls: writes the files they would, answers with their exit codes."""

    def __init__(self, w, codes=None):
        self.w, self.codes, self.calls = w, codes or {}, []

    def __call__(self, cmd, **kw):
        tool = os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0]
        sub = cmd[2] if len(cmd) > 2 else ""
        self.calls.append((tool, sub, cmd))
        code = self.codes.get((tool, sub), 0)
        out = ""
        j = lambda p, o: _write(os.path.join(self.w, p), json.dumps(o))  # noqa: E731
        if (tool, sub) == ("reference.py", "script"):
            j("speakers.json", {"voices_to_make": self.codes.get("voices_to_make", [])})
        elif (tool, sub) == ("reference.py", "sample-window"):
            out = json.dumps({"start_s": 0.0, "end_s": 30.0})
        elif (tool, sub) == ("render_job.py", "create"):
            j("job.json", {"job_id": "job-1"})
        elif (tool, sub) == ("render_job.py", "wait"):
            j("wait.json", {"output_key": "ytch/samples/2026-11/x-sample.mp4"})
        elif (tool, sub) == ("reference.py", "qc"):
            j("safety.json", {"ok": True, "speech": {"narration": "planned", "speech_present": True, "lines": 4, "lines_voiced": 4}})
        elif cmd[0] == "tar" and "-czf" in cmd:
            _write(cmd[cmd.index("-czf") + 1], "tgz")
        elif cmd[0] == "curl" and "-o" in cmd:
            _write(cmd[cmd.index("-o") + 1], "tgz")
        elif tool == "stills_review.py" and sub == "shoot":
            o = cmd[cmd.index("--out") + 1]
            n = cmd[cmd.index("--pass") + 1]
            os.makedirs(o, exist_ok=True)
            _write(os.path.join(o, f"pass{n}.md"), "## Frame 60\n\n- Weak:\n- Change:\n")
            j(os.path.relpath(os.path.join(o, "check.json"), self.w), {"ok": True})
        return types.SimpleNamespace(returncode=code, stdout=out, stderr="")

    def ran(self, tool, sub=None):
        return [c for t, s, c in self.calls if t == tool and (sub is None or s == sub)]


class SampleRun(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.w = sample_run.wdir("s1", self.root)
        self.hub_calls = []

    def hub(self, quality="draft", refuse=None, improve=None, snapshot=None):
        def fn(tool, args):
            self.hub_calls.append((tool, args))
            if tool == "sample_claim" and refuse:
                raise RuntimeError(refuse)
            if tool == "start_run":
                return "run-1"
            if tool == "sample_claim":
                return {"sample": {"claim_id": "c1", "channel_id": "ch1", "guide_version": 3, "idea": "The printer that prints tomorrow",
                                   "options": {"voice": {"mode": "cast"}, "sfx": False, "music": True, "quality": quality,
                                               **({"improve": improve} if improve else {})},
                                   "render": {"agent_online": True, "agent": {"platform": "darwin"}}}, "snapshot": snapshot or {"cast": []}}
            if tool == "upload_url":
                return {"signedUrl": "https://r2/put", "key": "ytch/samples/k.mp4", "contentType": "video/mp4", "publicUrl": "https://pub/k"}
            if tool == "sample_source":
                return {"id": "p1", "script": "L001 MIRA: Picture this.", "title": "Orcas", "url": "https://pub/p1.mp4",
                        "source_url": "https://pub/p1-source.tgz"}
            return {"ok": True}
        return fn

    def assets_done(self, r, passes=1):
        """9 Dec 2026: the main subjects were drawn and compared with the reference `passes` times."""
        st = r.state()
        st["asset_passes"] = list(range(1, passes + 1))
        r.save_state(st)
        for n in range(1, passes + 1):
            _write(os.path.join(self.w, "assets", f"pass{n}", f"pass{n}.md"),
                   "## orca\n\n- Weak: no saddle patch, eye patch too round\n- Change: grey saddle, teardrop eye patch\n")

    def ready(self, r, passes=1):
        """3 Dec 2026: every sample looks at its frames (Fast once) and writes its sets and shots before it renders."""
        self.assets_done(r, 3 if passes > 1 else 1)
        for n in range(1, passes + 1):
            r.review("/proj", n)
            _write(os.path.join(self.w, "review", f"pass{n}", f"pass{n}.md"),
                   "## Frame 60\n\n- Weak: flat wall, no light direction\n- Change: lamp key light, rim on Mira\n")
        _write(os.path.join(self.w, "build", "sets.json"), "{}")
        _write(os.path.join(self.w, "build", "shots.json"), "{}")

    def runner(self, quality="draft", codes=None, refuse=None, improve=None, snapshot=None):
        os.makedirs(self.w, exist_ok=True)
        self.tools = FakeTools(self.w, codes)
        return sample_run.Runner("s1", root=self.root, run=self.tools, hub=self.hub(quality, refuse, improve, snapshot), log=lambda m: None)

    def test_improve_keeps_the_voice_and_sound(self):
        # 9 Dec 2026: an improve reuses the parent's voice and sound (kept with its project); a voice-line note redoes them
        r = self.runner(improve={"of": "p1", "notes": [{"text": "Show the orca whole", "at_s": 16, "kind": "shot"}]})
        _write(os.path.join(self.w, "project", "_sample_audio", "master.wav"), "wav")
        _write(os.path.join(self.w, "project", "_sample_audio", "vo", "timeline.json"), "{}")
        brief = r.start()
        self.assertTrue(brief["improve"]["audio_kept"])
        self.assertIn("voice and sound are kept", brief["improve"]["do"])
        self.assertTrue(r.voice().get("kept"))
        self.assertTrue(r.sound().get("kept"))
        self.assertFalse(self.tools.ran("eleven_tts.py", "run"))
        self.assertFalse(self.tools.ran("mixdown.py"))
        self.assertTrue(os.path.exists(os.path.join(self.w, "vo", "timeline.json")))
        self.assertEqual(sample_run.Runner._redo_of([{"text": "Voice line: say it slower", "kind": "sound"}]), {"voice": True, "sound": True})
        self.assertEqual(sample_run.Runner._redo_of([{"text": "Music: calmer", "kind": "sound"}]), {"voice": False, "sound": True})

    def test_a_kept_sample_carries_its_audio(self):
        r = self.runner()
        r.start()
        _write(os.path.join(self.w, "master.wav"), "wav")
        _write(os.path.join(self.w, "vo", "vo.wav"), "wav")
        proj = os.path.join(self.root, "projx")
        os.makedirs(proj, exist_ok=True)
        r._stash_audio(proj)
        self.assertTrue(os.path.exists(os.path.join(proj, "_sample_audio", "master.wav")))
        self.assertTrue(os.path.exists(os.path.join(proj, "_sample_audio", "vo", "vo.wav")))

    def test_review_notes_bring_their_picture_and_marked_frame(self):
        # 072 (9 Dec 2026): a review like a video's: the note's file comes down, the parent's frame gets the marked box
        r = self.runner(improve={"of": "p1", "notes": [
            {"text": "Show the orca whole", "at_s": 16, "kind": "shot", "box": {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.25},
             "file": {"url": "https://pub/a b.png", "name": "a b.png", "use": "like"}, "remember": True},
            {"text": "Quieter music"}]})
        brief = r.start()
        n = brief["improve"]["notes"]
        self.assertTrue(n[0]["file"]["local"].endswith("note1-a-b.png"))
        self.assertTrue(n[0]["frame"].endswith("note1.png"))
        draw = [c for t, s, c in self.tools.calls if c[0] == "ffmpeg" and any("drawbox" in x for x in c)]
        self.assertTrue(draw and "iw*0.1" in " ".join(draw[0]))
        self.assertNotIn("frame", n[1])
        self.assertIn("marked spot", brief["improve"]["do"])
        self.assertNotIn("floor", brief)

    def test_the_floor_is_a_minimum_never_a_template(self):
        # 072: an approved sample in the Guide (golden.floor) comes down with stills for a new sample to beat
        r = self.runner(snapshot={"cast": [], "golden": {"floor": {"sample_id": "f1", "title": "Orcas", "url": "https://pub/f1.mp4"}}})
        brief = r.start()
        self.assertTrue(brief["floor"]["clip"].endswith("floor.mp4"))
        self.assertIn("AT LEAST this good", brief["floor"]["do"])
        self.assertIn("never copy", brief["floor"]["do"])
        self.assertTrue([c for t, s, c in self.tools.calls if c[0] == "ffmpeg" and "fps=1/4,scale=960:-2" in c])
        self.assertTrue(brief["floor"]["project"].endswith("project"))         # 073: starts from the floor's project
        self.assertIn("START FROM ITS PROJECT", brief["floor"]["do"])

    def test_improve_keeps_the_script_and_project_and_needs_one_look(self):
        # 071 (9 Dec 2026): Improve this sample
        r = self.runner("best", improve={"of": "p1", "notes": [{"text": "The orca is cut by the left edge.", "at_s": 16}]})
        brief = r.start()
        self.assertEqual(brief["review_passes"], 1)
        self.assertTrue(brief["improve"]["project"].endswith("project"))
        self.assertIn("ONLY what the notes ask", brief["improve"]["do"])
        self.assertEqual(open(os.path.join(self.w, "script.md")).read(), "L001 MIRA: Picture this.")
        r.voice()
        r.sound()
        r.review("/proj", 1)                                     # no asset passes: the subjects are the parent's
        _write(os.path.join(self.w, "review", "pass1", "pass1.md"), "## Frame 480\n\n- Weak: orca cut at the edge\n- Change: moved in\n")
        _write(os.path.join(self.w, "master.wav"), "")
        os.makedirs(os.path.join(self.root, "proj-src"), exist_ok=True)
        r.render(os.path.join(self.root, "proj-src"))
        r.check()
        r.save("Orcas", "Fixed the orca at 0:16.")
        keep = [a for t, a in self.hub_calls if t == "sample_source_save"]
        self.assertEqual(keep and keep[0]["r2_url"], "https://pub/k")

    def test_a_fast_sample_end_to_end(self):
        r = self.runner()
        brief = r.start()
        self.assertEqual(brief["quality"], "draft")
        self.assertTrue(brief["can_3d"]["ok"])
        self.assertEqual(brief["review_passes"], 1)
        _write(os.path.join(self.w, "script.md"), "L001 MIRA: Hello.")
        r.voice()
        self.assertTrue(self.tools.ran("eleven_tts.py", "run"))
        r.sound(music_mood="eerie, curious")
        self.assertFalse(self.tools.ran("sfx_cache.py"), "SFX off: no ElevenLabs call")
        self.assertTrue(self.tools.ran("music.py", "compose"))
        with self.assertRaises(sample_run.Exit):       # no review, no sets, no shots yet
            r.render("/proj")
        self.ready(r)
        res = r.render("/proj")
        self.assertTrue(self.tools.ran("shot_check.py"))                # advice only (8 Dec 2026)
        self.assertFalse(self.tools.ran("set_design.py", "check"))
        self.assertEqual(res["where"], "agent")
        bundle = self.tools.ran("render_job.py", "bundle")[0]
        self.assertEqual(bundle[bundle.index("--quality") + 1], "draft")
        self.assertEqual(bundle[bundle.index("--frames") + 1], "0-899")
        r.check()
        out = r.save("The printer", "Two sentences.")
        self.assertEqual(out["r2_key"], "ytch/samples/2026-11/x-sample.mp4")
        save = next(a for t, a in self.hub_calls if t == "sample_save")
        self.assertEqual(save["render_job_id"], "job-1")
        self.assertTrue(save["qc"]["speech_present"])
        self.assertFalse(os.path.exists(self.w), "the run's folder is deleted after the save")

    def test_best_renders_only_after_two_written_reviews(self):
        r = self.runner("best")
        self.assertEqual(r.start()["review_passes"], 2)
        r.state()
        with self.assertRaises(sample_run.Exit) as e:
            r.render("/proj")
        self.assertEqual(e.exception.code, sample_run.NEEDS)
        with self.assertRaises(sample_run.Exit) as e:  # 9 Dec 2026: the subjects come first
            r.review("/proj", 1)
        self.assertIn("main subjects", e.exception.message)
        self.assets_done(r, 2)
        with self.assertRaises(sample_run.Exit):       # Best compares them 3 times
            r.review("/proj", 1)
        self.assets_done(r, 3)
        for n in (1, 2):
            res = r.review("/proj", n)
            self.assertTrue(res["sheet"].endswith("sheet.png"))
        with self.assertRaises(sample_run.Exit):       # the notes are still empty
            r.render("/proj")
        for n in (1, 2):
            p = os.path.join(self.w, "review", f"pass{n}", f"pass{n}.md")
            _write(p, "## Frame 60\n\n- Weak: flat wall, no light direction\n- Change: lamp key light, rim on Mira\n")
        _write(os.path.join(self.w, "master.wav"), "")
        # 8 Dec 2026: no sets.json or shots.json needed for a sample: they are advice
        self.assertEqual(r.render("/proj")["where"], "agent")
        bundle = self.tools.ran("render_job.py", "bundle")[0]
        self.assertEqual(bundle[bundle.index("--quality") + 1], "best")
        steps = [c for c in self.tools.ran("progress.py") if "building" in c]
        self.assertTrue(any("Looking at the frames (pass 2 of 2)" in c for c in steps))

    def test_assets_need_their_list_and_a_font_that_failed_is_told(self):
        r = self.runner()
        r.start()
        with self.assertRaises(sample_run.Exit) as e:
            r.assets("/proj", 1)
        self.assertIn("build/assets.json", e.exception.message)
        _write(os.path.join(self.w, "script.md"), "L001 MIRA: Hello.")
        r.voice()
        r.sound()
        self.ready(r)
        r.render("/proj")
        r.check()
        _write(os.path.join(self.w, "build", "fonts.json"), json.dumps([{"family": "Raleway", "loaded": False, "used_instead": "Inter"}]))
        r.save("The printer", "Two sentences.")
        save = next(a for t, a in self.hub_calls if t == "sample_save")
        self.assertTrue(save["summary"].startswith("Font: Raleway could not be loaded, Inter was used instead."))
        self.assertEqual(save["qc"]["font_warnings"], ["Raleway"])

    def test_a_refused_claim_stops_cleanly(self):
        r = self.runner(refuse="A person cancelled this sample")
        with self.assertRaises(sample_run.Exit) as e:
            r.start()
        self.assertEqual(e.exception.code, sample_run.STOP)
        self.assertIn("finish_run", [t for t, _ in self.hub_calls])
        self.assertNotIn("sample_fail", [t for t, _ in self.hub_calls])

    def test_a_stop_from_progress_is_exit_3(self):
        r = self.runner(codes={("progress.py", "sample"): 3})
        r.start()
        with self.assertRaises(sample_run.Exit) as e:
            r.voice()
        self.assertEqual(e.exception.code, sample_run.STOP)

    def test_voices_to_design_come_back_to_claude(self):
        r = self.runner(codes={"voices_to_make": [{"key": "mira"}]})
        r.start()
        with self.assertRaises(sample_run.Exit) as e:
            r.voice()
        self.assertEqual(e.exception.code, sample_run.NEEDS)
        self.assertEqual(e.exception.extra["voices_to_make"], [{"key": "mira"}])

    def test_a_moved_render_finishes_in_the_cloud(self):
        r = self.runner(codes={("render_job.py", "wait"): 10})
        r.start()
        _write(os.path.join(self.w, "master.wav"), "")
        self.ready(r)
        res = r.render("/proj")
        self.assertEqual(res, {"where": "cloud", "moved": True, "mp4": os.path.join(self.w, "sample.mp4")})
        here = self.tools.ran("render_job.py", "render-here")[0]
        self.assertIn("--moved", here)

    def test_a_line_without_audio_fails_the_sample(self):
        r = self.runner(codes={("eleven_tts.py", "run"): 5})
        r.start()
        _write(os.path.join(self.w, "vo", "fail.json"), json.dumps({"error": "No voiceover: out of credits", "suggestion": "Add credits"}))
        with self.assertRaises(sample_run.Exit) as e:
            r.voice()
        self.assertEqual((e.exception.code, e.exception.message), (sample_run.FAIL, "No voiceover: out of credits"))


if __name__ == "__main__":
    unittest.main()
