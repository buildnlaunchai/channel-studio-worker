"""Custom actions (hub batch 1, phase 4): "Rico rides his scooter". The plan and its prompt, the action built on
Rico (built from his real sheet) from a props sheet Claude drew in code (fixtures/make_rico_scooter_sheet.py), the
Hub job end to end (a fake Hub and a local file server for R2), and the same on a library rig character (Mira).
No Remotion: the still is faked in the job test."""
import functools
import http.server
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))

import character_build as cb  # noqa: E402
import custom_action as ca  # noqa: E402
import rig_library as rl  # noqa: E402

FIX = os.path.join(HERE, "fixtures")
SHEET = os.path.join(FIX, "rico-scooter-sheet.png")


class Plan(unittest.TestCase):
    def test_plain_words_to_an_action(self):
        p = ca.plan("rides a red delivery scooter", "Rico", "red jacket, yellow cap", "flat cartoon")
        self.assertEqual((p["id"], p["kind"], p["label"]), ("ride_scooter", "ride", "Rides a red delivery scooter"))
        self.assertEqual([x["part"] for x in p["props"]], ["scooter-body", "scooter-wheel"])
        self.assertEqual([r["parts"] for r in p["rows"]], [["hand-grip"], ["scooter-body", "scooter-wheel"]])
        for w in ("Rico", "red scooter WITHOUT its wheels", "delivery box", "ONE wheel", "30 pixels", "ROUND", "SAME SCALE"):
            self.assertIn(w, p["prompt"])

    def test_other_actions(self):
        self.assertEqual(ca.plan("cooks at a stove")["id"], "cook_stove")
        self.assertEqual(ca.plan("is riding his bike")["id"], "ride_bicycle")
        self.assertEqual(ca.plan("carries a ladder")["id"], "carry_ladder")
        self.assertEqual(ca.plan("cooks at a stove", body="quadruped")["pose_parts"], [], "an animal has no hands to draw")
        with self.assertRaises(ca.ActionError):
            ca.plan("x")

    def test_a_prop_from_the_library_is_not_drawn_again(self):
        p = ca.plan("rides a red delivery scooter", reuse=("scooter",))
        self.assertEqual([r["parts"] for r in p["rows"]], [["hand-grip"]])
        self.assertIn("Do not draw", p["prompt"])


