"""Hub batch 3, phase 4: visual system fixes. The plan's doors and walking shots (tools/visual_gates.py plan), the
layout gate (kits/libraries/layout-check.ts: text in its box, signs above the entrance, characters not cut by the
frame, no cropped head, no clock behind a head, background edges, doors, one design per prop) when deno is
installed, the render gates (tools/measure.py edge_strips, end_black) and "use version N of a character" pins
(tools/characters.py version_pins / apply_pins)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import characters as ch  # noqa: E402
import measure  # noqa: E402
import visual_gates as vg  # noqa: E402

try:
    import numpy as np
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def scene(sid, acting, motion=None, move="slow push", doors=None):
    s = {"id": sid, "start_s": 0, "end_s": 10, "camera": {"move": move}, "characters": [{"name": "Gus", "acting": acting, "motion": motion or []}]}
    if doors is not None:
        s["doors"] = doors
    return s


class PlanGates(unittest.TestCase):
    def test_a_door_someone_opens_needs_its_door_event(self):
        rep = vg.check_plan({"scenes": [scene("S1", "Gus opens the door and steps in")]})
        self.assertEqual([p["gate"] for p in rep["problems"]], ["door_on_action"])
        self.assertTrue(vg.check_plan({"scenes": [scene("S1", "Gus opens the door", doors=[{"at_s": 3.2}])]})["ok"])

    def test_a_walk_across_the_frame_needs_a_camera_that_follows(self):
        walk = [{"at_s": 0, "do": "place", "x": 0.15}, {"at_s": 1, "do": "walk_to", "x": 0.85}]
        rep = vg.check_plan({"scenes": [scene("S2", "carries the box down the hall", walk, move="hold on the hallway")]})
        self.assertEqual([p["gate"] for p in rep["problems"]], ["walk_tracking"])
        self.assertTrue(vg.check_plan({"scenes": [scene("S2", "walks", walk, move="track with Gus as he walks")]})["ok"])
        self.assertTrue(vg.check_plan({"scenes": [scene("S2", "steps closer", [{"at_s": 0, "do": "place", "x": 0.4}, {"at_s": 1, "do": "walk_to", "x": 0.55}])]})["ok"])
        self.assertAlmostEqual(vg.walk_span(scene("S", "", [{"at_s": 0, "do": "enter", "from": "left", "x": 0.6}])), 0.6)

    def test_with_layouts_the_shot_really_follows_and_the_door_opens_on_the_action(self):
        walk = [{"at_s": 0, "do": "place", "x": 0.15}, {"at_s": 1, "do": "walk_to", "x": 0.85}]
        plan = {"scenes": [scene("S2", "walks to the office door and opens the door", walk, move="track with Gus", doors=[{"at_s": 6.0}])]}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "layout-1.json")
            with open(p, "w") as fh:
                json.dump({"width": 1920, "height": 1080, "fps": 30, "shots": [{"id": "S2", "from": 0, "to": 300, "start_s": 0,
                           "camera": {"keys": [{"at": 0, "x": 960}, {"at": 300, "x": 960}]}, "doors": [{"id": "office", "at": 120}]}]}, fh)
            gates = sorted(x["gate"] for x in vg.check_plan(plan, [p])["problems"])
            self.assertEqual(gates, ["door_on_action", "walk_tracking"])
            with open(p, "w") as fh:
                json.dump({"width": 1920, "height": 1080, "fps": 30, "shots": [{"id": "S2", "from": 0, "to": 300, "start_s": 0,
                           "camera": {"keys": [{"at": 0, "x": 960}, {"at": 300, "x": 2400}]}, "doors": [{"id": "office", "at": 180}]}]}, fh)
            self.assertTrue(vg.check_plan(plan, [p])["ok"])


@unittest.skipUnless(HAVE_NP, "needs numpy")
class RenderGates(unittest.TestCase):
    def frames(self, n=30, strip=None, black_tail=0):
        rng = np.random.default_rng(1)
        out = []
        for i in range(n):
            f = 110 + 25 * rng.standard_normal((180, 320))
            if strip and strip[0] <= i < strip[1]:
                f[:, :4] = 8.0                                  # a plate that stops short of the left edge
            if i >= n - black_tail:
                f = np.full((180, 320), 2.0)
            out.append(f.astype(np.float32))
        return np.stack(out)

    def test_a_dark_strip_at_the_edge_is_found_a_fade_to_black_is_not(self):
        self.assertEqual(measure.edge_strips(self.frames(30)), [])
        found = measure.edge_strips(self.frames(30, strip=(5, 15)))
        self.assertEqual([s for _, _, s in found], ["left"])
        self.assertAlmostEqual(found[0][0], 0.5)
        self.assertEqual(measure.edge_strips(self.frames(30, black_tail=10)), [])

    def test_the_ending_holds_at_least_2_s_of_black(self):
        self.assertAlmostEqual(measure.end_black(self.frames(60, black_tail=25)), 2.5)
        self.assertLess(measure.end_black(self.frames(60, black_tail=10)), measure.ENDING_BLACK_S)
        self.assertEqual(measure.ENDING_BLACK_S, 2.0)


class VersionPins(unittest.TestCase):
    CAST = {"characters": [{"key": "gus", "name": "Gus Pellam"}, {"key": "mira", "name": "Mira Hale"}]}

    def test_review_comments_name_the_version(self):
        texts = ["Please use version 2 of Gus in every shot.", "Mira should be v3", "go back to Mira's version 1", "Use the version 4 of the moth"]
        self.assertEqual(ch.version_pins(texts[:1], self.CAST), {"gus": 2})
        self.assertEqual(ch.version_pins(texts[1:3], self.CAST), {"mira": 1})          # the later comment wins
        self.assertEqual(ch.version_pins(texts[3:], self.CAST), {})                      # not in the cast: nothing pinned

    def test_a_pinned_version_replaces_the_look(self):
        calls = []

        def hub(tool, args):
            calls.append((tool, args))
            return {"n": args["n"], "newest": 3, "library": "built-gus-v2", "parts": {"character": "gus"},
                    "rig": {"source": "freestyle", "files_base": "https://pub.example/v2/"}}
        ans = {"channel_id": "ch", "characters": [{"key": "gus", "library": "built-gus-v3", "parts": {}}, {"key": "mira", "library": "caparison-rigs"}]}
        done = ch.apply_pins(ans, {"gus": 2}, hub)
        self.assertEqual(calls, [("character_version", {"channel_id": "ch", "key": "gus", "n": 2})])
        self.assertEqual((ans["characters"][0]["library"], ans["characters"][0]["version"], ans["characters"][0]["pinned"]), ("built-gus-v2", 2, True))
        self.assertEqual(done["gus"]["newest"], 3)
        with self.assertRaises(ch.CastError):
            ch.apply_pins(ans, {"desmond": 1}, hub)


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class LayoutGate(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/layout-check_test.ts", "kits/libraries/location-core_test.ts"], cwd=REPO, capture_output=True,
                           text=True, timeout=900, env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])

    def test_the_cli_fails_a_cut_character_and_names_it(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "layout-1.json")
            with open(p, "w") as fh:
                json.dump({"width": 1920, "height": 1080, "fps": 30, "shots": [{"id": "S3", "from": 0, "to": 20, "actors": [
                    {"key": "mira", "library": "caparison-rigs", "parts": {"character": "mira-hale", "view": "three-quarter"},
                     "moves": [{"at": 0, "do": "place", "x": 0.99}], "stageWidth": 1920, "floorY": 960, "height": 760}]}]}, fh)
            rep = vg.run_layout([p])
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["problems"][0]["gate"], "framing_cut")
        self.assertIn("mira", rep["problems"][0]["problem"])


if __name__ == "__main__":
    unittest.main()
