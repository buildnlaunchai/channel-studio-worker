"""Backgrounds (hub batch 1, phase 5): "the Extra Cheese pizzeria street at night" from four layer pictures Claude
drew in code (fixtures/make_pizzeria_layers.py: the middle and ground on plain white, the foreground prop on
transparency, like ChatGPT answers). The prompt, the keying, the fit, the measures, the checks, fetch, and the Hub
job end to end (a fake Hub and a local file server; the still is faked)."""
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))

import backgrounds as bg  # noqa: E402
import character_build as cb  # noqa: E402
import png_io  # noqa: E402

FIX = os.path.join(HERE, "fixtures", "pizzeria")
PATHS = {k: os.path.join(FIX, f"{k}.png") for k in bg.LAYER_IDS}


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


class Prompt(unittest.TestCase):
    def test_the_prompt_asks_for_four_layers_and_no_characters(self):
        p = bg.plan("the Extra Cheese pizzeria street at night", "Pizzeria street", "flat cartoon, neon on deep blue")
        self.assertEqual((p["key"], p["name"]), ("pizzeria_street", "Pizzeria street"))
        self.assertEqual([x["id"] for x in p["layers"]], ["sky", "mid", "ground", "fore"])
        for w in ("FOUR separate pictures", "NO characters", "TRANSPARENT", "58% down", "Extra Cheese pizzeria street at night",
                  "flat cartoon, neon on deep blue", "Picture 4, ONE FOREGROUND PROP"):
            self.assertIn(w, p["prompt"])
        with self.assertRaises(bg.LocationError):
            bg.plan("x")

    def test_the_rules_for_the_hub_carry_worked_examples(self):
        r = bg.rules_json()
        self.assertEqual(r["schema"], "caparison.backgrounds/1")
        self.assertEqual(r["examples"][0]["plan"], bg.plan(*[r["examples"][0][k] for k in ("words", "name", "style", "fore", "side")]))
        with open(os.path.join(REPO, "kits", "libraries", "backgrounds.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), json.loads(json.dumps(r)), "kits/libraries/backgrounds.json is stale: python3 tools/backgrounds.py json")


class Pizzeria(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder, cls.loc, cls.warnings = bg.build(cls.tmp, "pizzeria_street", "Pizzeria street", PATHS,
                                                     "the Extra Cheese pizzeria street at night", log=lambda m: None)
        cls.layers = {k: png_io.read_rgba(os.path.join(cls.folder, f"{k}.png")) for k in bg.LAYER_IDS}

    def test_every_layer_is_one_16_9_frame(self):
        for k, a in self.layers.items():
            self.assertEqual(a.shape[:2], (bg.H, bg.W), k)
        self.assertEqual(self.warnings, [])
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "LICENSE.md")))

    def test_the_white_is_keyed_out_and_the_art_kept(self):
        mid, ground, fore = self.layers["mid"], self.layers["ground"], self.layers["fore"]
        self.assertLess(mid[30, 1250, 3], 10, "the sky above the alley is see-through")
        self.assertLess(mid[int(0.8 * bg.H), 960, 3], 10, "nothing under the buildings")
        self.assertEqual(mid[int(0.35 * bg.H), 960, 3], 255, "the pizzeria front is solid")
        self.assertLess(ground[int(0.3 * bg.H), 960, 3], 10, "nothing above the floor")
        self.assertEqual(ground[int(0.9 * bg.H), 960, 3], 255)
        self.assertEqual(self.layers["sky"][..., 3].min(), 255, "the sky is opaque")
        self.assertLess(fore[int(0.5 * bg.H), 1500, 3], 10)

    def test_the_measures(self):
        L = self.loc
        self.assertAlmostEqual(L["horizon"], bg.FRAME_HORIZON, delta=0.02, msg="the horizon lands where the fit puts it")
        self.assertTrue(L["horizon"] < L["floor"]["back"] < L["floor"]["front"] <= 1)
        self.assertEqual(L["fore"]["side"], "left")
        self.assertTrue(L["night"])
        self.assertLess(sum(hexrgb(L["fog"]["color"])), 3 * 90, "a night haze")
        pinks = [x for x in L["lights"] if hexrgb(x["color"])[0] > 200 and hexrgb(x["color"])[1] < 160]
        self.assertTrue(pinks, ("the neon sign glows", L["lights"]))
        self.assertTrue(any(abs(x["x"] - 0.47) < 0.15 and x["y"] < L["horizon"] for x in pinks), "the sign is over the pizzeria")

    def test_a_picture_that_breaks_the_rules_is_refused_with_what_to_redo(self):
        tmp = tempfile.mkdtemp()
        fore = png_io.read_rgba(PATHS["fore"])
        mid_fore = np.roll(fore, fore.shape[1] // 2 - 150, axis=1)           # the hydrant moved to the middle
        png_io.write_png(os.path.join(tmp, "fore.png"), mid_fore.astype(np.float64) / 255)
        with self.assertRaisesRegex(bg.LocationError, "left or right edge"):
            bg.build(tmp, "x_street", "X", {**PATHS, "fore": os.path.join(tmp, "fore.png")}, log=lambda m: None)
        white = np.ones((1024, 1536, 4))
        png_io.write_png(os.path.join(tmp, "white.png"), white)
        with self.assertRaisesRegex(bg.LocationError, "mid picture looks empty"):
            bg.build(tmp, "x_street", "X", {**PATHS, "mid": os.path.join(tmp, "white.png")}, log=lambda m: None)
        g = png_io.read_rgba(PATHS["ground"]).astype(np.float64) / 255
        g[700:] = 1.0                                                          # the floor stops halfway (white below)
        png_io.write_png(os.path.join(tmp, "g.png"), g)
        with self.assertRaisesRegex(bg.LocationError, "no floor along its bottom edge"):
            bg.build(tmp, "x_street", "X", {**PATHS, "ground": os.path.join(tmp, "g.png")}, log=lambda m: None)
        with self.assertRaisesRegex(bg.LocationError, "Upload all four"):
            bg.build(tmp, "x_street", "X", {**PATHS, "sky": None}, log=lambda m: None)

    def test_a_picture_of_another_size_is_fitted_to_the_same_frame(self):
        tmp = tempfile.mkdtemp()
        sky = png_io.read_rgba(PATHS["sky"])[::2, ::2]                       # half size
        png_io.write_png(os.path.join(tmp, "sky.png"), sky.astype(np.float64) / 255)
        _f, loc, warnings = bg.build(tmp, "half_sky", "Half sky", {**PATHS, "sky": os.path.join(tmp, "sky.png")}, log=lambda m: None)
        self.assertIn("not the same size", " ".join(warnings))
        self.assertAlmostEqual(loc["horizon"], self.loc["horizon"], delta=0.005)

    def test_fetch_downloads_the_channels_backgrounds_for_a_video(self):
        tmp = tempfile.mkdtemp()
        pub = os.path.join(tmp, "public")
        served = {f"https://r2.example/loc/{n}": os.path.join(self.folder, n) for n in os.listdir(self.folder)}

        def hub(tool, args):
            self.assertEqual((tool, args), ("channel_locations", {"channel_id": "ch1"}))
            return {"channel_id": "ch1", "locations": [
                {"key": "pizzeria_street", "name": "Pizzeria street", "files_base": "https://r2.example/loc/", "location": self.loc},
                {"key": "../evil", "files_base": "https://r2.example/x/", "location": {}}]}

        def dl(url, path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copy(served[url], path)
            return path
        r = bg.fetch("ch1", os.path.join(tmp, "locations.json"), pub, hub_fn=hub, download_fn=dl, root=os.path.join(tmp, "cache"))
        self.assertEqual([x["key"] for x in r["locations"]], ["pizzeria_street"], "a bad row is skipped")
        self.assertEqual(r["locations"][0]["base"], "locations/pizzeria_street")
        for k in bg.LAYER_IDS:
            self.assertTrue(os.path.isfile(os.path.join(pub, "locations", "pizzeria_street", f"{k}.png")))

    def test_the_hub_job_end_to_end(self):
        root = tempfile.mkdtemp()
        store = os.path.join(root, "r2")
        shutil.copytree(FIX, store)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=store)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}/"
        calls = []

        def hub(tool, args):
            calls.append((tool, args))
            if tool == "character_build_claim":
                return {"claim_id": "beef1234-0000", "build": {
                    "id": "b9", "channel_id": "ch1", "source": "location", "key": "pizzeria_street", "name": "Pizzeria street",
                    "input": {"location": {"words": "the Extra Cheese pizzeria street at night", "name": "Pizzeria street"},
                              "layers": {k: base + f"{k}.png" for k in bg.LAYER_IDS}}}}
            return {"ok": True}
        orig_upload, orig_still = cb._upload_rel, bg.still
        cb._upload_rel = lambda path, rel, bid, ch, hf: (f"https://r2.example/ytch/characters/{bid}/{rel}", rel, "image/png")

        def fake_still(folder, out=None, title=None, cast=None, run=None):
            p = os.path.join(folder, "still.png")
            shutil.copy(PATHS["sky"], p)
            return p
        bg.still = fake_still
        try:
            out = cb.job("b9", work=os.path.join(root, "work"), hub_fn=hub, log=lambda m: None)
        finally:
            cb._upload_rel, bg.still = orig_upload, orig_still
            srv.shutdown()
        self.assertEqual(out["status"], "preview", out)
        save = next(a for t, a in calls if t == "character_build_save")
        L = save["result"]["location"]
        self.assertEqual(L["files_base"], "https://r2.example/ytch/characters/b9-beef1234/pizzeria_street/")
        self.assertEqual(L["location_url"], L["files_base"] + "location.json")
        self.assertEqual(L["location"]["key"], "pizzeria_street")
        self.assertTrue(save["preview_url"].endswith("/still.png"))
        steps = [a["step"] for t, a in calls if t == "character_build_progress"]
        self.assertEqual(steps[:2], ["getting the pictures", "building the background"])


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class LocationCoreDraw(unittest.TestCase):
    def test_deno(self):
        """kits/libraries/location-core_test.ts: slow lights (no flash), no plate edge, the floor band, the layer order."""
        r = subprocess.run(["deno", "test", "--no-check", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/location-core_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=600,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
