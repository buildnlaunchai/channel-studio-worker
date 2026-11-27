"""Tests for the character system (contract 28): Rhubarb lip sync (pinned install, cues, the per-line
pass with its word-time fallback, the TTS hook), the parts sheet (the layout, the prompt, the
auto-cut on the DIT sample sheet and on synthetic sheets, plain refusals), the auto-rig (joints
from shapes, the face found on the reference heads, the rig rig_library accepts, a person's
fixes), Freestyle designs (the SVG allow-list, the family style, the sheet), the build of every
source without Remotion (upload, OpenAI from a mocked generated sheet, freestyle), the Hub job
with a stand-in Hub, drafts, and the cast with built and draft characters and new people.
Needs numpy and scipy only (no Pillow, no Remotion, no Rhubarb, no network).
"""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import character_build as cb  # noqa: E402
import characters as ch  # noqa: E402
import eleven_tts as tts  # noqa: E402
import freestyle  # noqa: E402
import lipsync  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402
import reference  # noqa: E402
import rig_library as rl  # noqa: E402
import routing  # noqa: E402

SAMPLES = os.path.join(rl.LIBS, "samples")
SHEET = os.path.join(SAMPLES, "desmond-parts-sheet.png")
GUS = os.path.join(SAMPLES, "gus-freestyle.json")
CHANNEL = "00000000-0000-4000-8000-000000000001"
BUILD = "11111111-2222-4333-8444-555555555555"

_CUT = {}


def desmond_cut():
    if "p" not in _CUT:
        _CUT["p"] = ps.cut_sheet(ps.read_sheet(SHEET))
    return _CUT["p"]


def gus():
    return freestyle.load(GUS)


# ---------------------------------------------------------------- lip sync

class Completed:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


