"""Snowy Studio quality tools: the art direction brief, the reference stills review, Places."""
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import art_brief  # noqa: E402
import place_plates as pp  # noqa: E402
import png_io  # noqa: E402
import ref_review as rr  # noqa: E402

GOOD = {"id": "S1", "place": "Records archive, basement, 3 a.m.",
        "details": ["steel shelving to the ceiling", "brown file boxes", "hand-written labels", "a bare bulb on a cord",
                    "a rolling ladder", "dust in the light", "a fire extinguisher", "a cracked floor tile", "a clipboard on a nail",
                    "a green exit sign"],
        "light": [{"source": "bare bulb", "color": "#ffd9a0", "side": "top"}],
        "near": ["a box lid"], "mid": ["the desk"], "far": ["shelves into darkness"], "focal": "the open box", "shot": "medium"}


def picture(path, w=640, h=360):
    a = np.zeros((h, w, 4), np.float64)
    a[: h // 2, :, :3] = [0.5, 0.7, 0.95]           # sky
    a[h // 2:, :, :3] = [0.35, 0.55, 0.25]          # ground
    a[h // 2 - 40: h // 2, 100:220, :3] = [0.4, 0.4, 0.45]   # a building
    a[..., 3] = 1
    png_io.write_png(path, a)


class Brief(unittest.TestCase):
    def test_good(self):
        r = art_brief.check({"scenes": [GOOD, dict(GOOD, id="S2", shot="close")]})
        self.assertTrue(r["ok"], r)

    def test_thin(self):
        r = art_brief.check({"scenes": [{"id": "S1", "place": "an office", "details": ["props", "desk"], "shot": "wide"}]})
        self.assertFalse(r["ok"])
        self.assertTrue(any("specific details" in p for p in r["problems"]))
        self.assertTrue(any("light" in p for p in r["problems"]))

    def test_variety_is_a_note(self):
        r = art_brief.check({"scenes": [dict(GOOD, id=f"S{i}", shot="wide") for i in range(4)]})
        self.assertTrue(r["ok"])
        self.assertTrue(any("shot variety" in n for n in r["notes"]))

    def test_recipe_coverage(self):
        r = art_brief.check({"scenes": [GOOD]}, {"shots": [{"id": "S1"}, {"id": "S2"}]})
        self.assertTrue(any("S2" in p for p in r["problems"]))


class RefReview(unittest.TestCase):
    def test_urls(self):
        pics, vids = rr.urls_in({"a": "https://x.r2.dev/ytch/a.png", "b": ["https://x.r2.dev/v.mp4?x=1", "https://x.r2.dev/ytch/a.png"]})
        self.assertEqual(pics, ["https://x.r2.dev/ytch/a.png"])
        self.assertEqual(vids, ["https://x.r2.dev/v.mp4?x=1"])

    def test_gaps(self):
        ref = {"brightness": 0.6, "contrast": 0.2, "saturation": 0.4, "detail": 0.03}
        ours = {"brightness": 0.3, "contrast": 0.2, "saturation": 0.4, "detail": 0.01}
        g = rr.gaps(ref, ours)
        self.assertTrue(any(x.startswith("brightness") for x in g) and any(x.startswith("detail") for x in g))
        self.assertEqual(rr.gaps(None, ours), [])

    def test_run_without_refs(self):
        d = tempfile.mkdtemp()
        try:
            st = os.path.join(d, "st")
            os.makedirs(st)
            picture(os.path.join(st, "still-0010.png"))
            res = rr.run_review(st, None, [], os.path.join(d, "out"))
            self.assertEqual(res["references"], 0)
            self.assertTrue(os.path.isfile(os.path.join(d, "out", "sheet.png")))
            self.assertIn("No reference pictures", open(os.path.join(d, "out", "ref-notes.md")).read())
        finally:
            shutil.rmtree(d)


class Places(unittest.TestCase):
    LOCS = [{"key": "records_archive", "name": "Records archive", "words": "basement, steel shelves", "made_for": "episode:e1"},
            {"key": "city_street", "name": "City street at night", "words": "neon, rain"}]

    def test_match(self):
        L, s = pp.match("The records archive", "basement shelves", self.LOCS)
        self.assertEqual(L["key"], "records_archive")
        L, s = pp.match("Office", "desks", self.LOCS)
        self.assertIsNone(L)
        L, s = pp.match("x", "", self.LOCS, key="city_street")
        self.assertEqual(L["key"], "city_street")

    def test_slug(self):
        self.assertEqual(pp.slug("The Records Archive!"), "the_records_archive")
        self.assertTrue(pp.KEY_RE.match(pp.slug("3rd floor")))

    def test_find(self):
        calls = []

        def hub(tool, args):
            calls.append(tool)
            if tool == "channel_locations":
                return {"locations": self.LOCS}
            if tool == "openai_budget":
                return {"places_maker": "openai", "cap_usd": 5, "spent_usd": 1}
        # 3 Dec 2026: reused only inside the video it was made for
        self.assertEqual(pp.find("c", "Records archive", hub_fn=hub, episode="e1")["status"], "reuse")
        self.assertEqual(pp.find("c", "Records archive", hub_fn=hub, episode="e2")["status"], "make")
        r = pp.find("c", "Hospital corridor", hub_fn=hub)
        self.assertEqual((r["status"], r["maker"], r["key"]), ("make", "openai", "hospital_corridor"))

        def hub2(tool, args):
            return {"locations": []} if tool == "channel_locations" else {"places_maker": "claude", "cap_usd": 5, "spent_usd": 0}
        self.assertEqual(pp.find("c", "Hospital", hub_fn=hub2)["maker"], "claude")

    def test_find_with_openai_saved_or_off(self):
        seen = []

        def hub(mode):
            def f(tool, args):
                seen.append((tool, args))
                if tool == "channel_locations":
                    return {"locations": self.LOCS}
                return {"places_maker": "claude", "openai_use": mode, "cap_usd": 5, "spent_usd": 0}
            return f
        # saved: a saved place is reused, a new one is drawn in code
        self.assertEqual(pp.find("c", "Records archive", hub_fn=hub("saved"), episode="e1")["status"], "reuse")
        r = pp.find("c", "Hospital", hub_fn=hub("saved"))
        self.assertEqual((r["status"], r["maker"], r["openai_use"]), ("make", "claude", "saved"))
        # off: never a painted place, not even a saved one
        r = pp.find("c", "Records archive", hub_fn=hub("off"), sample="s1")
        self.assertEqual((r["status"], r["maker"], r["openai_use"]), ("make", "claude", "off"))
        self.assertIn(("openai_budget", {"channel_id": "c", "episode_id": "e1"}), seen)
        self.assertIn(("openai_budget", {"channel_id": "c", "sample_id": "s1"}), seen)

    def test_prompt_has_no_people(self):
        p = pp.prompt("Records archive", "basement", ["Look: flat paper cut-outs"], dict(GOOD, mid=["Gus with a flashlight", "a desk"]))
        self.assertIn("No people", p)
        self.assertNotIn("Gus", p)
        self.assertIn("a desk", p)
        self.assertIn("flat paper cut-outs", p)

    def test_make(self):
        d = tempfile.mkdtemp()
        try:
            src = os.path.join(d, "src.png")
            picture(src, 1536, 1024)
            puts, saved = [], {}

            def hub(tool, args):
                if tool == "place_image":
                    self.assertIn("No people", args["prompt"])
                    return {"url": "https://x.r2.dev/ytch/characters/uploads/c/p.png", "cost_usd": 0.07, "model": "m"}
                if tool == "upload_url":
                    return {"signedUrl": "s", "contentType": "image/png", "publicUrl": "https://x.r2.dev/ytch/characters/" + args["file_name"]}
                if tool == "location_save":
                    saved.update(args)
                    return {"version": 1}

            res = pp.make("c", "records_archive", "Records archive", "basement", {"guide": {"sections": [{"kind": "style", "fields": {"Look": "paper"}}]}},
                          work=os.path.join(d, "w"), public=os.path.join(d, "pub"), hub_fn=hub,
                          put_fn=lambda up, path: puts.append(os.path.basename(path)), download_fn=lambda url, path: shutil.copy(src, path),
                          log=lambda *_: None)
            self.assertEqual(res["status"], "made")
            self.assertIn("location.json", puts)
            self.assertTrue(saved["files_base"].endswith("/places/records_archive/"))
            self.assertTrue(os.path.isfile(os.path.join(d, "pub", "locations", "records_archive", "far.png")))
            self.assertEqual(json.load(open(os.path.join(d, "w", "records_archive", "location.json")))["source"]["maker"], "openai")
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
