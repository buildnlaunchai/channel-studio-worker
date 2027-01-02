"""Look: 3D (Hub 119): the switch, every shot is 3D, and no two videos look alike."""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import space_3d as s  # noqa: E402

SCENES = ("Jet", "Noir", "Egypt", "Sea", "Bakery", "Moon")


def src(name):
    with open(os.path.join(s.FLOOR, name + ".tsx"), encoding="utf-8") as fh:
        return fh.read()


def project(files):
    d = tempfile.mkdtemp()
    for rel, text in files.items():
        p = os.path.join(d, "src", "this-video", rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
    return d


WORLD = {"place": "a foggy harbour with wooden cranes", "time": "a spring dawn in 1890", "people": "dockers in caps and shawls",
         "things": "crates, a steam tug, gulls", "light": "pale sun behind the fog", "camera": "slow crane over the quay",
         "shapes": "heavy beams, round barrels", "palette": ["#8899aa", "#334455", "#aa7744", "#eeddcc"]}


class SwitchTest(unittest.TestCase):
    def hub(self, tool, args):
        return {"look_options": {"c3": {"space": "3d"}, "c2": {"space": "depth"}}}

    def test_only_a_channel_that_chose_3d(self):
        self.assertTrue(s.is_on("c3", hub_fn=self.hub))
        self.assertFalse(s.is_on("c2", hub_fn=self.hub))
        self.assertFalse(s.is_on("new", hub_fn=self.hub))
        self.assertFalse(s.is_on(None, hub_fn=self.hub))

    def test_a_video_with_its_own_look_follows_that_look(self):
        self.assertFalse(s.is_on("c3", {"look": {"look_options": {"space": "flat"}}}, self.hub))
        self.assertTrue(s.is_on("c2", {"look": {"look_options": {"space": "3d"}}}, self.hub))
        self.assertTrue(s.is_on("c3", {"look": None}, self.hub))

    def test_a_hub_that_does_not_answer_is_off(self):
        def down(tool, args):
            raise RuntimeError("down")
        self.assertFalse(s.is_on("c3", hub_fn=down))
        self.assertIsNone(s.recent("c3", hub_fn=down))
        self.assertFalse(s.keep("c3", "t", {}, sample_id="s", hub_fn=down))


class GateTest(unittest.TestCase):
    def test_every_shot_is_3d(self):
        self.assertTrue(s.gate(project({"A.tsx": "<Space3D light={l}/>"}), WORLD)["ok"])
        bad = s.gate(project({"A.tsx": "<Space3D light={l}/>", "B.tsx": "<DepthSpace><LibraryRig/></DepthSpace>"}), WORLD)
        self.assertFalse(bad["ok"])
        self.assertIn("B.tsx: <DepthSpace>, <LibraryRig>", bad["problems"][0])
        self.assertIn("no scene", s.gate(project({"A.tsx": "// <Space3D> later\n<div/>"}), WORLD)["problems"][0])

    def test_a_new_video_says_its_lens(self):
        bare, two = {"A.tsx": "<Space3D light={l}/>"}, {"A.tsx": "<Space3D lens={null}/><Space3D light={l}/>"}
        for files in (bare, two):
            g = s.gate(project(files), WORLD, lens=True)
            self.assertFalse(g["ok"])
            self.assertIn("A.tsx: a <Space3D> without `lens`", g["problems"][0])
            self.assertIn("lens={{ focus: subject }}", g["problems"][0])
            self.assertTrue(s.gate(project(files), WORLD)["ok"])      # a feedback round of an older video
        self.assertTrue(s.gate(project({"A.tsx": "<Space3D lens={{ focus: at }}/><Space3D lens={null}/>"}), WORLD, lens=True)["ok"])
        for name in SCENES:
            self.assertEqual(len(re.findall(r"<Space3D\b", src(name))), len(re.findall(r"\blens=", src(name))), name)

    def test_the_world_is_written(self):
        g = s.gate(project({"A.tsx": "<Space3D/>"}), {**WORLD, "place": "", "palette": ["#fff"]})
        self.assertEqual(len(g["problems"]), 2)
        self.assertIn("place", g["problems"][0])

    def test_three_is_seen_through_the_kit(self):
        import toolchain
        self.assertEqual(toolchain.uses_3d(project({"A.tsx": "import { Space3D } from '@motion/three';"})), ["src/this-video/A.tsx"])
        self.assertEqual(toolchain.uses_3d(project({"A.tsx": "import { Enter } from '@motion';"})), [])


class AlikeTest(unittest.TestCase):
    def sign(self, text, world=None, colour=()):
        return {"v": 1, "code": s.code_sketch([text]), "colour": list(colour), "world": world or {}}

    def test_six_stories_are_six_worlds(self):
        floor = s.floor_worlds()
        self.assertEqual(len(floor), len(SCENES))
        for i, e in enumerate(floor):
            self.assertEqual(e["sign"]["code"], s.code_sketch([s._read(os.path.join(s.FLOOR, SCENES[i] + ".tsx"))]), "signs.json is stale")
            r = s.compare(e["sign"], floor[:i] + floor[i + 1:])
            self.assertTrue(r["ok"], r["problems"])

    def test_a_scene_with_new_colours_and_numbers_is_the_same_scene(self):
        random.seed(4)
        for name in SCENES:
            t = re.sub(r"(?<![\w.#])\d+\.?\d*", lambda m: str(round(float(m[0]) * random.uniform(0.6, 1.5), 2)), src(name))
            t = re.sub(r"#[0-9a-f]{6}", lambda m: f"#{random.randrange(1 << 24):06x}", t)
            r = s.full_check(project({"Main.tsx": t}), self.world_file(), None, "c", hub_fn=lambda *_: [])
            self.assertFalse(r["ok"], name)
            self.assertIn("the floor", r["problems"][0])

    def test_a_copied_scene_is_found_inside_a_longer_video(self):
        mine = self.sign(src("Jet") + src("Noir") + src("Egypt"))
        self.assertFalse(s.compare(mine, [{"title": "Old", "sign": self.sign(src("Noir"))}])["ok"])

    def test_the_same_place_and_people_again(self):
        again = {**WORLD, "place": "the foggy harbour, its wooden cranes", "light": "noon"}
        r = s.compare(self.sign(src("Jet"), WORLD), [{"title": "Dockers", "channel": "History", "sign": self.sign(src("Sea"), again)}])
        self.assertFalse(r["ok"])
        self.assertIn('"Dockers" (History)', r["problems"][0])

    def test_a_channel_may_keep_its_palette(self):
        c = [1 / 30] * 30
        other = {**WORLD, "place": "a mountain village school", "people": "a teacher and pupils", "things": "slates, a stove, desks", "shapes": "steep roofs"}
        self.assertTrue(s.compare(self.sign(src("Jet"), WORLD, c), [{"title": "x", "sign": self.sign(src("Sea"), other, c)}])["ok"])

    def test_the_fixed_cast_does_not_count(self):
        p = project({"A.tsx": "<Space3D/>", "cast3d/Host.tsx": src("Noir")})
        self.assertEqual([os.path.basename(f) for f in s.scene_files(p)], ["A.tsx"])

    def test_the_sign_fits_the_hub(self):
        sig = s.sign(project({f"{n}{i}.tsx": src(n) for n in SCENES for i in range(3)}), WORLD, [os.path.join(s.FLOOR, "jet.jpg")])
        self.assertLess(len(json.dumps(sig)), 30000)
        self.assertAlmostEqual(sum(sig["colour"]), 1, places=2)

    def world_file(self):
        p = os.path.join(tempfile.mkdtemp(), "world.json")
        with open(p, "w") as fh:
            json.dump(WORLD, fh)
        return p


class SampleTest(unittest.TestCase):
    def runner(self, on=True, **st):
        import sample_run
        r = sample_run.Runner("s1", root=tempfile.mkdtemp(), run=None, hub=lambda t, a: [], log=lambda m: None)
        os.makedirs(r.path("build"), exist_ok=True)
        with open(r.path("build", "world.json"), "w") as fh:
            json.dump(WORLD, fh)
        return r, {"space_3d": on, "channel": "c", **st}

    def test_a_flat_sample_of_a_3d_channel_is_sent_back(self):
        import sample_run
        r, st = self.runner()
        with self.assertRaises(sample_run.Exit) as e:
            r._space3d(project({"A.tsx": "<DepthSpace/>"}), st)
        self.assertEqual(e.exception.code, sample_run.NEEDS)
        r, st = self.runner(on=False)
        self.assertIsNone(r._space3d(project({"A.tsx": "<DepthSpace/>"}), st))

    def test_an_improve_keeps_its_parents_world(self):
        import sample_run
        p = project({"A.tsx": src("Jet")})
        r, st = self.runner(improve={"of": "s0"})
        r._space3d(p, st, r.path("review"))
        r._space3d(project({"A.tsx": "<Space3D/>"}), st)        # nor is an older one sent back for its lens
        r, st = self.runner()
        with self.assertRaises(sample_run.Exit):
            r._space3d(p, st, r.path("review"))


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class MathsTest(unittest.TestCase):
    def test_math3(self):
        f = os.path.join(s.REPO, "pipeline", "motion", "src", "three", "math3_test.ts")
        r = subprocess.run(["deno", "test", "--no-check", f], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-800:])