class LipSyncTest(unittest.TestCase):
    def test_pinned_release_has_a_hash_per_os(self):
        self.assertEqual(lipsync.RHUBARB["version"], "1.14.0")
        for k in ("linux", "macos", "windows"):
            a = lipsync.RHUBARB["assets"][k]
            self.assertRegex(a["sha256"], r"\A[0-9a-f]{64}\Z")
            self.assertIn("1.14.0", a["file"])
        self.assertEqual(lipsync.os_key("Darwin"), "macos")
        self.assertEqual(lipsync.os_key("Linux"), "linux")

    def test_cues_checked_and_turned_into_frames(self):
        cues = lipsync.check_cues([{"start": 0, "end": 0.1, "value": "X"}, {"start": 0.1, "end": 0.25, "value": "B"},
                                   {"start": 0.25, "end": 0.4, "value": "B"}, {"start": 0.4, "end": 0.5, "value": "A"}], 0.5)
        fr = lipsync.frames(cues, 30)
        self.assertEqual([f["shape"] for f in fr], ["X", "B", "A"])      # equal neighbours merge
        self.assertEqual(fr[1], {"from": 3, "to": 12, "shape": "B"})
        with self.assertRaises(lipsync.LipSyncError):
            lipsync.check_cues([{"start": 0, "end": 0.1, "value": "Q"}])
        with self.assertRaises(lipsync.LipSyncError):
            lipsync.check_cues([])

    def test_install_checks_the_hash(self):
        with tempfile.TemporaryDirectory() as d:
            def fetch(url, path):
                with zipfile.ZipFile(path, "w") as z:
                    z.writestr("Rhubarb-Lip-Sync-1.14.0-Linux/rhubarb", "#!/bin/sh\n")
            with self.assertRaises(lipsync.LipSyncError) as cm:
                lipsync.install(os.path.join(d, "r"), system="Linux", fetch=fetch, log=lambda *_: None)
            self.assertIn("SHA-256", str(cm.exception))
            self.assertFalse(os.path.exists(os.path.join(d, "r", "Rhubarb-Lip-Sync-1.14.0-Linux")))

    def test_a_line_rhubarb_cannot_read_falls_back_to_words(self):
        clips = [{"line_id": "L1", "file": "/nope/L1.mp3", "words": [{"word": "hi", "start": 0, "end": 0.3}]},
                 {"line_id": "L2", "file": "/nope/L2.wav", "words": []}]

        def run(cmd, **kw):
            if cmd[0] == "ffmpeg":
                open(cmd[-1], "wb").close()
                return Completed()
            if "--version" in cmd:
                return Completed(out="Rhubarb Lip Sync version 1.14.0\n")
            out = cmd[cmd.index("-o") + 1]
            if cmd[-1].endswith("L2.wav"):
                return Completed(rc=1, err="Error: could not read file\n")
            with open(out, "w") as fh:
                json.dump({"metadata": {"duration": 0.4}, "mouthCues": [{"start": 0, "end": 0.2, "value": "C"},
                                                                         {"start": 0.2, "end": 0.4, "value": "X"}]}, fh)
            self.assertIn("--dialogFile", cmd)
            return Completed()

        st = lipsync.annotate(clips, {"L1": "Hi."}, exe="/fake/rhubarb", run=run)
        self.assertEqual(st["rhubarb"], 1)
        self.assertEqual(st["words"], 1)
        self.assertEqual(clips[0]["mouth"][0]["value"], "C")
        self.assertIsNone(clips[1]["mouth"])
        self.assertIn("Rhubarb failed", clips[1]["mouth_error"])

    def test_without_rhubarb_every_line_keeps_its_words(self):
        clips = [{"line_id": "L1", "file": "a.mp3", "words": []}]
        st = lipsync.annotate(clips, exe="", run=lambda *a, **k: Completed())
        self.assertEqual({k: st[k] for k in ("rhubarb", "cached", "words", "error")},
                         {"rhubarb": 0, "cached": 0, "words": 1, "error": "Rhubarb 1.14.0 is not installed"})

    def test_tts_run_adds_the_mouth_and_never_fails_for_it(self):
        with tempfile.TemporaryDirectory() as d:
            jobs = os.path.join(d, "jobs.json")
            with open(jobs, "w") as fh:
                json.dump({"jobs": [{"line_id": "L001", "speaker": "gus", "voice_id": "abcdefgh12", "text": "Hello."}]}, fh)
            seen = {}

            def fake_run(*a, **k):
                return {"clips": [{"line_id": "L001", "speaker": "gus", "duration_s": 1.0, "file": "x.mp3", "words": []}],
                        "order": ["L001"], "failed": [], "stats": {"lines": 1}}

            def lip(clips, texts, **kw):
                seen["texts"] = texts
                clips[0]["mouth"] = [{"start": 0, "end": 1, "value": "C"}]
                return {"rhubarb": 1, "words": 0, "error": None}

            real = tts.run
            tts.run = fake_run
            try:
                with redirect_stdout(io.StringIO()):
                    code = tts.main(["run", jobs, "--out-dir", d, "--clips-out", os.path.join(d, "c.json"), "--no-cache"], lipsync_fn=lip)
            finally:
                tts.run = real
            self.assertEqual(code, 0)
            self.assertEqual(seen["texts"], {"L001": "Hello."})
            with open(os.path.join(d, "c.json")) as fh:
                self.assertEqual(json.load(fh)["clips"][0]["mouth"][0]["value"], "C")

    def test_assemble_puts_the_mouth_on_the_timeline(self):
        tl = reference.assemble([{"line_id": "L1", "duration_s": 1.0, "words": [], "mouth": [{"start": 0.1, "end": 0.5, "value": "D"}]},
                                 {"line_id": "L2", "duration_s": 1.0, "words": []}], gap_s=0.5)
        self.assertEqual(tl["lines"][0]["mouth"], [{"start": 0.1, "end": 0.5, "value": "D"}])
        self.assertNotIn("mouth", tl["lines"][1])
        tl = reference.assemble([{"line_id": "L1", "duration_s": 1.0, "words": []},
                                 {"line_id": "L2", "duration_s": 1.0, "words": [], "mouth": [{"start": 0, "end": 0.2, "value": "A"}]}], gap_s=0.5)
        self.assertEqual(tl["lines"][1]["mouth"][0]["start"], 1.5)


# ---------------------------------------------------------------- the parts sheet

