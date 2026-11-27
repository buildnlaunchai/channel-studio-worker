"""Hub batch 5, phase 5: expressions that read, for every character (tools/autorig.py, tools/freestyle.py, rig-core).

From Debtland: on Maya, "angry" drew a toothy smile/smirk (the build mapped angry → the grin mouth) and "worried"
and "tired" looked the same. Now angry = lowered pinched brows + angry eyes + a frown or tight closed mouth (never a
smile, a grin or teeth); worried = raised inner brows + wider eyes + a small tense mouth; tired = half-closed lids +
flat brows + a relaxed mouth. Runs kits/libraries/expressions_test.ts (the same rules at draw time, rigs built before
this too) when deno is installed."""
import json
import os
import shutil
import subprocess
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import freestyle  # noqa: E402
import parts_sheet as ps  # noqa: E402

FULL = {p: {} for p in ps.ALL_PARTS}                                          # a v3 sheet: every face part drawn
MINIMAL = {p: {} for p in ps.CORE_PARTS}                                     # a Freestyle design / v1 sheet
GUS = os.path.join(REPO, "kits", "libraries", "samples", "gus-freestyle.json")


class ExpressionMapping(unittest.TestCase):
    def check(self, parts, label):
        ex = autorig.expressions_for(parts)
        a, w, t = ex["angry"], ex["worried"], ex["tired"]
        self.assertNotIn(a["mouth"], autorig.SMILE_MOUTHS, f"{label}: angry → {a['mouth']}")
        self.assertIn(a["mouth"], ("tight", "frown", "a"), label)
        self.assertEqual(a["brow"], "angry")
        for slot in ("eye", "brow", "mouth"):
            self.assertNotEqual(w[slot], t[slot], f"{label}: worried and tired share their {slot}")
        self.assertEqual((w["eye"], w["brow"]), ("wide", "worried"), label)
        self.assertEqual((t["eye"], t["brow"], t["mouth"]), ("half", "neutral", "x"), label)
        return ex

    def test_a_full_sheet(self):
        parts = dict(FULL, **{"mouth-tight": {}, "mouth-tense": {}})
        ex = self.check(parts, "full sheet")
        self.assertEqual((ex["angry"]["eye"], ex["angry"]["mouth"]), ("angry", "tight"))
        self.assertEqual(ex["worried"]["mouth"], "tense")

    def test_a_minimal_design_falls_back_to_a_closed_mouth_never_a_smile(self):
        ex = self.check(MINIMAL, "minimal")
        self.assertEqual(ex["angry"]["mouth"], "a")              # pressed lips (Rhubarb A), never B (teeth)
        self.assertEqual(ex["angry"]["eye"], "half")

    def test_the_tight_and_tense_mouths_are_drawn_in_the_characters_ink(self):
        rng = np.random.default_rng(1)
        x = np.zeros((40, 80, 4)); x[18:22, 10:70] = [0.15, 0.12, 0.1, 1.0]           # mouth-x: a line
        d = np.zeros((60, 80, 4)); d[10:50, 15:65] = [0.45, 0.12, 0.14, 1.0]; d[12:20, 20:60] = [0.97, 0.95, 0.92, 1.0]
        pieces = {"mouth-x": x, "mouth-a": x.copy(), "mouth-d": d, "eye-closed": x.copy(), "eye-half": x.copy(), "brow-raised": x.copy()}
        out, made = autorig.face_extras(pieces)
        for m in ("mouth-tight", "mouth-tense"):
            self.assertIn(m, made)
            px = out[m][..., :3][out[m][..., 3] > 0.5]
            self.assertGreater(len(px), 10)
            self.assertLess(float(px.mean()), 0.3, f"{m}: ink only, no teeth")         # dark: no white teeth in it
        tight, tense = out["mouth-tight"], out["mouth-tense"]
        self.assertGreater(tight.shape[1], tense.shape[1])                             # the tense mouth is small
        del rng

    def test_freestyle_characters_get_the_made_face_parts_too(self):
        design = freestyle.load(GUS)
        extra = freestyle.face_extra_parts(design)
        for p in ("eye-angry", "eye-sad", "mouth-tight", "mouth-tense", "brow-happy", "brow-surprised"):
            self.assertIn(p, extra)
        parts, _ = freestyle.rig_parts(design)
        ex = autorig.expressions_for(parts)
        self.assertEqual((ex["angry"]["eye"], ex["angry"]["mouth"]), ("angry", "tight"))
        self.assertEqual(ex["worried"]["mouth"], "tense")
        # the made SVG is as safe as a drawn part (the design's allow-list)
        for name, part in extra.items():
            self.assertIsNone(freestyle.check_svg(part["svg"], name), name)


@unittest.skipUnless(shutil.which("deno"), "deno is not installed")
class ExpressionRulesTest(unittest.TestCase):
    def test_deno(self):
        r = subprocess.run(["deno", "test", "--no-check", "--allow-read", "--allow-env=NODE_ENV", "--config", "kits/libraries/deno.test.json",
                            "kits/libraries/expressions_test.ts"], cwd=REPO, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "NO_COLOR": "1"})
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr[-3000:])
        self.assertIn("0 failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