class RenderTest(unittest.TestCase):
    def test_stills_and_chunks_get_webgl_by_themselves(self):
        import chunk_render
        import stills_review
        three, flat = project({"A.tsx": "import { Space3D } from '@motion/three';"}), project({"A.tsx": "import React from 'react';"})
        if sys.platform != "darwin":
            self.assertEqual(stills_review._gl(three), ["--gl=swangle"])
            self.assertEqual(stills_review._gl(flat), [])
        for p, want in ((three, True), (flat, False)):
            out = os.path.join(tempfile.mkdtemp(), "bundle.json")
            seen = {}

            def bundle(project_, tgz, spec, *_):
                seen.update(spec)
                with open(tgz, "wb") as fh:
                    fh.write(b"x")
            real, chunk_render.rj.bundle_hash = chunk_render.rj.bundle_hash, lambda t: "0" * 64
            try:
                chunk_render.make_bundle(p, "Video", [0, 9], out, "e1", hub_fn=lambda t, a: {"hits": {"0" * 64: {"r2_url": "u"}}},
                                         put_fn=lambda *a: None, bundle_fn=bundle)
            finally:
                chunk_render.rj.bundle_hash = real
            self.assertEqual(seen["webgl"], want)


if __name__ == "__main__":
    unittest.main()