def synthetic_sheet(drop=None, extra_speck=False, scale=1.0):
    """A white sheet with the LAYOUT's rows of outlined shapes (limbs tall, faces round)."""
    W, H = int(1024 * scale), int(1536 * scale)
    img = np.full((H, W, 3), 255, np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    y = int(40 * scale)
    heights = {"body": 210, "faces": 190, "limbs": 210, "hands": 90, "eyes": 34, "brows": 22, "mouths": 34, "expressions": 34}
    for row, parts in ps.LAYOUT:
        h = int(heights[row] * scale)
        n = len(parts)
        cw = W / (n + 1)
        for i, p in enumerate(parts):
            if p == drop:
                continue
            cx = cw * (i + 1)
            w = min(cw * 0.55, h * (0.35 if row in ("limbs",) else 0.8 if row != "brows" else 2.0))
            m = ((xx - cx) / (w / 2)) ** 2 + ((yy - (y + h / 2)) / (h / 2)) ** 2 <= 1
            edge = m & ~(((xx - cx) / (w / 2 - 3)) ** 2 + ((yy - (y + h / 2)) / (h / 2 - 3)) ** 2 <= 1)
            img[m] = (200, 150, 110)
            img[edge] = (30, 25, 22)
        y += h + int(40 * scale)
    if extra_speck:
        img[int(40 * scale) + 5:int(40 * scale) + 15, W - 20:W - 10] = (30, 25, 22)
    return img


class PartsSheetTest(unittest.TestCase):
    def test_layout_has_the_nine_rhubarb_mouths(self):
        # v3 (the current prompt): 8 rows, 43 parts; v2 adds a separate neck (44); v1 (older sheets): 7 rows, 33
        self.assertEqual(len(ps.PARTS), 43)
        self.assertEqual(len(ps.ALL_PARTS), 47)                    # 44 + hub batch 5's optional extras (grip hand, coat, prop)
        self.assertEqual(len(ps.CORE_PARTS), 33)
        self.assertTrue(set(ps.CORE_PARTS) <= set(ps.PARTS))
        self.assertEqual([p for _r, row in ps.LAYOUT_V2 if _r == "mouths" for p in row], [f"mouth-{m}" for m in "abcdefghx"])
        self.assertEqual([p for _r, row in ps.LAYOUT_V2 if _r == "expressions" for p in row],
                         ["mouth-smile", "mouth-grin", "mouth-frown", "mouth-shout", "mouth-sad"])
        self.assertEqual(set(ps.PART_WORDS), set(ps.ALL_PARTS))

    def test_prompt_names_every_row_and_the_mouths(self):
        t = ps.prompt("Desmond", "grey moustache", "flat 2D")
        for words in ("Row 1, BODY", "Row 2, FACE REFERENCE", "Row 7, MOUTHS (9 parts)", "pure white background", "Desmond", "grey moustache"):
            self.assertIn(words, t)
        self.assertIn("No text", t)
        self.assertIn("forearm", ps.part_prompt("forearm"))

    def test_the_torso_prompt_asks_for_what_cut_torsos_reads(self):
        t = ps.torso_prompt("Rico")
        for w in ("TWO TORSOS", "Rico", "IN FRONT of the collar", "three-quarter view facing RIGHT", "left to right", "30 pixels"):
            self.assertIn(w, t)
        self.assertEqual([p for _r, parts in ps.TORSO_LAYOUT for p in parts], ["torso-front", "torso-side"], "front, then three-quarter")

    def test_the_hub_copy_of_the_layout_and_prompts_is_current(self):
        with open(os.path.join(rl.LIBS, "parts-sheet.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), json.loads(json.dumps(ps.sheet_json())),
                             "run python3 tools/parts_sheet.py json --out kits/libraries/parts-sheet.json")

    def test_desmond_sample_sheet_is_cut_part_by_part(self):
        pieces, rep = desmond_cut()
        self.assertEqual(rep["layout"], "v1")                     # drawn with the first prompt: still cut
        self.assertEqual(set(pieces), set(ps.CORE_PARTS))
        self.assertEqual([r["found"] for r in rep["rows"]], [5, 2, 5, 4, 4, 4, 9])
        # the heads are taller than wide, the limbs much taller than wide, a mouth wider than tall
        w, h = rep["parts"]["head-front"]["size"]
        self.assertGreater(h, w)
        w, h = rep["parts"]["thigh"]["size"]
        self.assertGreater(h, 2 * w)
        w, h = rep["parts"]["mouth-x"]["size"]
        self.assertGreater(w, h)
        # cut out: transparent corners, no white halo
        a = pieces["torso-front"]
        self.assertEqual(float(a[0, 0, 3]), 0.0)
        self.assertLess(rep["parts"]["torso-front"]["halo"], 200)
        # eye whites inside the art stay opaque
        e = pieces["eye-open"]
        self.assertGreater(float(e[e.shape[0] // 2, e.shape[1] // 3, 3]), 0.9)

    def test_synthetic_sheet_and_a_stray_mark(self):
        pieces, rep = ps.cut_sheet(synthetic_sheet(extra_speck=True))
        self.assertEqual(rep["layout"], "v3")
        self.assertEqual(set(pieces), set(ps.PARTS))
        self.assertEqual(len(rep["rows"][0]["dropped"]), 1)          # the speck in row 1 is dropped, not a part

    def test_a_missing_part_is_refused_by_row(self):
        with self.assertRaises(ps.SheetError) as cm:
            ps.cut_sheet(synthetic_sheet(drop="hand-fist"))
        self.assertIn("Row 4 (hands)", str(cm.exception))
        self.assertIn("found 3 of 4", str(cm.exception))

    def test_bad_pictures_are_refused_in_plain_words(self):
        with self.assertRaises(ps.SheetError):
            ps.cut_sheet(np.full((1536, 1024, 3), 255, np.uint8))
        with self.assertRaises(ps.SheetError):
            ps.cut_sheet(np.zeros((1536, 1024, 3), np.uint8))
        with self.assertRaises(ps.SheetError):
            ps.cut_sheet(np.full((100, 100, 3), 255, np.uint8))

    def test_brows_are_stored_slanting_toward_the_nose(self):
        a = np.zeros((20, 60, 4))
        for x in range(60):                     # slants down to the LEFT: an angry brow drawn the other way
            a[2 + (59 - x) // 6: 6 + (59 - x) // 6, x, 3] = 1
        out = ps.orient("brow-angry", a)
        cols = np.where(out[..., 3].any(axis=0))[0]
        ys = np.arange(20)[:, None]
        left = (ys * out[:, cols[:5], 3]).sum() / out[:, cols[:5], 3].sum()
        right = (ys * out[:, cols[-5:], 3]).sum() / out[:, cols[-5:], 3].sum()
        self.assertGreater(right, left)

    def test_one_part_again(self):
        img = synthetic_sheet()[40:260, 0:300]                # a picture holding one head
        rgba = ps.cut_single(img, "head-front")
        self.assertGreater(rgba.shape[0], 100)


# ---------------------------------------------------------------- the auto-rig

class AutoRigTest(unittest.TestCase):
    def test_limb_joints_at_the_round_ends(self):
        m = np.zeros((220, 60), bool)
        m[10:210, 10:50] = True
        j = autorig.limb_joints(m)
        self.assertAlmostEqual(j["top"][0], 29.5, delta=1)
        self.assertAlmostEqual(j["top"][1], 30, delta=2)
        self.assertAlmostEqual(j["bottom"][1], 189, delta=2)
        s = np.zeros((200, 100), bool)
        s[0:160, 30:60] = True
        s[160:190, 20:95] = True                               # the shoe, toe to the right
        sj = autorig.shin_joints(s)
        self.assertEqual(sj["heel"], [20.0, 189.0])
        self.assertEqual(sj["toe"], [94.0, 189.0])

    def test_desmond_measured_joints(self):
        pieces, _ = desmond_cut()
        parts = autorig.measure(pieces)
        tj = parts["torso-front"]["joints"]
        self.assertLess(tj["shoulder_r"][0], tj["neck"][0])
        self.assertGreater(tj["shoulder_l"][0], tj["neck"][0])
        self.assertLess(tj["neck"][1], tj["waist"][1])
        hj = parts["head-front"]["joints"]
        self.assertLess(hj["chin"][1], hj["neck"][1])
        hp = parts["hips"]["joints"]
        self.assertLess(hp["hip_r"][0], hp["hip_l"][0])

    def test_the_face_is_found_on_the_reference_heads(self):
        p, _ = desmond_cut()
        for v in ("front", "side"):
            f = autorig.find_face(p[f"face-{v}"], p[f"head-{v}"], p["eye-open"], p["brow-neutral"], p["mouth-x"], v)
            self.assertTrue(f["found"], v)
            (x1, y1), (x2, y2) = f["eyes"]
            self.assertLess(x1, x2)
            self.assertAlmostEqual(y1, y2, delta=6)
            self.assertGreater(f["mouth"][1], y1)                 # the mouth under the eyes
            self.assertLess(f["brows"][0][1], y1)                 # the brows above
        front = autorig.find_face(p["face-front"], p["head-front"], p["eye-open"], p["brow-neutral"], p["mouth-x"], "front")
        mid = (front["eyes"][0][0] + front["eyes"][1][0]) / 2
        self.assertAlmostEqual(front["mouth"][0], mid, delta=8)

    def test_no_face_falls_back_to_proportions(self):
        p, _ = desmond_cut()
        f = autorig.find_face(p["head-front"], p["head-front"], p["eye-open"], p["brow-neutral"], p["mouth-x"], "front")
        self.assertFalse(f["found"])
        self.assertLess(f["eyes"][0][0], f["eyes"][1][0])

    def test_fixes_move_a_joint_and_refuse_outside_points(self):
        parts = {"thigh": {"size": [80, 260], "joints": {"top": [40, 40], "bottom": [40, 220]}}}
        autorig.apply_fixes(parts, {}, {"thigh": {"bottom": [42, 214]}})
        self.assertEqual(parts["thigh"]["joints"]["bottom"], [42.0, 214.0])
        with self.assertRaises(autorig.RigBuildError):
            autorig.apply_fixes(parts, {}, {"thigh": {"bottom": [500, 900]}})
        with self.assertRaises(autorig.RigBuildError):
            autorig.apply_fixes(parts, {}, {"thigh": {"knee": [1, 1]}})
        face = {}
        autorig.apply_fixes(parts, face, {"face-front": {"mouth": [10, 20]}})
        self.assertEqual(face["front"]["mouth"], [10, 20])

    def test_rig_has_every_rhubarb_mouth_and_the_old_classes(self):
        d = gus()
        parts, face = freestyle.rig_parts(d)
        rig = autorig.build_rig(parts, face, "Gus")
        vis = rig["face"]["visemes"]
        for s in "ABCDEFGHX":
            self.assertEqual(vis[s], s.lower())
        for cls in ("rest", "mbp", "ee", "eh", "ah", "wide", "oh", "oo", "fv"):
            self.assertIn(vis[cls], rig["slots"]["mouth"]["states"])
        self.assertEqual(set(rig["views"]), {"front", "three-quarter"})
        self.assertEqual(rig["views"]["three-quarter"]["faces"], "side")
        self.assertIn("walk", rig["gaits"])
        left = next(b for b in rig["views"]["front"]["bones"] if b["id"] == "forearm_l")
        right = next(b for b in rig["views"]["front"]["bones"] if b["id"] == "forearm_r")
        ua = parts["upper-arm"]["joints"]
        # a child on the mirrored left arm: its joint mirrored about the parent's pivot
        self.assertAlmostEqual(left["at"][0], 2 * ua["top"][0] - right["at"][0], delta=0.2)
        self.assertTrue(left.get("mirror"))


# ---------------------------------------------------------------- Freestyle designs

class FreestyleTest(unittest.TestCase):
    def test_gus_design_is_usable_and_its_own(self):
        d = gus()
        self.assertEqual(freestyle.problems(d), [])
        pr = freestyle.proportions(d["parts"])
        self.assertGreater(pr["shoulders"], freestyle.proportions(freestyle.load(os.path.join(SAMPLES, "desmond-freestyle.json"))["parts"])["shoulders"])

    def test_svg_allow_list(self):
        ok = '<path d="M0 0 L10 10 Z" fill="#112233" stroke="#000000" stroke-width="4"/>'
        self.assertIsNone(freestyle.check_svg(ok, "p"))
        for bad, why in (('<script>alert(1)</script>', "<script>"), ('<image href="https://x"/>', "<image>"),
                         ('<path d="M0 0" style="fill:red"/>', "style"), ('<path d="M0 0" fill="url(#g)"/>', "colors"),
                         ('<text>hi</text>', "<text>"), ('<path d="M0 0" onload="x()"/>', "onload"),
                         ('<g transform="translate(1 1) skewX(3)"><path d="M0 0"/></g>', "transform"), ('<path d="M0 0"', "valid SVG")):
            self.assertIn(why, freestyle.check_svg(bad, "p") or "", bad)

    def test_missing_parts_and_joints_are_named(self):
        d = gus()
        del d["parts"]["mouth-g"]
        d["parts"]["thigh"]["joints"].pop("bottom")
        probs = freestyle.problems(d)
        self.assertTrue(any("mouth-g" in p for p in probs))
        self.assertTrue(any("thigh.joints.bottom" in p for p in probs))

    def test_family_style(self):
        fam = freestyle.family_of([freestyle.load(os.path.join(SAMPLES, "desmond-freestyle.json"))])
        self.assertEqual(fam["line"], 5)
        self.assertEqual(freestyle.family_problems(gus(), fam), [])           # same line, ink, nearby palette
        loud = gus()
        loud["style"].update(line=14, ink="#FF00FF", palette=["#00FF00", "#FF00FF", "#00FFFF", "#FFFF00"])
        probs = freestyle.family_problems(loud, fam)
        self.assertEqual(len(probs), 3)
        self.assertIn("14 px", probs[0])

    def test_sheet_lays_out_every_part(self):
        svg, k = freestyle.sheet_svg(gus())
        self.assertEqual(svg.count(f') scale({k:.4f})">'), 33)       # every part placed once, at the one sheet scale
        self.assertGreater(k, 0.3)


# ---------------------------------------------------------------- building every source (no Remotion)

class BuildTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _check_built(self, folder, png=True):
        with open(os.path.join(folder, "parts.json")) as fh:
            m = json.load(fh)
        self.assertEqual(m["kind"], "rig")
        self.assertTrue(m["library"].startswith("built-"))
        c = m["parts"]["character"][m["defaults"]["character"]]
        self.assertEqual(set(c["views"]), {"front", "three-quarter"})
        for g in ("walk", "run"):
            self.assertGreater(c["rig"]["gaits"][g]["stride"], 20)
        ext = ".png" if png else ".svg"
        self.assertTrue(all(p["file"].endswith(ext) for k, p in c["rig"]["pieces"].items()))
        for f in m["files"]:
            self.assertTrue(os.path.isfile(os.path.join(folder, f)), f)
        self.assertTrue(set(m["actions"]) >= {"point", "open_palm", "fist", "wave", "hand_on_hip", "walk", "run", "jump"})
        return m

    def test_upload_desmond(self):
        folder = cb.from_sheet(SHEET, self.d, "desmond", "Desmond", "upload", BUILD, log=lambda *_: None)
        m = self._check_built(folder)
        with open(os.path.join(folder, "build.json")) as fh:
            b = json.load(fh)
        self.assertTrue(b["face"]["front"]["found"] and b["face"]["side"]["found"])
        self.assertEqual(m["library"], cb.library_id("desmond", BUILD))
        self.assertTrue(os.path.isfile(os.path.join(folder, "source", "sheet.png")))

    def test_openai_from_a_mocked_generated_sheet(self):
        # the Hub made the sheet with OpenAI (mocked: no API call); the worker cuts and rigs it like an upload
        folder = cb.from_sheet(SHEET, self.d, "gus", "Gus", "openai", "openai-mock", log=lambda *_: None)
        m = self._check_built(folder)
        self.assertIn("OpenAI", m["art_style"])

    def test_fix_this_part_new_picture_and_nudge(self):
        pdir = os.path.join(self.d, "parts")
        os.makedirs(pdir)
        hand = (desmond_cut()[0]["hand-open"] * 255).astype(np.uint8)
        png_io.write_png(os.path.join(pdir, "hand-fist.png"), hand)
        fixes = {"joints": {"thigh": {"bottom": [36, 180]}}}
        folder = cb.from_sheet(SHEET, self.d, "desmond", "Desmond", "upload", BUILD, fixes, pdir, log=lambda *_: None)
        with open(os.path.join(folder, "build.json")) as fh:
            b = json.load(fh)
        self.assertEqual(b["replaced"], ["hand-fist"])
        self.assertEqual(b["parts"]["thigh"]["joints"]["bottom"], [36.0, 180.0])

    def test_freestyle_gus(self):
        folder = cb.from_design(gus(), self.d, BUILD, log=lambda *_: None)
        self._check_built(folder, png=False)
        with open(os.path.join(folder, "build.json")) as fh:
            b = json.load(fh)
        self.assertTrue(b["look"].startswith("Stocky"))

    def test_freestyle_family_refusal(self):
        loud = gus()
        loud["style"]["line"] = 20
        fam = freestyle.family_of([freestyle.load(os.path.join(SAMPLES, "desmond-freestyle.json"))])
        with self.assertRaises(cb.BuildError) as cm:
            cb.from_design(loud, self.d, BUILD, fam, log=lambda *_: None)
        self.assertIn("family style", cm.exception.error)

    def test_a_bad_sheet_fails_with_a_suggestion(self):
        p = os.path.join(self.d, "white.png")
        png_io.write_png(p, np.full((1536, 1024, 4), 255, np.uint8))
        with self.assertRaises(cb.BuildError) as cm:
            cb.from_sheet(p, self.d, "x", "X", log=lambda *_: None)
        self.assertIn("prompt", cm.exception.suggestion)


class FakeHub:
    def __init__(self, build):
        self.build, self.calls = build, []

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "character_build_claim":
            return {"build": self.build, "claim_id": "c1"}
        if tool == "upload_url":
            k = f"ytch/characters/{args['file_name']}"
            return {"signedUrl": "https://r2.example/put", "publicUrl": f"https://pub.example/{k}", "key": k, "contentType": "image/png"}
        return {"ok": True}


class JobTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.saved = (cb.preview, cb._download, cb._upload_rel, cb.library_preview)
        def fake_preview(folder, *a, **k):
            png_io.write_png(os.path.join(folder, "sheet.png"), np.zeros((4, 4, 4), np.uint8))
            return {"sheet": os.path.join(folder, "sheet.png")}
        cb.preview = fake_preview
        cb._download = lambda url, path: shutil.copyfile(SHEET, path) or path
        cb._upload_rel = lambda path, rel, b, c, h: (h("upload_url", {"file_name": f"{b}/{rel}", "kind": "character", "channel_id": c})["publicUrl"], None, "x")

    def tearDown(self):
        cb.preview, cb._download, cb._upload_rel, cb.library_preview = self.saved
        shutil.rmtree(self.d, ignore_errors=True)

    def test_upload_job_saves_the_still_preview(self):
        hub = FakeHub({"id": BUILD, "channel_id": CHANNEL, "source": "upload", "key": "desmond", "name": "Desmond",
                       "input": {"sheet_url": "https://pub.example/sheet.png"}})
        res = cb.job(BUILD, work=self.d, hub_fn=hub, log=lambda *_: None)
        self.assertEqual(res["status"], "preview")
        save = next(a for t, a in hub.calls if t == "character_build_save")
        self.assertTrue(save["preview_url"].endswith("/sheet.png"))
        r = save["result"]
        self.assertEqual(r["rig"]["source"], "upload")
        self.assertTrue(r["rig"]["files_base"].endswith(f"{BUILD}-c1/"))   # a new folder per claim (never a cached old file)
        self.assertEqual(r["rig"]["build_id"], BUILD)
        self.assertEqual(r["parts"]["view"], "three-quarter")
        self.assertTrue(all(a.get("kind") == "character" for t, a in hub.calls if t == "upload_url"))
        steps = [a["step"] for t, a in hub.calls if t == "character_build_progress"]
        self.assertEqual(steps, ["cutting", "drawing the preview", "uploading"])

    def test_freestyle_job_without_a_design_fails_plainly(self):
        hub = FakeHub({"id": BUILD, "channel_id": CHANNEL, "source": "freestyle", "key": "gus", "name": "Gus", "input": {}})
        res = cb.job(BUILD, work=self.d, hub_fn=hub, log=lambda *_: None)
        self.assertEqual(res["status"], "failed")
        fail = next(a for t, a in hub.calls if t == "character_build_fail")
        self.assertIn("Regenerate", fail["suggestion"])

    def test_a_person_cancelled(self):
        hub = FakeHub({"id": BUILD, "channel_id": CHANNEL, "source": "upload", "key": "d", "name": "D",
                       "input": {"sheet_url": "https://pub.example/sheet.png"}})
        real = hub.__call__

        def stop(tool, args):
            if tool == "character_build_progress":
                return {"stop": True}
            return real(tool, args)

        res = cb.job(BUILD, work=self.d, hub_fn=stop, log=lambda *_: None)
        self.assertEqual(res, {"status": "stopped"})

    def test_draft_body_for_a_new_person(self):
        hub = FakeHub({})
        res = cb.draft(CHANNEL, "night guard", "The script needs a guard in S2 and S5.", design_path=GUS, work=self.d, hub_fn=hub,
                       log=lambda *_: None)
        b = res["body"]
        self.assertEqual(b["channel_id"], CHANNEL)
        self.assertEqual(b["character"]["key"], "gus")
        self.assertTrue(b["character"]["library"].startswith("built-gus-"))
        self.assertEqual(b["character"]["rig"]["source"], "freestyle")


# ---------------------------------------------------------------- the cast: built, drafts, new people

class CastTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.folder = cb.from_design(gus(), os.path.join(self.d, "src"), BUILD, log=lambda *_: None)
        self.lib = os.path.basename(self.folder)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _download(self, url, path):
        rel = url.split(f"{BUILD}/", 1)[1]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(os.path.join(self.folder, rel), path)
        return path

    def answer(self, draft=False):
        return {"channel_id": CHANNEL, "new_character_source": "freestyle", "characters": [{
            "key": "gus", "name": "Gus", "role": "night-shift security guard", "library": self.lib,
            "parts": {"character": "gus", "view": "three-quarter"}, "poses": {}, "seed": 9, "status": "draft" if draft else "active",
            "rig": {"source": "freestyle", "files_base": f"https://pub.example/ytch/characters/{BUILD}/",
                    "manifest_url": f"https://pub.example/ytch/characters/{BUILD}/parts.json", "build_id": BUILD},
            "draft": draft}]}

    def test_fetch_downloads_a_built_character_and_its_design(self):
        built = os.path.join(self.d, "cache")
        pub = os.path.join(self.d, "public")
        cast = ch.fetch(CHANNEL, hub_fn=lambda t, a: self.answer(), built_root=built, download_fn=self._download, public=pub)
        c = cast["characters"][0]
        self.assertEqual(c["kind"], "rig")
        self.assertEqual(c["library"], self.lib)
        self.assertIn("wave", c["actions"])
        self.assertEqual(cast["built"][self.lib]["base"], f"built/{self.lib}")
        self.assertTrue(os.path.isfile(os.path.join(pub, "built", self.lib, "parts.json")))
        self.assertTrue(os.path.isfile(os.path.join(built, self.lib, "source", "design.json")))
        fam = ch.family(cast, built)
        self.assertEqual(fam["members"], ["gus"])
        self.assertEqual(cast["new_character_source"], "freestyle")

    def test_a_draft_is_on_screen_but_not_in_the_family(self):
        built = os.path.join(self.d, "cache")
        cast = ch.fetch(CHANNEL, hub_fn=lambda t, a: self.answer(draft=True), built_root=built, download_fn=self._download)
        self.assertTrue(cast["characters"][0]["draft"])
        self.assertIsNone(ch.family(cast, built))

    def test_unsafe_or_missing_files_are_refused(self):
        a = self.answer()
        a["characters"][0]["rig"]["files_base"] = "http://insecure/"
        with self.assertRaises(ch.CastError):
            ch.fetch(CHANNEL, hub_fn=lambda t, x: a, built_root=os.path.join(self.d, "c"), download_fn=self._download)

    def test_a_new_person_needs_a_design_before_the_plan_is_final(self):
        cast = ch.load_cast({"channel_id": CHANNEL, "characters": []})
        plan = {"scenes": [{"id": "S1", "characters": [{"name": "Night guard", "acting": "patrols", "appearance": "new",
                                                         "role": "night guard"}]},
                           {"id": "S2", "characters": [{"name": "Night guard", "acting": "listens", "appearance": "new",
                                                         "role": "night guard"}]}]}
        rep = ch.check_people(plan, cast)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["problems"], [])
        self.assertEqual(rep["designs_needed"], [{"role": "night guard", "name": "Night guard", "look": None, "scenes": ["S1", "S2"]}])


class RoutingAndLibraryTest(unittest.TestCase):
    def test_character_build_route(self):
        r = routing.route(f"character_build {BUILD}")
        self.assertEqual(r["task"], "tasks/character-build.md")
        self.assertIsNone(routing.route(f"character_build {BUILD} and draw a cat")["task"])

    def test_svg_pieces_have_sizes(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.svg"), "w") as fh:
                fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80" viewBox="0 0 120 80"></svg>')
            with open(os.path.join(d, "b.svg"), "w") as fh:
                fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 40"></svg>')
            png_io.write_png(os.path.join(d, "c.png"), np.zeros((5, 7, 4), np.uint8))
            self.assertEqual(rl.piece_sizes(d), {"a": (120, 80), "b": (30, 40), "c": (7, 5)})

    def test_png_round_trip_without_pillow(self):
        with tempfile.TemporaryDirectory() as d:
            a = (np.random.default_rng(1).random((9, 11, 4)) * 255).astype(np.uint8)
            png_io.write_png(os.path.join(d, "x.png"), a)
            w, h, rgba = rl.read_png_rgba(os.path.join(d, "x.png"))
            self.assertEqual((w, h), (11, 9))
            self.assertEqual(np.frombuffer(rgba, np.uint8).reshape(9, 11, 4).tolist(), a.tolist())


if __name__ == "__main__":
    unittest.main()