class RicoRides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.folder = cb.from_sheet(os.path.join(FIX, "rico-sheet-v8.png"), cls.tmp, "rico", "Rico", "upload", "rico-actions",
                                   torso_path=os.path.join(FIX, "rico-torso-neck.png"), log=lambda m: None)
        cls.pristine = os.path.join(tempfile.mkdtemp(), os.path.basename(cls.folder))
        shutil.copytree(cls.folder, cls.pristine)
        cls.plan = ca.plan("rides a red delivery scooter", "Rico")
        cls.res = ca.build(cls.folder, cls.plan, SHEET, log=lambda m: None)
        with open(os.path.join(cls.folder, "parts.json")) as fh:
            cls.m = json.load(fh)
        cls.rig = cls.m["parts"]["character"]["rico"]["rig"]

    def test_the_action_is_on_the_character(self):
        a = self.m["actions"]["ride_scooter"]
        self.assertEqual((a["label"], a["pose"], a.get("loop"), a.get("travel")), ("Rides a red delivery scooter", "ride_scooter", True, True))
        for keep in ("point", "wave", "walk", "run"):
            self.assertIn(keep, self.m["actions"], "its own actions stay")
        self.assertIn("grip", self.rig["slots"]["hand"]["states"])
        left, right, top = a["reach"]
        self.assertTrue(left > 0.2 and right > 0.2, ("the scooter reaches past Rico's box on both sides", a["reach"]))
        self.assertNotIn("reach", self.m["actions"]["wave"], "a plain gesture has no props")

    def test_props_show_only_during_the_action(self):
        view = self.rig["views"]["three-quarter"]
        props = [b["id"] for b in view["bones"] if b.get("prop")]
        self.assertEqual(sorted(props), ["scooter_body", "scooter_wheel_back", "scooter_wheel_front"])
        pv = self.rig["poses"]["ride_scooter"]["views"]["three-quarter"]
        self.assertEqual(sorted(pv["show"]), sorted(props))
        self.assertEqual(set(pv["spin"]), {"scooter_wheel_back", "scooter_wheel_front"})
        self.assertEqual(len(pv["bob"]), 2)
        self.assertNotIn("scooter_body", [b["id"] for b in self.rig["views"]["front"]["bones"]])
        d = view["draw"]
        self.assertLess(d.index("thigh_l"), d.index("scooter_body"), "the far leg behind the scooter")
        self.assertLess(d.index("scooter_body"), d.index("thigh_r"), "the near leg in front of it")

    def test_the_hands_reach_the_handlebar_and_the_wheels_touch_the_floor(self):
        design = self.res["design"]["views"]["three-quarter"]
        self.assertLess(min(design["reach_error"].values()), 12, design["reach_error"])
        sizes = {k: tuple(v["size"]) for k, v in self.rig["pieces"].items()}
        pv = self.rig["poses"]["ride_scooter"]["views"]["three-quarter"]
        shift = self.rig["views"]["three-quarter"]["shift"]
        placed = rl.rig_pose(self.rig, "three-quarter", sizes, angles=pv["angles"], states=pv["slots"], offset=(0.0, shift + pv["drop"]))
        rest = rl.rig_pose(self.rig, "three-quarter", sizes, offset=(0.0, shift))
        ground = max(rl._lowest_contact(self.rig, rest, f)[0][1] for f in rl.rig_feet(self.rig, "three-quarter"))
        for w in ("scooter_wheel_back", "scooter_wheel_front"):
            b = placed[w]
            size = sizes[b["piece"]]
            bottom = max(rl.apply_affine(b["image"], x, y)[1] for x, y in ((0, size[1]), (size[0], size[1]), (size[0] / 2, size[1])))
            self.assertLess(abs(bottom - ground), 0.06 * size[1] + 8, (w, bottom, ground))

    def test_the_rest_box_ignores_hidden_props(self):
        with open(os.path.join(self.pristine, "parts.json")) as fh:
            before = json.load(fh)
        self.assertEqual(before["families"]["rig"]["view"], self.m["families"]["rig"]["view"], "a hidden scooter never shrinks Rico")

    def test_the_hub_job_end_to_end(self):
        """A fake Hub, R2 served from a folder: claim -> fetch Rico -> cut -> build -> still -> upload -> save."""
        root = tempfile.mkdtemp()
        store = os.path.join(root, "r2")
        os.makedirs(store)
        shutil.copytree(self.pristine, os.path.join(store, "rico-built"))
        shutil.copy(SHEET, os.path.join(store, "props.png"))
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=store)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}/"
        calls = []

        def hub(tool, args):
            calls.append((tool, args))
            if tool == "character_build_claim":
                return {"claim_id": "c0ffee12-0000", "build": {
                    "id": "b1", "channel_id": "ch1", "source": "action", "key": "rico", "name": "Rico",
                    "input": {"character": {"id": "char1", "name": "Rico", "source": "upload", "files_base": base + "rico-built/",
                                            "manifest_url": base + "rico-built/parts.json"},
                              "action": self.plan, "sheet_url": base + "props.png"}}}
            if tool == "upload_url":
                return {"signedUrl": "x", "publicUrl": f"https://r2.example/ytch/characters/{args['file_name']}", "contentType": "image/png",
                        "key": f"ytch/characters/{args['file_name']}"}
            return {"ok": True}
        orig_upload, orig_still = cb._upload_rel, cb.action_still
        cb._upload_rel = lambda path, rel, bid, ch, hf: (f"https://r2.example/ytch/characters/{bid}/{rel}", rel, "image/png")

        def fake_still(folder, action, out=None, title=None, run=None):
            p = os.path.join(folder, f"action-{action}.png")
            shutil.copy(SHEET, p)
            return p
        cb.action_still = fake_still
        try:
            out = cb.job("b1", work=os.path.join(root, "work"), hub_fn=hub, log=lambda m: None)
        finally:
            cb._upload_rel, cb.action_still = orig_upload, orig_still
            srv.shutdown()
        self.assertEqual(out["status"], "preview", out)
        save = next(a for t, a in calls if t == "character_build_save")
        r = save["result"]
        self.assertEqual(r["action"], {"id": "ride_scooter", "label": "Rides a red delivery scooter"})
        self.assertTrue(r["rig"]["manifest_url"].endswith("/parts.json") and "b1-c0ffee12/" in r["rig"]["files_base"])
        self.assertEqual(sorted(p["key"] for p in r["props"]), ["scooter-body", "scooter-wheel"])
        self.assertTrue(all(p["url"].startswith("https://r2.example/") for p in r["props"]))
        self.assertTrue(save["preview_url"].endswith("action-ride_scooter.png"))
        self.assertEqual(r["library"], self.m["library"], "the same character: its library id stays")


class MiraRides(unittest.TestCase):
    def test_a_library_rig_character_gets_its_own_built_copy(self):
        tmp = tempfile.mkdtemp()
        folder = cb.fetch_character({"library": "caparison-rigs", "parts": {"character": "mira-hale"}}, tmp, "mira", "Mira Hale",
                                    log=lambda m: None)
        self.assertTrue(os.path.basename(folder).startswith("built-mira-"))
        res = ca.build(folder, ca.plan("rides a red delivery scooter", "Mira"), SHEET, log=lambda m: None)
        with open(os.path.join(folder, "parts.json")) as fh:
            m = json.load(fh)
        self.assertIn("ride_scooter", m["actions"])
        self.assertIn("write", m["actions"], "Mira keeps her own gestures")
        self.assertEqual(res["action"]["id"], "ride_scooter")
        self.assertTrue(math.isfinite(res["design"]["views"]["three-quarter"]["drop"]))


if __name__ == "__main__":
    unittest.main()
