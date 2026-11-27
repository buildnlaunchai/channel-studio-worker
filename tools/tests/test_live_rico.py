"""The live Hub build of Rico (Upload rig + the torso-with-neck picture) through the cloud's own path
(character_build.job: claim, download, build, preview, upload, save) with the same files as the person
(fixtures/rico-sheet-v8.png + fixtures/rico-torso-neck.png), and the person's note ("Tell Claude what's wrong").

The live preview showed the head floating above the neck (a gap, the neck's flat top showing) and a colored
rim on the outlines that is not in the sheet. Checked here, on every path that places or draws the head:
  - the chin always overlaps the drawn neck's flat top and the head hides all of it, in every view and every
    pose (rest, gestures, walk, run), after any fix, note or rounding (autorig.secure_drawn_neck, neck_check);
  - no outline color or halo is added: ChatGPT's ringing around strong lines is not kept as faint ink, and the
    hidden pixels under a piece carry its own colors, so a renderer that filters without premultiplying cannot
    draw a rim either (autorig.bleed);
  - a build's files go to a new folder per claim, so the Hub never mixes in an older attempt's cached files;
  - a note is turned into changes, applied, and the result says what changed (measured), and what did not.
Needs numpy and scipy only (the preview is not rendered here; the stills are Remotion's).
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import autorig  # noqa: E402
import build_notes  # noqa: E402
import character_build as cb  # noqa: E402
import parts_sheet as ps  # noqa: E402
import png_io  # noqa: E402

SHEET = os.path.join(HERE, "fixtures", "rico-sheet-v8.png")
TORSO = os.path.join(HERE, "fixtures", "rico-torso-neck.png")
BUILD = "a3b1c2d4-0000-4000-8000-00000000c10d"
CHANNEL = "00000000-0000-4000-8000-000000000001"
CLAIM = "9f8e7d6c-1111-4222-8333-444455556666"
HUB_BG = np.array([0.96, 0.95, 0.93])          # the Hub's light card behind a preview


class Hub:
    """The Hub as the cloud run sees it: the build (input with sheet_url and torso_url, fixes), the uploads."""

    def __init__(self, fixes=None, claim=CLAIM):
        self.fixes, self.claim, self.calls = fixes, claim, []

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "character_build_claim":
            return {"claim_id": self.claim, "build": {
                "id": BUILD, "channel_id": CHANNEL, "source": "upload", "key": "rico", "name": "Rico", "attempt": 2,
                "input": {"sheet_url": "https://pub.example/ytch/characters/uploads/c/1-sheet-rico.png",
                          "torso_url": "https://pub.example/ytch/characters/uploads/c/2-torso-rico.png"},
                "fixes": self.fixes, "previous": []}}
        if tool == "upload_url":
            k = f"ytch/characters/{args['file_name']}"
            return {"signedUrl": "https://r2.example/put", "publicUrl": f"https://pub.example/{k}", "key": k, "contentType": "image/png"}
        if tool == "character_build_progress":
            return {"stop": False}
        return {"ok": True}

    def saved(self):
        return next(a for t, a in self.calls if t == "character_build_save")


def _download(url, path):
    shutil.copyfile(TORSO if "torso" in url else SHEET, path)
    return path


class CloudPath(unittest.TestCase):
    """character_build.job as the cloud runs it, with the preview stubbed (Remotion is not needed for these checks)."""

    @classmethod
    def setUpClass(cls):
        cls.saved = (cb.preview, cb._download, cb._upload_rel)

        def fake_preview(folder, *a, **k):
            png_io.write_png(os.path.join(folder, "sheet.png"), np.zeros((4, 4, 4), np.uint8))
            return {"sheet": os.path.join(folder, "sheet.png")}
        cb.preview = fake_preview
        cb._download = _download
        cb._upload_rel = lambda path, rel, b, c, h: (h("upload_url", {"file_name": f"{b}/{rel}", "kind": "character", "channel_id": c})["publicUrl"], None, "x")
        cls.d = tempfile.mkdtemp()
        cls.runs = {}

    @classmethod
    def tearDownClass(cls):
        cb.preview, cb._download, cb._upload_rel = cls.saved
        shutil.rmtree(cls.d, ignore_errors=True)

    @classmethod
    def run_job(cls, name, fixes=None, changes=None, claim=CLAIM):
        if name not in cls.runs:
            hub = Hub(fixes, claim)
            work = os.path.join(cls.d, name)
            cpath = None
            if changes is not None:
                os.makedirs(work, exist_ok=True)
                cpath = os.path.join(work, "changes.json")
                with open(cpath, "w", encoding="utf-8") as fh:
                    json.dump(changes, fh)
            res = cb.job(BUILD, work=work, hub_fn=hub, log=lambda *_: None, changes_path=cpath)
            assert res["status"] == "preview", res
            folder = os.path.dirname(res["sheet"])
            with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
                cls.runs[name] = (hub, folder, json.load(fh))
        return cls.runs[name]

    # ------------------------------------------------------------ the neck

    def test_the_chin_overlaps_the_drawn_neck_in_every_view(self):
        _, _, b = self.run_job("plain")
        self.assertEqual(set(b["neck"]), {"front", "three-quarter"})
        for v, r in b["neck"].items():
            with self.subTest(v):
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["covered"], 1.0)                               # none of the flat top shows
                self.assertGreaterEqual(r["overlap"], autorig.NECK_OVERLAP_MIN * r["head_h"])   # the chin on the neck
                self.assertEqual(r["lowered"], 0.0)                               # measured right the first time
        for t in ("torso-front", "torso-side"):
            self.assertTrue(b["parts"][t].get("neck_drawn"))                     # the torso picture's own neck
        self.assertIn("seat", b["parts"]["head-front"]["joints"])

    def test_every_pose_the_sheet_and_videos_show_keeps_the_neck_hidden(self):
        _, folder, b = self.run_job("plain")
        posed = b["neck_poses"]
        self.assertGreaterEqual(posed["checked"], 20)                             # rest, 5 gestures x 2 views, walk, run
        self.assertEqual(posed["bad"], [])
        self.assertGreaterEqual(posed["worst"], autorig.NECK_COVER_MIN)
        self.assertEqual(cb.neck_check(folder), posed)                            # the same on the written rig

    def test_a_head_moved_up_is_put_back_on_the_neck(self):
        # a fix that lifts the head (or any rounding): the guard lowers it until the chin covers the neck again
        _, _, plain = self.run_job("plain")
        lift = {t: {"neck": [plain["parts"][t]["joints"]["neck"][0], plain["parts"][t]["joints"]["neck"][1] - 30]}
                for t in ("torso-front", "torso-side")}
        _, folder, b = self.run_job("lifted", fixes={"joints": lift})
        for v, r in b["neck"].items():
            with self.subTest(v):
                self.assertTrue(r["ok"], r)
                self.assertGreater(r["lowered"], 0)
                self.assertGreaterEqual(r["covered"], autorig.NECK_COVER_MIN)
        self.assertEqual(b["neck_poses"]["bad"], [])

    def test_gap_measure_and_guard_directly(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(SHEET))
        torsos, _ = ps.cut_torsos(ps.read_sheet(TORSO), like={p: pieces[p] for p in ("torso-front", "torso-side")})
        pieces.update(torsos)
        pieces, _ = autorig.normalise(pieces)
        parts = autorig.measure(pieces, drawn_neck=True)
        gap = copy.deepcopy(parts)
        for t, hd in autorig.NECK_PAIRS:
            gap[t]["joints"]["neck"][1] -= 25                                     # the head floats 25 px higher
            c = autorig.neck_cover(autorig._mask(pieces[t]), autorig._mask(pieces[hd]), gap[t]["neck_top"],
                                   gap[t]["neck_drawn"], gap[t]["joints"]["neck"], gap[hd]["joints"]["seat"])
            self.assertLess(c["overlap"], 0)                                     # a gap: the chin above the flat top
            self.assertLess(c["covered"], 0.5)
        fixed, rep = autorig.secure_drawn_neck(gap, pieces)
        self.assertTrue(all(r["ok"] for r in rep.values()), rep)

    def test_a_torso_picture_from_another_chat_still_gives_the_drawn_neck(self):
        # the torso picture's skin a little off the sheet's head (another ChatGPT chat): still the drawn neck
        pieces, _ = ps.cut_sheet(ps.read_sheet(SHEET))
        rgb = ps.read_sheet(TORSO).astype(np.float64) / 255.0
        skin = np.array([0.99, 0.68, 0.43])
        near = np.linalg.norm(rgb - skin, axis=2) < 0.15
        rgb[near] = np.clip(rgb[near] + [-0.16, -0.12, -0.10], 0, 1)
        torsos, _ = ps.cut_torsos((rgb * 255).round().astype(np.uint8), like={p: pieces[p] for p in ("torso-front", "torso-side")})
        pieces.update(torsos)
        pieces, _ = autorig.normalise(pieces)
        strict = autorig.measure(pieces)
        self.assertFalse(strict["torso-front"].get("neck_drawn"))               # the old rule missed it: a placed neck
        parts = autorig.measure(pieces, drawn_neck=True)
        for t in ("torso-front", "torso-side"):
            self.assertTrue(parts[t].get("neck_drawn"), t)
        _, rep = autorig.secure_drawn_neck(parts, pieces)
        self.assertTrue(all(r["ok"] for r in rep.values()), rep)

    def test_a_torso_picture_without_a_neck_is_refused_in_plain_words(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(SHEET))
        rgb = ps.read_sheet(TORSO).copy()
        fg = ps.foreground(rgb)
        lab, n = ndi.label(fg)
        for i, sl in enumerate(ndi.find_objects(lab)):
            if sl is not None and (sl[0].stop - sl[0].start) > 0.3 * rgb.shape[0]:
                rgb[sl[0].start: sl[0].start + int(0.12 * (sl[0].stop - sl[0].start)), sl[1]] = 255   # the necks cut off
        torsos, _ = ps.cut_torsos(rgb, like={p: pieces[p] for p in ("torso-front", "torso-side")})
        pieces.update(torsos)
        pieces, _ = autorig.normalise(pieces)
        with self.assertRaises(autorig.RigBuildError) as e:
            autorig.measure(pieces, drawn_neck=True)
        self.assertIn("no neck found", str(e.exception))

    # ------------------------------------------------------------ outline colors

    def test_no_halo_or_added_outline_color_on_any_piece(self):
        _, folder, b = self.run_job("plain")
        pdir = os.path.join(folder, b["character"], "pieces")
        for f in sorted(os.listdir(pdir)):
            a = png_io.read_rgba(os.path.join(pdir, f))
            with self.subTest(f):
                self.assertEqual(autorig.halo_pixels(a), 0)                       # nothing detached from the outline
                self.assertEqual(autorig.foreign_colors(a), 0)                    # no hue the piece's own colors lack
                al = a[..., 3]
                solid = al >= 128
                if solid.any() and not solid.all():
                    d, (iy, ix) = ndi.distance_transform_edt(~solid, return_indices=True)
                    hid = (al < 128) & (d <= 3)
                    # its soft edge and under it: the piece's own nearest color, never black or a stray color
                    self.assertTrue(np.array_equal(a[..., :3][hid], a[..., :3][iy[hid], ix[hid]]))

    def test_the_cut_had_a_halo_the_build_no_longer_keeps(self):
        pieces, _ = ps.cut_sheet(ps.read_sheet(SHEET))
        self.assertGreater(autorig.halo_pixels(pieces["head-front"]), 50)         # ChatGPT's ringing, cut as faint ink
        self.assertEqual(autorig.halo_pixels(autorig.bleed(pieces["head-front"])), 0)

    def test_a_renderer_that_does_not_premultiply_adds_no_rim(self):
        # GPU paths can scale a picture without premultiplying: the hidden pixels' colors then reach the outline
        _, folder, b = self.run_job("plain")
        pdir = os.path.join(folder, b["character"], "pieces")
        for f in ("head-front.png", "torso-front.png", "hand-open.png", "thigh.png"):
            a = png_io.read_rgba(os.path.join(pdir, f)).astype(np.float64) / 255.0
            small = np.stack([ndi.zoom(a[..., c], 0.5, order=1) for c in range(4)], axis=2)   # straight (not premultiplied)
            over = small[..., :3] * small[..., 3:4] + HUB_BG * (1 - small[..., 3:4])
            h, s_, v = autorig._hue_sat(a[..., :3])
            pal = autorig.palette_hues(h[(a[..., 3] > 0.99) & (s_ > 0.25) & (v >= autorig.PALETTE_MIN_V)])
            with self.subTest(f):
                self.assertEqual(autorig.foreign_colors(np.concatenate([over, np.ones_like(small[..., :1])], axis=2), pal), 0)
                edge = (small[..., 3] > 0.05) & (small[..., 3] < 0.6)
                ink = over[edge].min(axis=1)
                bg_mix = HUB_BG.min() * (1 - small[..., 3][edge])                  # never darker than its own ink allows
                self.assertTrue(np.all(ink >= bg_mix - 0.02))

    def test_the_rendered_thumbnails_are_checked_for_a_rim(self):
        _, folder, b = self.run_job("plain")
        cdir = os.path.join(folder, b["character"])
        thumb = np.zeros((120, 140, 4), np.uint8)
        head = png_io.read_rgba(os.path.join(cdir, "pieces", "head-front.png"))
        k = 100 / head.shape[0]
        small = (autorig.resize_rgba(head, k) * 255).round().astype(np.uint8)
        thumb[5:5 + small.shape[0], 5:5 + small.shape[1]] = small
        png_io.write_png(os.path.join(cdir, "thumbs", "front.png"), thumb)
        clean = cb.color_check(folder)
        self.assertEqual((clean["foreign"], clean["halo"]), (0, 0))
        m = thumb[..., 3] > 127
        ring = ndi.binary_dilation(m, iterations=4) & ~ndi.binary_dilation(m, iterations=3)
        thumb[ring] = [80, 220, 230, 40]                                           # a faint cyan glow around it
        png_io.write_png(os.path.join(cdir, "thumbs", "front.png"), thumb)
        bad = cb.color_check(folder)
        self.assertGreater(bad["halo"], 50)
        self.assertGreater(bad["share"], cb.COLOR_SHARE_MAX)

    # ------------------------------------------------------------ the files

    def test_each_claim_uploads_to_its_own_folder(self):
        hub, _, _ = self.run_job("plain")
        save = hub.saved()
        base = save["result"]["rig"]["files_base"]
        self.assertTrue(base.endswith(f"/ytch/characters/{BUILD}-9f8e7d6c/"), base)
        self.assertTrue(save["preview_url"].startswith(base))
        self.assertTrue(all(a["file_name"].startswith(f"{BUILD}-9f8e7d6c/") for t, a in hub.calls if t == "upload_url"))
        self.assertEqual(save["result"]["rig"]["build_id"], BUILD)
        self.assertNotEqual(cb.claim_tag(CLAIM), cb.claim_tag("0a0b0c0d-1111-4222-8333-444455556666"))
        d = save["result"]["diagnostics"]
        self.assertEqual(d["layout"], "v2")
        self.assertTrue(d["neck"]["front"]["ok"])
        self.assertIn("numpy", d)
        self.assertNotIn("note_reply", save["result"])                           # no note, no reply
        self.assertEqual(save["result"]["checks"], {"neck": cb.NECK_CHECK})      # hub batch 7: checked as drawn

    # ------------------------------------------------------------ "Tell Claude what's wrong"

    def test_a_note_is_read_applied_and_answered(self):
        _, _, plain = self.run_job("plain")
        hub, _, b = self.run_job("note", fixes={"note": "the head is separated from the neck"})
        reply = hub.saved()["result"]["note_reply"]
        self.assertEqual(reply["note"], "the head is separated from the neck")
        self.assertEqual(reply["changes"], {"neck_show": 0.0})
        self.assertEqual(len(reply["changed"]), 2, reply)
        self.assertIn("the chin now overlaps the neck by", reply["changed"][0])
        for v in ("front", "three-quarter"):
            self.assertGreater(b["neck"][v]["overlap"], plain["neck"][v]["overlap"])    # the head really went lower
        self.assertEqual(b["neck_poses"]["bad"], [])

    def test_claudes_own_changes_are_applied_and_reported(self):
        changes = {"note": "his hands look huge and the head floats", "changes": {"scale": {"hands": 0.85}, "neck_show": 0.0},
                   "said": [], "not_done": ["The helmet color was not changed: it is drawn on the sheet."]}
        _, _, plain = self.run_job("plain")
        hub, _, b = self.run_job("claude", fixes={"note": "his hands look huge and the head floats"}, changes=changes)
        reply = hub.saved()["result"]["note_reply"]
        self.assertIn("Made the hands 15 % smaller.", reply["changed"])
        self.assertIn("The helmet color was not changed: it is drawn on the sheet.", reply["not_done"])
        self.assertLess(b["parts"]["hand-open"]["size"][1], plain["parts"]["hand-open"]["size"][1])

    def test_a_note_cannot_open_a_gap(self):
        changes = {"note": "raise the head a lot", "changes": {"head_offset": [0.0, -0.15]}}
        hub, _, b = self.run_job("raise", fixes={"note": "raise the head a lot"}, changes=changes)
        for r in b["neck"].values():
            self.assertTrue(r["ok"], r)                                             # the chin stays on the neck
        reply = hub.saved()["result"]["note_reply"]
        self.assertTrue(any("always stays on the neck" in x for x in reply["not_done"]), reply)


class NotesTest(unittest.TestCase):
    def test_common_wording(self):
        cases = {
            "the head is separated from the neck": {"neck_show": 0.0},
            "There's a gap between his chin and neck": {"neck_show": 0.0},
            "neck is too long": {"neck_show": 0.0},
            "Hands are way too big": {"scale": {"hands": 0.85}},
            "arms too short": {"scale": {"arms": 1.1}},
            "the head is too big": {"scale": {"head": 0.9}},
        }
        for note, want in cases.items():
            with self.subTest(note):
                self.assertEqual(build_notes.advise(note)["changes"], want)
        unknown = build_notes.advise("make him look braver")
        self.assertEqual(unknown["changes"], {})
        self.assertTrue(unknown["not_done"])

    def test_only_the_vocabulary_in_range(self):
        ok = build_notes.check({"note": "x", "changes": {"neck_show": 0.02, "scale": {"hands": 0.9, "thigh": 1.1},
                                                          "head_offset": [0, 0.05], "joints": {"thigh": {"top": [1, 2]}}}})
        self.assertEqual(ok["changes"]["scale"], {"hands": 0.9, "thigh": 1.1})
        for bad in ({"changes": {"neck_show": 0.5}}, {"changes": {"scale": {"hands": 3}}}, {"changes": {"head_offset": [0, 1]}},
                    {"changes": {"recolor": "red"}}, {"changes": {"scale": {"tail": 0.9}}}, []):
            with self.subTest(str(bad)), self.assertRaises(build_notes.NoteError):
                build_notes.check(bad, known_parts=ps.ALL_PARTS)
        long = build_notes.check({"note": "x" * 5000, "said": ["a"] * 30})
        self.assertEqual(len(long["note"]), build_notes.NOTE_MAX)
        self.assertEqual(len(long["said"]), 10)


if __name__ == "__main__":
    unittest.main()
