"""Look: 2.5D Depth (contract 29): the per-channel switch, the scene rules, the render gate, the planes of a background
(a four-plate location, and the fallback that fakes planes from ONE flat picture), and the Remotion maths (Deno:
pipeline/motion/src/depth-math_test.ts — parallax, the cover, the floor, the light mask, the flicker).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
import backgrounds as bg  # noqa: E402
import depth_look as dl  # noqa: E402
import depth_planes as dp  # noqa: E402
import handoff  # noqa: E402
import png_io  # noqa: E402
import sample_run  # noqa: E402

def _w(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _wj(path, data):
    _w(path, json.dumps(data))


def _r(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


FULL = {"planes": ["far", "distant", "middle", "subject", "foreground"], "camera": {"push": 0.03, "truck": 80},
        "occlusion": {"at_s": 1, "for_s": 2}}


def recipe(*depths):
    return {"schema": "ytch.recipe/1", "shots": [{"id": f"S{i + 1}", "start_s": i * 4, "end_s": i * 4 + 4, "depth": d} for i, d in enumerate(depths)]}


class Switch(unittest.TestCase):
    def test_off_unless_the_hub_says_on(self):
        self.assertFalse(dl.look_of({}))
        self.assertFalse(dl.look_of({"sample": {"claim_id": "c"}}))                      # an older Hub: off
        self.assertFalse(dl.look_of({"look": {"depth": False}, "sample": {"look_depth": True}}))   # look.depth wins
        self.assertTrue(dl.look_of({"look": {"depth": True}}))
        self.assertTrue(dl.look_of({"sample": {"look_depth": True}}))
        self.assertTrue(dl.look_of({"channel": {"id": "c", "look_depth": True}}))         # get_episode
        self.assertFalse(dl.look_of({"channel": {"id": "c", "look_depth": None}}))
        self.assertTrue(dl.look_of({"episode": {"channel": {"look_depth": "true"}}}))
        self.assertFalse(dl.look_of(None))

    def test_the_project_switch_file(self):
        with tempfile.TemporaryDirectory() as d:
            for on in (True, False):
                path = dl.write_project_flag(d, on)
                self.assertIn(f"export const DEPTH_LOOK = {'true' if on else 'false'};", _r(path))

    def test_the_cli_reads_a_claim(self):
        with tempfile.TemporaryDirectory() as d:
            claim = os.path.join(d, "claim.json")
            _wj(claim, {"sample": {"look_depth": True}, "look": {"depth": True}})
            out = subprocess.run([sys.executable, os.path.join(TOOLS, "depth_look.py"), "look", claim, "--project", d], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(json.loads(out.stdout)["depth"])
            self.assertTrue(os.path.exists(os.path.join(d, "src", "depth-look.ts")))


class SceneRules(unittest.TestCase):
    def test_a_good_plan(self):
        res = dl.check(recipe(FULL, {"planes": ["far", "subject"], "camera": {"push": 0.02}, "tilt": {"deg": 6}}))
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["tilts"], ["S2"])

    def test_one_tilt_per_video_at_most_and_never_over_10_deg(self):
        res = dl.check(recipe({**FULL, "tilt": {"deg": 6}}, {**FULL, "tilt": {"deg": 4}}))
        self.assertFalse(res["ok"])
        self.assertTrue(any("one tilt moment per video" in p for p in res["problems"]), res["problems"])
        res = dl.check(recipe({**FULL, "tilt": {"deg": 12}}))
        self.assertTrue(any("over 10 deg" in p for p in res["problems"]), res["problems"])
        res = dl.check(recipe({**FULL, "tilt": {"deg": 5, "axis": "z"}}))
        self.assertTrue(any("never a roll" in p for p in res["problems"]), res["problems"])

    def test_push_and_truck(self):
        for cam, word in (({"push": 0.08}, "push"), ({"push": 0.01}, "push"), ({"truck": 10}, "truck"), ({"truck": 300}, "truck")):
            res = dl.check(recipe({**FULL, "camera": cam}))
            self.assertTrue(any(word in p for p in res["problems"]), (cam, res["problems"]))
        self.assertTrue(dl.check(recipe({**FULL, "camera": {"push": 0.04, "truck": -120}}))["ok"])

    def test_planes_back_to_front_with_the_subject(self):
        bad = [(["subject", "far"], "back to front"), (["far", "distant"], "subject plane is missing"), (["subject"], "never one flat block"),
               (["far", "sky", "subject"], "unknown plane")]
        for planes, word in bad:
            res = dl.check(recipe({**FULL, "planes": planes, "occlusion": None}))
            self.assertTrue(any(word in p for p in res["problems"]), (planes, res["problems"]))

    def test_occlusion_once_per_scene_and_rack_focus_occasional(self):
        res = dl.check(recipe({**FULL, "occlusion": [{"at_s": 1}, {"at_s": 3}]}))
        self.assertTrue(any("one per scene" in p for p in res["problems"]))
        res = dl.check(recipe({"planes": ["far", "subject"], "occlusion": {"at_s": 1}}))
        self.assertTrue(any("needs the foreground plane" in p for p in res["problems"]))
        res = dl.check(recipe({**FULL, "occlusion": None}))
        self.assertTrue(res["ok"] and not any("crossing" in n for n in res["notes"]), res)   # never asked for (Snowy Studio)
        racks = [{**FULL, "rack": {"to": "subject", "at_s": 1}} for _ in range(3)]
        res = dl.check(recipe(*racks))
        self.assertTrue(any("rack focuses" in p for p in res["problems"]), res["problems"])
        res = dl.check(recipe({**FULL, "rack": {"to": "foreground", "at_s": 1}}, FULL, FULL))
        self.assertTrue(res["ok"], res)

    def test_every_scene_needs_its_block(self):
        res = dl.check({"scenes": [{"id": "S1"}]})
        self.assertFalse(res["ok"])
        self.assertIn("no `depth` block", res["problems"][0])


class Gate(unittest.TestCase):
    def project(self, d, body):
        os.makedirs(os.path.join(d, "src"), exist_ok=True)
        _w(os.path.join(d, "src", "Sample.tsx"), body)
        return d

    def test_off_never_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(dl.gate(self.project(d, "export const S = () => <div/>;"), {"sample": {"look_depth": False}})["ok"])

    def test_on_needs_the_stage_the_light_and_the_finish(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.project(d, "<DepthStage depth={x}><DepthPlane plane='far' /></DepthStage>")
            g = dl.gate(p, {"look": {"depth": True}})
            self.assertFalse(g["ok"])
            self.assertEqual(g["missing"], ["LitFigure", "DepthFinish"])
            self.project(d, "<DepthStage><DepthPlane plane='far'/><LitFigure box={b} lights={l}/></DepthStage><DepthFinish />")
            self.assertFalse(dl.gate(p, {"look": {"depth": True}})["ok"])            # the switch file is missing
            dl.write_project_flag(p, True)
            self.assertTrue(dl.gate(p, {"look": {"depth": True}})["ok"])


class RulesInStep(unittest.TestCase):
    def test_the_typescript_copy_is_current(self):
        with open(dl.RULES_TS, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), dl.rules_ts(), "run python3 tools/depth_look.py json")

    def test_the_skill_numbers(self):
        self.assertEqual([(n, s) for n, s, _w in dl.PLANES], [("far", 0.15), ("distant", 0.35), ("middle", 0.6), ("subject", 1.0), ("foreground", 1.4)])
        c = dl.RULES["camera"]
        self.assertEqual((c["push_min"], c["push_max"], c["tilt_max_deg"], c["tilts_per_video"]), (0.02, 0.04, 10, 1))

    def test_the_remotion_maths(self):
        deno = shutil.which("deno")
        self.assertIsNotNone(deno, "deno is needed for the depth maths test")
        out = subprocess.run([deno, "test", "--no-check", "--sloppy-imports", "--allow-read", "pipeline/motion/src/depth-math_test.ts"],
                             cwd=ROOT, capture_output=True, text=True, env={**os.environ, "NO_COLOR": "1"}, timeout=300)
        self.assertEqual(out.returncode, 0, out.stdout[-3000:] + out.stderr[-2000:])
        self.assertIn("15 passed", out.stdout)


def flat_picture(path, w=1200, h=800, horizon=0.55):
    """A flat background: a night sky (a gradient, a moon), buildings standing on the horizon, a floor with a curb."""
    img = np.zeros((h, w, 4))
    img[..., 3] = 1
    t = np.linspace(0, 1, h)[:, None]
    img[..., 0], img[..., 1], img[..., 2] = 0.05 + 0.08 * t, 0.06 + 0.08 * t, 0.2 + 0.15 * t
    hy = int(horizon * h)
    yy, xx = np.mgrid[0:h, 0:w]
    img[((yy - 90) ** 2 + (xx - 900) ** 2) < 40 ** 2, :3] = [0.95, 0.93, 0.8]
    for x0, x1, top in ((40, 330, 0.2), (380, 760, 0.3), (820, 1150, 0.25)):
        img[int(top * h):hy, x0:x1, :3] = [0.55, 0.25, 0.25] if x0 < 300 else [0.85, 0.8, 0.6]
        img[int(top * h) + 30:hy - 40:60, x0 + 20:x1 - 20, :3] = [0.95, 0.8, 0.3]      # lit windows
    img[hy:, :, :3] = [0.5, 0.48, 0.6]
    img[hy + int(0.15 * h):, :, :3] = [0.18, 0.17, 0.25]
    png_io.write_png(path, img)
    return horizon


class Planes(unittest.TestCase):
    def test_a_four_plate_background_maps_to_the_planes(self):
        loc = {"key": "street", "layers": [{"id": "fore", "file": "fore.png"}, {"id": "sky", "file": "sky.png"}, {"id": "ground", "file": "ground.png"},
                                           {"id": "mid", "file": "mid.png"}], "horizon": 0.55, "floor": {"back": 0.6, "front": 0.97}}
        p = dp.planes_of(loc)
        self.assertEqual([x["plane"] for x in p["planes"]], ["far", "distant", "floor", "foreground"])
        self.assertEqual([x["speed"] for x in p["planes"]], [0.15, 0.35, 0.35, 1.4])
        self.assertFalse(p["flat"])
        self.assertAlmostEqual(p["floor"]["feet"], 0.6 + 0.65 * 0.37, places=4)
        with self.assertRaises(dp.PlaneError):
            dp.planes_of({"layers": [{"id": "clouds", "file": "c.png"}]})

    def test_one_flat_picture_is_split_into_planes(self):
        with tempfile.TemporaryDirectory() as d:
            pic = os.path.join(d, "flat.png")
            hz = flat_picture(pic)
            folder, loc = dp.split(pic, d, "street", "The street", log=lambda m: None)
            self.assertEqual(loc["synthetic"], "split")
            self.assertEqual([L["file"] for L in loc["layers"]], ["far.png", "distant.png", "floor.png"])
            self.assertEqual(dp.planes_of(loc)["planes"][0]["plane"], "far")
            # the 3:2 picture is fitted to 16:9 keeping its bottom (1200x800 -> 1920x1280, the top 200 px cut)
            fitted = (hz * 1280 - 200) / 1080
            self.assertLess(abs(loc["horizon"] - fitted), 0.015, (loc["horizon"], fitted))
            far = png_io.read_rgba(os.path.join(folder, "far.png")).astype(float) / 255
            dist = png_io.read_rgba(os.path.join(folder, "distant.png")).astype(float) / 255
            floor = png_io.read_rgba(os.path.join(folder, "floor.png")).astype(float) / 255
            H = far.shape[0]
            hy = int(loc["horizon"] * H)
            self.assertTrue((far[..., 3] > 0.99).all(), "the far plate is opaque everywhere (a clean plate: no holes)")
            # behind the buildings, the far plate is sky (dark blue), never the buildings' paint
            behind = far[int(0.42 * H), 900, :3]
            self.assertLess(behind[0], 0.3, behind)
            self.assertGreater(behind[2], behind[0], behind)
            self.assertGreater(dist[int(0.42 * H), 900, 3], 0.9, "the buildings are on the distant plate")
            self.assertLess(dist[int(0.05 * H), 600, 3], 0.1, "the sky is not on the distant plate")
            self.assertLess(floor[hy - int(0.03 * H), 600, 3], 0.05, "nothing above the horizon on the floor")
            self.assertGreater(floor[min(H - 1, hy + int(0.05 * H)), 600, 3], 0.95, "the floor from the horizon down")
            self.assertEqual(loc["night"], True)
            self.assertTrue(loc["lights"], "the lit windows glow")

    def test_ensure_splits_only_a_flat_background(self):
        with tempfile.TemporaryDirectory() as d:
            folder = os.path.join(d, "street")
            os.makedirs(folder)
            flat_picture(os.path.join(folder, "picture.png"))
            _wj(os.path.join(folder, "location.json"),
                {"schema": bg.SCHEMA, "key": "street", "name": "Street", "layers": [{"id": "sky", "file": "picture.png", "depth": 0.1}]})
            _f, loc, changed = dp.ensure(folder, log=lambda m: None)
            self.assertTrue(changed)
            self.assertEqual(len(loc["layers"]), 3)
            self.assertTrue(os.path.exists(os.path.join(folder, "location.flat.json")))
            _f, loc2, changed2 = dp.ensure(folder, log=lambda m: None)
            self.assertFalse(changed2)
            self.assertEqual(loc2, loc)

    def test_fetch_splits_a_flat_background_only_with_the_switch_on(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            os.makedirs(src)
            flat_picture(os.path.join(src, "picture.png"))
            loc = {"schema": bg.SCHEMA, "key": "street", "name": "Street", "layers": [{"id": "sky", "file": "picture.png", "depth": 0.1}]}
            _wj(os.path.join(src, "location.json"), loc)
            hub = lambda tool, args: {"locations": [{"key": "street", "files_base": "https://r2.example/loc/street/", "location": loc}]}  # noqa: E731
            def dl_fn(url, dest):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy(os.path.join(src, url.rsplit("/", 1)[-1]), dest)
            off = bg.fetch("ch1", hub_fn=hub, download_fn=dl_fn, root=os.path.join(d, "off"))
            self.assertEqual(len(off["locations"][0]["location"]["layers"]), 1)            # OFF: untouched
            on = bg.fetch("ch1", hub_fn=hub, download_fn=dl_fn, root=os.path.join(d, "on"), depth=True)
            self.assertEqual(len(on["locations"][0]["location"]["layers"]), 3)
            self.assertEqual(on["locations"][0]["location"]["synthetic"], "split")


class SampleRunGate(unittest.TestCase):
    def runner(self, on):
        from test_quality_unlock import FakeTools
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        w = sample_run.wdir("s1", root)
        os.makedirs(w, exist_ok=True)

        def hub(tool, args):
            if tool == "start_run":
                return "run-1"
            if tool == "sample_claim":
                return {"sample": {"claim_id": "c1", "channel_id": "ch1", "guide_version": 3, "idea": "x", "look_depth": on,
                                   "options": {"voice": {"mode": "cast"}, "sfx": False, "music": True, "quality": "draft"}},
                        "look": {"depth": on}, "snapshot": {"cast": []}}
            return {"ok": True}
        return sample_run.Runner("s1", root=root, run=FakeTools(w, None), hub=hub, log=lambda m: None), root

    def test_off_the_brief_and_the_project_are_unchanged(self):
        r, root = self.runner(False)
        brief = r.start()
        self.assertFalse(brief["look_depth"])
        self.assertNotIn("depth", brief)
        proj = os.path.join(root, "proj")
        os.makedirs(os.path.join(proj, "src"))
        r._depth(proj, r.state())
        self.assertFalse(os.path.exists(os.path.join(proj, "src", "depth-look.ts")), "OFF writes nothing into the project")

    def test_a_ready_style_on_trial_is_followed_not_the_channel(self):
        # Hub 141: the claim's look options (the style's) win, the channel's Character style and earlier worlds stay out
        from test_quality_unlock import FakeTools
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        w = sample_run.wdir("s1", root)
        os.makedirs(w, exist_ok=True)
        asked = []

        def run(space, trial):
            def hub(tool, args):
                asked.append(tool)
                if tool == "start_run":
                    return "run-1"
                if tool == "sample_claim":
                    return {"sample": {"claim_id": "c1", "channel_id": "ch1", "guide_version": 3, "idea": "x",
                                       "options": {"voice": {"mode": "cast"}, "sfx": False, "music": True, "quality": "draft"}},
                            "look": {"depth": False, "look_options": {"space": space}}, "snapshot": {"cast": []}, "trial": trial}
                return {"ok": True}
            return sample_run.Runner("s1", root=root, run=FakeTools(w, None), hub=hub, log=lambda m: None).start()
        whole = run("3d", {"style": "Ink", "take": "whole"})
        self.assertIn("space_3d", whole)
        self.assertEqual(whole["trial"]["style"], "Ink")
        self.assertEqual(whole["trial"]["look_options"], {"space": "3d"})
        self.assertIn("captions, pacing and sound", whole["trial"]["do"])
        self.assertNotIn("character_style_get", asked)
        look = run("flat", {"style": "Ink", "take": "look"})
        self.assertNotIn("space_3d", look)
        self.assertIn("ONLY its drawing", look["trial"]["do"])
        self.assertNotIn("trial", run("flat", None))
        self.assertIn("character_style_get", asked)

    def test_on_the_brief_says_so_and_the_render_needs_the_stage(self):
        r, root = self.runner(True)
        brief = r.start()
        self.assertTrue(brief["look_depth"])
        self.assertIn("<DepthStage>", brief["depth"])
        proj = os.path.join(root, "proj")
        os.makedirs(os.path.join(proj, "src"))
        _w(os.path.join(proj, "src", "Sample.tsx"), "export const Sample = () => <div/>;")
        with self.assertRaises(sample_run.Exit) as e:
            r._depth(proj, r.state())
        self.assertEqual(e.exception.code, sample_run.NEEDS)
        _w(os.path.join(proj, "src", "Sample.tsx"), "<DepthStage><DepthPlane plane='far'/><LitFigure/></DepthStage><DepthFinish/>")
        os.makedirs(r.path("build"), exist_ok=True)
        _wj(r.path("build", "recipe.json"), recipe({**FULL, "tilt": {"deg": 5}}, {**FULL, "tilt": {"deg": 5}}))
        with self.assertRaises(sample_run.Exit) as e:
            r._depth(proj, r.state())
        self.assertIn("one tilt moment per video", str(e.exception))
        _wj(r.path("build", "recipe.json"), recipe(FULL, {**FULL, "tilt": {"deg": 5}}))
        r._depth(proj, r.state())
        self.assertIn("true", _r(os.path.join(proj, "src", "depth-look.ts")))


class HandoffGate(unittest.TestCase):
    def test_production_animation_on_a_depth_channel_is_built_on_the_stage(self):
        from test_handoff import FakeHub, Work
        with tempfile.TemporaryDirectory() as d:
            work = Work(d)
            fake = FakeHub()
            ep = {"card": {"id": "ep-sam", "title": "Sam", "review_round": 2}, "review": {"newest_round": 2, "comments": []},
                  "channel": {"id": "ch", "look_depth": True}}
            res = handoff.finish(ep, "run-1", "Animation.", work.src, hub_fn=fake.hub, put_fn=fake.put, head_fn=fake.head, craft=False,
                                 restore_fn=lambda cs, e, sd: {"failed": []})
            self.assertFalse(res["ok"])
            self.assertIn("Look: 2.5D Depth", res["message"])
            # 3 Dec 2026: the run fixes it and hands off again; the card is never marked failed for it
            self.assertTrue(res["fix_first"])
            self.assertEqual(fake.calls, [])                                             # nothing sent, no finish_stage

    def test_off_the_hand_off_is_unchanged(self):
        from test_handoff import FakeHub, Work
        with tempfile.TemporaryDirectory() as d:
            work = Work(d)
            fake = FakeHub()
            ep = {"card": {"id": "ep-sam", "title": "Sam Sold Holiday T-Shirts Online", "review_round": 2},
                  "review": {"newest_round": 2, "comments": []}, "channel": {"id": "ch", "look_depth": False}}
            res = handoff.finish(ep, "run-1", "Animation.", work.src, craft=False, shots=[os.path.join(work.src, "shots-C1.json")], sfx_cues=work.cues,
                                 sfx_dir=work.sfx_dir, stems=work.stems, hub_fn=fake.hub, put_fn=fake.put, head_fn=fake.head,
                                 restore_fn=lambda cs, e, sd: {"failed": []})
            self.assertTrue(res["ok"], res)


if __name__ == "__main__":
    unittest.main()
